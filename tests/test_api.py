from base64 import b64encode
from pathlib import Path

from fastapi.testclient import TestClient
from api.analyze import app, MAX_BODY

client = TestClient(app)
route = "/api/analyze"


def test_pdf_end_to_end():
    files = [
        {"name": path.name, "pdf": b64encode(path.read_bytes()).decode()}
        for path in (Path("static/tender.pdf"), Path("static/amendment.pdf"))
    ]
    response = client.post(route, json={"files":files})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    items = response.json()["items"]
    assert len(items) == 15
    assert sum(i["status"] == "Added" for i in items) == 1
    changes = [i for i in items if i["status"] == "Changed"]
    assert len(changes) == 2
    assert all(i["previous"]["doc"] == 0 and i["doc"] == 1 for i in changes)


def test_validation():
    f = {"name":"one.pdf","pages":["Bid submission deadline: 25 February 2027"]}
    for files in [[], [f]*7, [f,f], [{"name":"bad","pdf":"not.pdf"}],
                  [{"name":"bad","pages":[""]}], [{"name":"bad","pages":["x"]*301}]]:
        assert client.post(route, json={"files":files}).status_code == 422
    assert client.post(route, content=b"not json").status_code == 415
    assert client.post(route, json={"x":"a"*MAX_BODY}).status_code == 413


def test_ocr_output():
    f = {"name":"one.pdf","ocr":True,"pages":["Earnest money deposit: INR 5,000"]}
    result=client.post(route, json={"files":[f]}).json()
    assert result["items"][0]["value"] == "INR 5,000"
    assert "OCR" in result["warnings"][0]


def test_index_and_external_schedule():
    lines=["Contents"] + [f"{i}.1   Eligibility criteria            {i+2}" for i in range(1,8)]
    f={"name":"two.pdf","pages":["\n".join(lines),"Opening of bids: As per CPP portal data"]}
    result=client.post(route, json={"files":[f]}).json()
    assert all(item["page"]==2 for item in result["items"])
    assert any("CPP portal" in w for w in result["warnings"])

