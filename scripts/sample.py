"""Regenerate the two fictional sample documents with Python and ReportLab."""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


PUBLIC = Path(__file__).resolve().parents[1] / "static"
INK, ACCENT, SLATE = "#162D42", "#006F69", "#496274"
WIDTH, HEIGHT = A4
LEFT, RIGHT = 43, WIDTH - 43


def make_pdf(filename, title, issued, pages):
    pdf = Canvas(str(PUBLIC / filename), pagesize=A4, invariant=True)
    pdf.setAuthor("TenderAI | Fictional sample")
    pdf.setTitle(title)

    def line(y, text, size=11, font="Helvetica", colour=INK):
        if pdf.stringWidth(text, font, size) > RIGHT - LEFT:
            raise ValueError(f"Text overflows: {text}")
        pdf.setFillColor(colour)
        pdf.setFont(font, size)
        pdf.drawString(LEFT, y, text)

    for i, (heading, subtitle, sections) in enumerate(pages, 1):
        pdf.setFillColor(INK)
        pdf.rect(0, HEIGHT - 114, WIDTH, 114, fill=True, stroke=False)
        line(797, "NORTHBANK LEARNING TRUST   /   AHMEDABAD", 10, "Helvetica-Bold", "#8DE6D4")
        line(755, heading, 25, "Helvetica-Bold", "#FFFFFF")
        line(695, f"NBT/IT/2027/014     |     Issued {issued}", 10, "Helvetica-Bold", ACCENT)
        line(664, subtitle, 12, "Helvetica-Bold")
        y = 603
        for label, content in sections:
            line(y, label, 14, "Helvetica-Bold", ACCENT)
            y -= 34
            for text in content:
                line(y, text)
                pdf.setStrokeColor("#DEE7E9")
                pdf.line(LEFT, y - 12, RIGHT, y - 12)
                y -= 40
            y -= 28
        line(68, "Fictional sample for TenderAI. No tenders will be accepted.", 10, "Helvetica", SLATE)
        pdf.drawRightString(RIGHT, 68, f"{i} / {len(pages)}")
        pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    PUBLIC.mkdir(exist_ok=True)
    make_pdf("tender.pdf", "Campus network upgrade", "14 January 2027", [
        ("Notice inviting tenders", "Supply and installation of 48 managed routers across four campuses", [
            ("01   Procurement schedule", [
                "Pre-bid meeting: 28 January 2027, 10:00 IST",
                "Bid submission deadline: 18 February 2027, 15:00 IST",
                "Technical bid opening: 19 February 2027, 11:00 IST",
            ]),
            ("02   Financial terms", [
                "Earnest money deposit (EMD): INR 2,40,000",
                "Tender fee: INR 2,500",
            ]),
            ("03   Filing instructions", [
                "Submission mode: Online only via the procurement portal.",
                "Bid validity: 120 days from the closing date.",
            ]),
        ]),
        ("Bidder requirements", "Campus network upgrade  /  Technical schedule", [
            ("04   Qualifications", [
                "Minimum average annual turnover: INR 80 lakh over the last three financial years.",
                "The bidder must have completed two similar projects in the last five years.",
            ]),
            ("05   Supporting evidence", [
                "Required documents: GST registration certificate and PAN card.",
                "Bidders must submit audited financial statements for the last three financial years.",
                "Attach work completion certificates for both projects.",
            ]),
            ("06   Delivery", [
                "Installation must be completed within 45 days of the purchase order.",
                "The supplier must provide on-site warranty support for three years.",
            ]),
        ]),
    ])
    make_pdf("amendment.pdf", "Campus network upgrade | Corrigendum 01", "4 February 2027", [
        ("Corrigendum 01", "Campus network upgrade  /  Revised schedule and supporting evidence", [
            ("01   Revised procurement schedule", [
                "Bid submission deadline: 25 February 2027, 15:00 IST",
                "Technical bid opening: 26 February 2027, 11:00 IST",
            ]),
            ("05   Additional supporting evidence", [
                "The bidder must attach an OEM authorisation letter for the proposed routers.",
            ]),
            ("Scope of this amendment", [
                "All other terms and conditions remain unchanged.",
            ]),
        ]),
    ])
