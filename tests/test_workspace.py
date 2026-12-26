import pytest
from fastapi.testclient import TestClient
from api.workspace import app
from engine import analyze


@pytest.fixture(autouse=True)
def local(tmp_path,monkeypatch):
    for key in ("GROQ_API_KEY","Groq_API_Keys","VERCEL","BLOB_READ_WRITE_TOKEN","DATABASE_URL"):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setenv("TENDERAI_DB",str(tmp_path/"reviews.db"))


def client():
    return TestClient(app,headers={"X-TenderAI":"workspace"})


def call(c,action,status=200,**data):
    response=c.post("/api/workspace",json={"action":action,**data})
    assert response.status_code==status,response.text
    return response.json()


def signup(c,name):
    return call(c,"register",username=name,password="a-example-test-passphrase")


def test_recover_and_sessions():
    a,b=client(),client()
    recovery=signup(a,"author")["recovery"]
    call(b,"login",403,username="author",password="wrongpassword")
    call(b,"recover",username="author",password="new-recovered",code=recovery)
    assert call(a,"session")["user"] is None
    call(a,"recover",403,username="author",password="new-recovered",code=recovery)
    call(b,"logout")
    call(b,"dashboard",401)
    call(a,"login",username="author",password="new-recovered")
    assert call(a,"session")["user"]=="author"
    assert a.post("/api/workspace",headers={"origin":"https://different.example"},json={"action":"session"}).status_code==403


def test_review_access_and_versions():
    a,b,c=client(),client(),client()
    signup(a,"admin")
    signup(b,"partner")
    signup(c,"outsider")
    team=call(a,"create",name="Bid team")["team"]
    code=call(a,"invite",team=team)["code"]
    call(b,"join",code=code)
    call(c,"join",400,code=code)
    call(b,"invite",403,team=team)
    items=analyze([{"pages":["Earnest money deposit: INR 5,000"]}])["items"]
    content={"names":["notice.pdf"],"items":items,"title":"Review"}
    private=call(a,"save",**content)["id"]
    call(b,"open",404,id=private)
    rid=call(a,"save",team=team,**content)["id"]
    call(c,"open",403,id=rid)
    assert len(call(b,"dashboard")["reviews"])==1
    items[0]["note"]="Confirm amount"
    call(b,"save",id=rid,version=1,**content)
    call(a,"save",409,id=rid,version=1,**content)
    call(b,"comment",id=rid,item=items[0]["id"],text="Checked")
    review=call(a,"open",id=rid)
    assert review["comments"][0]["author"]=="partner"
    assert review["content"]["items"][0]["note"]=="Confirm amount"
    call(b,"delete",403,id=rid)
    call(a,"remove",team=team,username="partner")
    call(b,"open",403,id=rid)
    call(b,"comment",403,id=rid,item=items[0]["id"],text="Checked")
    call(a,"delete",id=rid)
    call(a,"open",404,id=rid)


def test_hindi_and_consent():
    a=client()
    docs=[{"pages":["बोली जमा करने की अंतिम तिथि: १५ मार्च २०२७\nधरोहर राशि: ₹ २,४०,०००"]},
          {"pages":["बोली जमा करने की अंतिम तिथि: २० मार्च २०२७"]}]
    items=analyze(docs)["items"]
    assert items[0]["value"]=="₹ २,४०,०००"
    assert items[1]["status"]=="Changed" and "१५" in items[1]["previous"]["text"]
    call(a,"ai",401)
    signup(a,"bidder")
    call(a,"ai",400,consent=False)
    answer=call(a,"ai",items=items,names=["one","two"],language="hi",consent=True)
    assert answer["mode"]=="local"
    assert "अंश" in answer["notice"]


def test_hindi_scanned_fee_preserves_ambiguous_currency():
    row = analyze([{"pages":["धरोहर राशि; र २,४०,०००"]}])["items"][0]
    assert row["value"] == "२,४०,०००"
    assert row["status"] == "Review"
    assert row["text"] == "धरोहर राशि; र २,४०,०००"
