"""The sheet the person takes away."""
import re
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=11, leading=15)
LABEL = ParagraphStyle("label", parent=BODY, textColor=colors.HexColor("#4a5560"), fontSize=10)
VALUE = ParagraphStyle("value", parent=BODY, fontName="Helvetica-Bold")
TITLE = ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=19, leading=24)
HEADING = ParagraphStyle("heading", parent=VALUE, fontSize=13, leading=17, spaceBefore=14, spaceAfter=6)


def indian_commas(digits: str) -> str:
    """150000 -> 1,50,000"""
    digits = str(int(digits))
    return re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", digits[:-3]) + "," + digits[-3:] if len(digits) > 3 else digits


def build_pdf(form: dict, values: dict, private: dict, documents: dict) -> bytes:
    def row(f, value):
        if f["type"] == "money" and value:
            value = "Rs " + indian_commas(value)
        return [Paragraph(escape(f["label"]), LABEL), Paragraph(escape(value), VALUE)]

    grid = TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#c9d0d6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ])
    details = [row(f, values.get(f["id"], "")) for f in form["fields"]]
    details += [row(f, private.get(f["id"], "")) for f in form["private_fields"]]

    status = {"have": "Ready", "missing": "STILL NEEDED"}
    docs = [[Paragraph(escape(d["label"]), BODY),
             Paragraph(status.get(documents.get(d["id"]), "Please check"), VALUE)] for d in form["documents"]]

    story = [
        Paragraph(escape(form["title"]) + ": applicant details", TITLE),
        Paragraph(f"Prepared on {date.today():%d/%m/%Y}. Use this sheet to fill in the official form. "
                  "It is not an official form, and nothing has been submitted.", LABEL),
        Spacer(1, 10),
        Table(details, colWidths=[68 * mm, 106 * mm], style=grid),
        KeepTogether([Paragraph("Documents to bring", HEADING),
                      Table(docs, colWidths=[128 * mm, 46 * mm], style=grid),
                      Spacer(1, 6), Paragraph("Ask the office whether it needs anything else.", LABEL)]),
    ]
    out = BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=16 * mm, title=form["title"]).build(story)
    return out.getvalue()
