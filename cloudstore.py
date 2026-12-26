"""Low-volume SQL workspace snapshots backed by private Vercel Blob.

Use DATABASE_URL for larger installations. A stale snapshot must never
overwrite a newer transaction. All writes require ETag preconditions.
"""
import json
import os
import re
import sqlite3
import zlib
from contextlib import contextmanager
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from fastapi import HTTPException


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


@contextmanager
def private_database():
    token=os.environ["BLOB_READ_WRITE_TOKEN"]
    store=token.split("_")[3] if token.startswith("vercel_blob_rw_") else ""
    if not re.fullmatch("[A-Za-z0-9]+",store):
        raise HTTPException(503,"Workspace storage configuration unavailable.")
    auth={"authorization":"Bearer "+token}
    url="https://"+store.lower()+".private.blob.vercel-storage.com/workspace.sqlz?cache=0"
    client=build_opener(NoRedirect())
    db=sqlite3.connect(":memory:")
    db.row_factory=sqlite3.Row
    try:
        try:
            with client.open(Request(url,headers=auth),timeout=10) as response:
                etag=response.headers["etag"]
                if not etag:
                    raise HTTPException(503,"Missing storage version.")
                db.deserialize(zlib.decompress(response.read()))
        except HTTPError as e:
            if e.code!=404:
                raise
            etag=None
        with db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
        if db.total_changes:
            payload=zlib.compress(db.serialize(),3)
            if len(payload)>24_000_000:
                raise HTTPException(507,"Workspace capacity reached. Contact the administrator.")
            headers={**auth,"x-api-version":"13","x-vercel-blob-access":"private",
                     "x-add-random-suffix":"0","x-content-type":"application/octet-stream",
                     "x-allow-overwrite":"1" if etag else "0"}
            if etag:
                headers["x-if-match"]=etag
            write=Request("https://vercel.com/api/blob/?pathname=workspace.sqlz",
                          method="PUT",data=payload,headers=headers)
            with client.open(write,timeout=15) as response:
                if json.load(response).get("pathname")!="workspace.sqlz":
                    raise HTTPException(503,"Storage confirmation failed.")
    except HTTPError as e:
        if e.code in (409,412):
            raise HTTPException(409,"Workspace changed during save. Please retry.") from None
        raise HTTPException(503,"Storage service error "+str(e.code)) from None
    except (OSError,zlib.error,sqlite3.DatabaseError):
        raise HTTPException(503,"Workspace temporarily unavailable. Retry shortly.") from None
    finally:
        db.close()
