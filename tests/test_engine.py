from engine import analyze


def result(*texts):
    return analyze([{"name": f"doc{n}.pdf", "pages": text.split("\f")} for n, text in enumerate(texts)])


def rows(*texts):
    return result(*texts)["items"]


def test_submission_and_opening_can_be_distinct_columns():
    text = "Bid Submission End Date 14-Jul-2027 03:00 PM    Bid Opening Date 16-Jul-2027 11:00 AM"
    deadline, opening = rows(text)
    assert deadline["value"] == "14-Jul-2027 03:00 PM"
    assert opening["value"] == "16-Jul-2027 11:00 AM"
    assert deadline["title"] != opening["title"]


def test_extract_financial_columns():
    tender, deposit = rows("Tender Fee in ₹ 1,000    EMD Amount in ₹ 25,000")
    assert tender["value"] == "₹ 1,000"
    assert deposit["value"] == "₹ 25,000"


def test_multiline_and_numbered_entries_preserve_citation():
    raw = "2.1 Bid submission deadline:\n12 Mar 2027 14:30 IST\n02 Other requirements"
    [item] = rows("Page one\f" + raw)
    assert item["value"] == "12 Mar 2027 14:30 IST"
    assert item["page"] == 2
    assert item["text"] == "2.1 Bid submission deadline: 12 Mar 2027 14:30 IST"
    assert item["status"] == "Original"


def test_validity_is_a_duration_not_a_contradictory_deadline():
    deadline, validity = rows("Bid submission deadline: 18 February 2027, 15:00 IST\nBid validity: 120 days from the closing date.")
    assert deadline["status"] == "Original"
    assert validity["value"] == "120 days"


def test_amendments_keep_latest_and_cite_immediately_preceding_version():
    texts = ("Bid submission deadline: 01-08-2027", "Revised notice\fLast date for submission: 15-08-2027", "Submission deadline: 20-08-2027")
    [latest] = rows(*texts)
    assert latest["status"] == "Changed"
    assert latest["doc"] == 2
    assert latest["previous"] == {"doc": 1, "page": 2, "text": "Last date for submission: 15-08-2027"}
    assert latest["id"] == rows(*texts)[0]["id"]


def test_explicit_old_and_new_with_same_original():
    [later] = rows("Bid submission deadline: 01/09/2027", "Bid submission deadline extended from 01/09/2027 to 02/09/2027.")
    assert later["status"] == "Changed"
    assert later["value"] == "02/09/2027"


def test_explicit_old_value_disagrees_or_direction_unknown():
    base = "Bid submission deadline: 31/08/2027"
    for row in ("Bid submission deadline extended from 01/09/2027 to 02/09/2027.",
                "Bid submission deadline 01/09/2027 | 02/09/2027"):
        original, later = rows(base, row)
        assert later["status"] == "Review"
        assert original["text"] == base


def test_unambiguous_fee_replacement():
    [changed] = rows("Bid security: INR 5,00,000", "EMD amount: Rs. 4.5 lakh")
    assert changed["status"] == "Changed"
    assert changed["previous"]["text"] == "Bid security: INR 5,00,000"


def test_equivalent_amount_and_time_are_not_changes():
    assert all(i["status"] != "Changed" for i in rows("EMD: INR 2,00,000", "EMD: Rs. 2 lakh"))
    [same] = rows("Bid opening: 13/09/2027 15:00", "Bid opening: 13 September 2027 03:00 PM")
    assert same["status"] == "Original"


def test_original_conflicts_are_reviewable():
    items = rows("Bid submission deadline: 01-08-2027\fBid submission deadline: 02-08-2027", "Bid submission deadline: 03-08-2027")
    assert len(items) == 3
    assert all(i["status"] == "Review" for i in items)


def test_bad_date_or_time_is_flagged():
    for val in ("30 February 2027", "01-05-27", "21/11/2027 28:17", "31st September 2027"):
        [item] = rows(f"Bid opening: {val}")
        assert item["status"] == "Review"


def test_conditional_and_unmatched_revision():
    items = rows("EMD: 2% unless exempted.", "Bid closing date extended to 20 June 2027")
    assert [row["status"] for row in items] == ["Review", "Review"]


def test_added_documents_and_renumbered_duplicate():
    items = rows("1. Submit audited financial statements.", "2. Submit audited financial statements.\n3. Attach OEM authorisation letter.")
    assert len(items) == 2
    assert items[1]["status"] == "Added"
    assert items[1]["category"] == "Documents"


def test_empty_and_truncation_warnings():
    assert result("A blank title sheet")["warnings"]
    many = result("\n".join(f"Supplier must deliver item {i}." for i in range(360)))
    assert len(many["items"]) == 350
    assert many["warnings"]


def test_amendment_table_and_wrapped_exemption():
    [security] = rows("Earnest money deposit (EMD): INR 50,000\nunless exempted under eligibility conditions.")
    assert security["status"] == "Review"


def test_clarification_window_has_two_distinct_dates():
    early, late = rows("Clarification Start Date 15-Jul-2027 10:00 AM   Clarification End Date 18-Jul-2027 11:00 AM")
    assert early["title"] == "Clarification starts"
    assert late["title"] == "Clarification deadline"


def test_hardcopy_emd_date_is_separate_from_bid_deadline():
    from engine import analyze
    original = {"pages": ["Bid submission deadline: 29.12.2026"]}
    amendment = {"pages": ["Due date for EMD hardcopy submission is 31.12.2026 @ 15.30Hrs"]}
    items = analyze([original, amendment])["items"]
    assert [(x["title"], x["value"]) for x in items] == [
        ("Submission deadline", "29.12.2026"),
        ("EMD hard copy deadline", "31.12.2026 @ 15.30Hrs"),
    ]
