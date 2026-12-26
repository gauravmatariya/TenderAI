"""Transactional workspace service for private and shared tender reviews."""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
hasher = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1)
COOKIE = 'ta_session'
LIFETIME = 604800
MAX_BODY = 3_800_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS ta_users (
 username TEXT PRIMARY KEY, passhash TEXT NOT NULL, recovery TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ta_sessions (
 token TEXT PRIMARY KEY, username TEXT NOT NULL, expires BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS ta_teams (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, owner TEXT NOT NULL, invite TEXT, expires BIGINT);
CREATE TABLE IF NOT EXISTS ta_members (
 team TEXT NOT NULL, username TEXT NOT NULL, PRIMARY KEY(team,username));
CREATE TABLE IF NOT EXISTS ta_reviews (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, owner TEXT NOT NULL, team TEXT NOT NULL,
 content TEXT NOT NULL, updated TEXT NOT NULL, version INTEGER NOT NULL, editor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ta_comments (
 id TEXT PRIMARY KEY, review TEXT NOT NULL, item TEXT NOT NULL,
 author TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ta_limits (
 bucket TEXT PRIMARY KEY, n INTEGER NOT NULL, expires BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS ta_by_user ON ta_sessions(username);
CREATE INDEX IF NOT EXISTS ta_shared ON ta_reviews(team,owner);
CREATE INDEX IF NOT EXISTS ta_discussion ON ta_comments(review);
"""
def fail(message, status=400):
    raise HTTPException(status, message)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def field(d, key, limit=128, minimum=1):
    val = d.get(key,"")
    if not isinstance(val, str) or not minimum <= len(val.strip()) <= limit or len(val)>limit:
        fail(f"Check {key}. Use {minimum}–{limit} characters.")
    return val if key=="password" else val.strip()


@contextmanager
def connection():
    url = os.getenv("DATABASE_URL")
    if url:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(url, row_factory=dict_row, connect_timeout=8, prepare_threshold=None) as db:
            yield db
    elif os.getenv("BLOB_READ_WRITE_TOKEN"):
        from cloudstore import private_database
        with private_database() as db:
            yield db
    elif os.getenv("VERCEL"):
        fail("Cloud storage is not configured. Guest analysis remains available.",503)
    else:
        db = sqlite3.connect(os.getenv("TENDERAI_DB","tenderai.db"),timeout=8)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()


def operate(data,token,ip):
    action=field(data,"action",32)
    now=int(time.time())
    with connection() as db:
        def run(query,*args):
            return db.execute(query.replace("?", "%s") if os.getenv("DATABASE_URL") else query,args)
        def one(query,*args):
            return run(query,*args).fetchone()
        def many(query,*args):
            return [dict(row) for row in run(query,*args).fetchall()]
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                run(stmt)
        session=one("SELECT username FROM ta_sessions WHERE token=? AND expires>?",digest(token),now)
        user=session["username"] if session else None
        def limited(key,limit,period):
            window=now//period
            bucket=digest(key+":"+str(window))
            count=one("""INSERT INTO ta_limits(bucket,n,expires) VALUES(?,1,?)
            ON CONFLICT(bucket) DO UPDATE SET n=ta_limits.n+1 RETURNING n""",bucket,(window+1)*period)
            return count["n"]>limit

        if action=="session":
            return {"user":user}
        if action=="logout":
            run("DELETE FROM ta_sessions WHERE token=?",digest(token))
            return {"user":None,"_cookie":""}
        if action in ("register","login","recover"):
            name=field(data,"username",32).lower()
            if not re.fullmatch("[a-z0-9][a-z0-9_.-]{2,31}",name):
                fail("Use 3–32 letters, numbers, dots, underscores or hyphens.")
            password=field(data,"password",128,10)
            if limited("auth:"+ip,25,900) or limited("account:"+name,12,900):
                return {"_error":"Too many attempts. Try again in 15 minutes.","_status":429}
            run("DELETE FROM ta_sessions WHERE expires<=?",now)
            run("DELETE FROM ta_limits WHERE expires<=?",now)
            out={"user":name}
            if action=="register":
                code=secrets.token_urlsafe(22)
                if not run("INSERT INTO ta_users VALUES(?,?,?) ON CONFLICT DO NOTHING",
                           name,hasher.hash(password),digest(code)).rowcount:
                    return {"_error":"Username unavailable.","_status":409}
                out["recovery"]=code
            elif action=="recover":
                code=secrets.token_urlsafe(22)
                if not run("UPDATE ta_users SET passhash=?,recovery=? WHERE username=? AND recovery=?",
                           hasher.hash(password),digest(code),name,digest(field(data,"code"))).rowcount:
                    return {"_error":"Invalid username or recovery code.","_status":403}
                run("DELETE FROM ta_sessions WHERE username=?",name)
                out["recovery"]=code
            else:
                record=one("SELECT passhash FROM ta_users WHERE username=?",name)
                try:
                    if not record:
                        hasher.hash(password)
                        raise VerificationError()
                    hasher.verify(record["passhash"],password)
                except VerificationError:
                    return {"_error":"Invalid username or password.","_status":403}
            key=secrets.token_urlsafe(32)
            run("DELETE FROM ta_sessions WHERE token=?",digest(token))
            run("INSERT INTO ta_sessions VALUES(?,?,?)",digest(key),name,now+LIFETIME)
            return {**out,"_cookie":key}

        if not user:
            fail("Please sign in again.",401)
        if action=="ai":
            if limited("ai:"+user,15,3600) or limited("ai-ip:"+ip,40,3600) or limited("global",200,86400):
                return {"_error":"AI usage limit reached. Please try again later.","_status":429}
            return {"allowed":True}
        def team_check(team,admin=False):
            row=one("""SELECT t.owner FROM ta_teams t JOIN ta_members m ON t.id=m.team
                       WHERE t.id=? AND m.username=?""",team,user)
            if not row or (admin and row["owner"]!=user):
                fail("Team access denied.",403)
            return row["owner"]
        if action=="dashboard":
            teams=many("""SELECT t.id,t.name,t.owner FROM ta_teams t JOIN ta_members m
                          ON m.team=t.id WHERE m.username=? ORDER BY t.name""",user)
            members=many("""SELECT team,username FROM ta_members WHERE team IN
                            (SELECT team FROM ta_members WHERE username=?) ORDER BY username""",user)
            for t in teams:
                t["members"]=[m["username"] for m in members if m["team"]==t["id"]]
            reviews=many("""SELECT id,title,owner,team,updated,editor,version FROM ta_reviews
            WHERE (owner=? AND team='') OR team IN (SELECT team FROM ta_members WHERE username=?)
            ORDER BY updated DESC""",user,user)
            return {"teams":teams,"reviews":reviews}
        if action=="create":
            team=secrets.token_hex(12)
            if one("SELECT count(*) AS n FROM ta_teams WHERE owner=?",user)["n"]>=10:
                fail("Account limit of 10 owned teams reached.")
            run("INSERT INTO ta_teams(id,name,owner) VALUES(?,?,?)",team,field(data,"name",70),user)
            run("INSERT INTO ta_members VALUES(?,?)",team,user)
            return {"team":team}
        if action=="join":
            record=one("""UPDATE ta_teams SET invite=NULL WHERE invite=? AND expires>?
                       RETURNING id""",digest(field(data,"code")),now)
            if not record:
                fail("Invite invalid, expired or already used.")
            if not run("INSERT INTO ta_members VALUES(?,?) ON CONFLICT DO NOTHING",record["id"],user).rowcount:
                fail("You already belong to this team.")
            return {"team":record["id"]}
        if action in ("invite","remove","leave","revoke"):
            team=field(data,"team")
            owner=team_check(team,action!="leave")
            if action in ("invite","revoke"):
                code=secrets.token_urlsafe(24) if action=="invite" else ""
                run("UPDATE ta_teams SET invite=?,expires=? WHERE id=?",digest(code) if code else None,now+86400,team)
                return {"code":code}
            target=user if action=="leave" else field(data,"username")
            if target==owner:
                fail("The owner cannot leave the team.")
            run("DELETE FROM ta_members WHERE team=? AND username=?",team,target)
            return {"ok":True}
        if action not in ("save","open","delete","comment"):
            fail("Unknown operation.")
        rid=field(data,"id",64) if data.get("id") else ""
        record=None
        if rid:
            record=one("SELECT * FROM ta_reviews WHERE id=?",rid)
            if not record:
                fail("Review unavailable.",404)
            if record["team"]:
                team_check(record["team"])
            elif record["owner"]!=user:
                fail("Review unavailable.",404)
        elif action!="save":
            fail("Review ID required.")
        if action=="delete":
            if record["owner"]!=user:
                team_check(record["team"],True)
            run("DELETE FROM ta_reviews WHERE id=?",rid)
            run("DELETE FROM ta_comments WHERE review=?",rid)
            return {"ok":True}
        if action=="open":
            comments=many("SELECT item,author,body AS text,created FROM ta_comments WHERE review=? ORDER BY created",rid)
            return {**dict(record),"content":json.loads(record["content"]),"comments":comments}
        if action=="comment":
            item=field(data,"item",80)
            if not any(i["id"]==item for i in json.loads(record["content"])["items"]):
                fail("Finding not available.")
            if one("SELECT count(*) AS n FROM ta_comments WHERE review=?",rid)["n"]>=500:
                fail("Discussion limit reached.")
            text=field(data,"text",1000)
            created=utc()
            run("INSERT INTO ta_comments VALUES(?,?,?,?,?,?)",secrets.token_hex(12),rid,item,user,text,created)
            return {"author":user,"created":created,"text":text}

        content=validated_content(data)
        serialized=json.dumps(content,ensure_ascii=False,separators=(",",":"))
        if len(serialized.encode())>2_500_000:
            fail("Review too large to save. Export CSV instead.")
        if record:
            original=json.loads(record["content"])
            if len(content["items"])!=len(original["items"]):
                fail("Review contents do not match.")
            for current,prev in zip(content["items"],original["items"]):
                if current["id"]!=prev["id"]:
                    fail("Review contents do not match.")
                prev.update({key:current[key] for key in ("done","note","flag")})
            version=data.get("version")
            if not isinstance(version,int) or not run("""UPDATE ta_reviews SET content=?,updated=?,editor=?,version=version+1
            WHERE id=? AND version=?""",json.dumps(original,ensure_ascii=False),utc(),user,rid,version).rowcount:
                fail("Another reviewer saved changes. Export your edits and reopen the latest review.",409)
            return {"id":rid,"version":version+1}
        team=field(data,"team",64,0)
        if team:
            team_check(team)
        if one("SELECT count(*) AS n FROM ta_reviews WHERE owner=?",user)["n"]>=100:
            fail("100 saved reviews. Delete an old review to make space.")
        rid=secrets.token_hex(16)
        run("INSERT INTO ta_reviews VALUES(?,?,?,?,?,?,?,?)",rid,field(data,"title",120),user,team,serialized,utc(),1,user)
        return {"id":rid,"version":1}


def validated_content(d):
    items=d.get("items")
    names=d.get("names")
    warnings=d.get("warnings",[])
    if not isinstance(names,list) or not 1<=len(names)<=6 or not all(isinstance(x,str) and len(x)<=300 for x in names):
        fail("Invalid filenames.")
    if not isinstance(warnings,list) or not all(isinstance(x,str) for x in warnings):
        fail("Invalid warnings.")
    if not isinstance(items,list) or not 1<=len(items)<=2100:
        fail("Invalid review items.")
    def source(i):
        if (not isinstance(i,dict) or type(i.get("doc"))!=int or not 0<=i["doc"]<len(names)
                or type(i.get("page"))!=int or not 1<=i["page"]<=300):
            fail("Invalid page reference.")
        return {"text":field(i,"text",5000),"doc":i["doc"],"page":i["page"]}
    clean=[]
    for i in items:
        row=source(i)
        if i.get("status") not in ("Original","Added","Changed","Review"):
            fail("Invalid status.")
        clean.append({**row,"id":field(i,"id",80),"category":field(i,"category",80),
            "title":field(i,"title",240),"value":field(i,"value",800,0),"status":i["status"],
            "previous":source(i["previous"]) if i.get("previous") else None,
            "done":bool(i.get("done")),"flag":bool(i.get("flag")),"note":field(i,"note",5000,0)})
    return {"items":clean,"names":names,"warnings":warnings}


@app.post("/api/workspace")
async def workspace(request:Request):
    origin=request.headers.get("origin")
    if (request.headers.get("x-tenderai")!="workspace" or
        (origin and urlsplit(origin).netloc!=request.headers.get("host"))):
        fail("Request origin not allowed.",403)
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>MAX_BODY:
            fail("Review exceeds the save limit.",413)
        raw.extend(chunk)
    try:
        data=json.loads(raw)
        if not isinstance(data,dict):
            fail("Expected an object.")
        json.dumps(data,ensure_ascii=False).encode()
    except (ValueError,RecursionError):
        fail("Invalid request data.")
    ip=request.headers.get("x-vercel-forwarded-for") or (request.client.host if request.client else "local")
    result=await run_in_threadpool(operate,data,request.cookies.get(COOKIE,""),ip)
    if "_error" in result:
        fail(result["_error"],result["_status"])
    if data.get("action")=="ai":
        if data.get("consent") is not True:
            fail("Confirm AI processing first.")
        from semantic import summarize
        items=validated_content(data)["items"]
        question=field(data,"question",500,0)
        result=await run_in_threadpool(summarize,items,"hi" if data.get("language")=="hi" else "en",
                                       question,request.headers.get("x-vercel-oidc-token",""))
    cookie=result.pop("_cookie",None)
    response=JSONResponse(result,headers={"Cache-Control":"private, no-store"})
    if cookie is not None:
        response.set_cookie(COOKIE,cookie,max_age=LIFETIME if cookie else 0,httponly=True,
                            secure=bool(os.getenv("VERCEL")) or request.url.scheme=="https",samesite="lax",path="/")
    return response
