"""Generate a separate external draft and internal review working papers."""

import csv, io, json, zipfile, hashlib
from docx import Document
from docx.shared import Pt, RGBColor
from common import money
import domain


def sheet(rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    for row in rows:
        cells = []
        for value in row:
            v = str(value)
            cells.append("'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v)
        writer.writerow(cells)
    return buf.getvalue().encode("utf-8-sig")


def build(r, t, revision):
    if not domain.ready(r, t):
        raise ValueError(
            "Recheck the cutoff, current version, pricing and final review."
        )
    plan = r["plan"]
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.styles["Heading 1"].font.color.rgb = RGBColor.from_string("243C73")
    doc.sections[0].header.paragraphs[0].text = "RESPONSE DRAFT   /   " + r["source"]
    doc.add_heading(r["name"], 0)
    doc.add_paragraph(r["agency"])
    doc.add_heading("Technical response", 1)
    rows = [
        [
            "Requirement",
            "Source line",
            "Instruction",
            "Owner",
            "Evidence",
            "Response",
            "Reviewer",
            "Feedback",
            "Evaluator",
            "Factor",
            "Weight",
            "Rating",
            "Rationale",
        ]
    ]
    for i, x in enumerate(r["req"], 1):
        doc.add_heading(f"{i}. " + x["body"], 2)
        doc.add_paragraph(x["response"])
        e = x["evaluation"]
        rows.append(
            [
                i,
                x["line"],
                x["body"],
                x["owner"],
                x["proof"],
                x["response"],
                x.get("reviewer", ""),
                x["feedback"],
                x.get("evaluator", ""),
                e["factor"],
                e["weight"],
                e["quality"],
                e["rationale"],
            ]
        )
    b = io.BytesIO()
    doc.save(b)
    stats = domain.capture.summary(r, t)
    code = r.get("currency", "USD")
    price = [["Labor category", "Hours", "Loaded rate " + code, "Cost " + code]] + [
        [
            v["role"],
            v["hours"],
            money(v["rate"], code),
            money(v["rate"] * v["hours"], code),
        ]
        for v in r["rates"]
    ]
    for name, value in [
        ("Other costs", plan["other"]),
        ("Delivery", stats["delivery"]),
        ("Offer", plan["offer"]),
        ("Contribution", stats["contribution"]),
        ("Pursuit", plan["pursuit"]),
    ]:
        price.append([name, "", "", money(value, code)])
    files = {
        "response-draft.docx": b.getvalue(),
        "internal/compliance.csv": sheet(rows),
        "internal/pricing.csv": sheet(price),
        "internal/review.json": json.dumps(
            dict(
                version=r["source"],
                revision=revision,
                plan=plan,
                currency=code,
                assistance={
                    str(i): x["assistance"]
                    for i, x in enumerate(r["req"], 1)
                    if x.get("assistance")
                },
                signer=r["signer"],
                review=r["review"],
                eligibility_basis=r["basis"],
                changes=r.get("changes"),
                digest=r["digest"],
            ),
            indent=2,
        ).encode(),
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr(
            "internal/checksums.txt",
            "".join(
                hashlib.sha256(v).hexdigest() + "  " + k + "\n"
                for k, v in files.items()
            ),
        )
    out.seek(0)
    return out
