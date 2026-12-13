"""Reviewed external volumes. Internal notes, labor costs and margin never enter exports."""

import io, zipfile, re, json, hashlib
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from PIL import Image, ImageDraw, ImageFont
from common import require, text, money
import capture

ROLES = [
    (
        "Commercial lead",
        r"pric(e|ing)|budget|fee schedule|cost proposal|payment",
        "Commercial",
        "Reconcile the schedule to the offer, currency, inclusions, tax treatment and acceptance milestones. Never invent amounts.",
    ),
    (
        "Contracts lead",
        r"insurance|signatur|eligib|certif|registration|submit|contract term|legal",
        "Business",
        "Explain how compliance will be evidenced and who verifies each condition. Do not claim a status without documentary support.",
    ),
    (
        "Health interoperability lead",
        r"fhir|hl7|ehr|emr|health|medicaid|clinical|patient",
        "Technical",
        "Describe exchange profiles, data validation, reconciliation, exception handling and an end-to-end acceptance exercise.",
    ),
    (
        "Data engineering lead",
        r"data|analytic|machine learning|ai model|geospatial",
        "Technical",
        "Trace source to output, ownership, quality checks, exception resolution and reproducibility.",
    ),
    (
        "Cloud architect",
        r"cloud|hosting|platform|software|api|architect|network|integration",
        "Technical",
        "Describe component boundaries, integration contracts, recovery, deployment and observable acceptance tests.",
    ),
    (
        "Finance systems lead",
        r"payment system|financial|banking|ledger|tax collection",
        "Technical",
        "Trace reconciliation, duplicate handling, settlement exceptions and control ownership.",
    ),
    (
        "Energy systems lead",
        r"grid|electri|energy|solar|power supply",
        "Technical",
        "Describe site survey, design assumptions, commissioning and measured handover tests.",
    ),
    (
        "Local delivery lead",
        r"local content|capacity building|training|transfer|localization",
        "Business",
        "Explain local participation, coaching, competency checks and handover ownership.",
    ),
    (
        "Program director",
        r"staff|personnel|organiz|management|schedule|experience|past performance|reference|governance",
        "Business",
        "Explain mobilization, responsibility, deliverables, dependencies and escalation. Distinguish proposed work from verified experience.",
    ),
    (
        "Solution lead",
        r".",
        "Technical",
        "Translate the requirement into specific actions, inputs, deliverables, dependencies and a verifiable acceptance test.",
    ),
]


def expert(body):
    for role, pattern, vol, guide in ROLES:
        if re.search(pattern, body, re.I):
            return dict(role=role, volume=vol, guide=guide)


def allocate(r):
    plan = r["plan"]
    offer = plan["offer"]
    costs = [(x["role"], x["hours"] * x["rate"]) for x in r["rates"]]
    if plan["other"]:
        costs.append(("Other deliverables and expenses", plan["other"]))
    total = sum(x[1] for x in costs)
    require(total > 0)
    out = []
    used = 0
    running = 0
    for name, cost in costs:
        running += cost
        target = (running * offer + total // 2) // total
        out.append((name, target - used))
        used = target
    return out


def prepare(r, p):
    require(
        r.get("plan") and r["rates"] and not r["pending"],
        "Set plan, labor and current solicitation first",
    )
    detail = {
        k: text(p, k, 4000)
        for k in (
            "company",
            "contact",
            "summary",
            "management",
            "terms",
            "acceptance",
            "instructions",
        )
    }
    volumes = text(p, "volumes", 100000).split(",")
    require(
        len(volumes) == len(r["req"])
        and all(v in ("Technical", "Business", "Commercial") for v in volumes),
        "Assign each row to a volume",
    )
    require("Technical" in volumes, "At least one technical row required")
    stages = text(p, "architecture", 700).splitlines()
    require(
        len(stages) == 4 and all(1 <= len(s.strip()) <= 32 for s in stages),
        "Enter four solution stages, each up to 32 characters",
    )
    detail["architecture"] = stages
    detail["attachments"] = p.get("_attachments", [])
    detail.update(volumes=volumes, prices=allocate(r), offer=r["plan"]["offer"])
    require(
        p.get("confirmed") == "yes", "Confirm the offer allocation and release content"
    )
    r["publication"] = detail


def issues(r):
    pub = r.get("publication")
    if not pub:
        return ["Prepare the external volumes"]
    errors = []
    if (
        pub["offer"] != r["plan"]["offer"]
        or pub["prices"] != [list(a) for a in allocate(r)]
        and pub["prices"] != allocate(r)
    ):
        errors.append("Refresh commercial schedule")
    for i, (x, vol) in enumerate(zip(r["req"], pub["volumes"]), 1):
        if vol != "Commercial" and re.search(
            r"(?i)(?:[$₦€£]\s*\d|\b(?:USD|NGN|GBP|EUR|ZAR|KES|TZS|GHS|EGP|CAD|AUD|INR|ZMW|AOA|ETB|MZN)\s*[0-9]|\d[\d,.]*\s*(?:USD|NGN|GBP|EUR|ZAR|KES|TZS|GHS|EGP|CAD|AUD|INR|ZMW|AOA|ETB|MZN)\b)",
            x["body"] + " " + x.get("response", ""),
        ):
            errors.append(f"Check monetary content in R{i} and move it to Commercial")
    for field in [
        *pub.values(),
        *pub["architecture"],
        *[x.get("response", "") for x in r["req"]],
    ]:
        if isinstance(field, str) and re.search(
            r"\b(TBD|TBC|TODO|FIXME|lorem ipsum)\b|\[insert |\{\{", field, re.I
        ):
            errors.append("Resolve placeholder text")
            break
    return errors


def diagram(steps):
    im = Image.new("RGB", (1500, 300), "#f1f6fb")
    draw = ImageDraw.Draw(im)
    for i, (title, sub) in enumerate(steps):
        x = 22 + i * 370
        draw.rounded_rectangle(
            (x, 28, x + 327, 272), 18, fill="#15365a" if i < 3 else "#086a69"
        )
        for offset, content, size, color in [
            (53, "0" + str(i + 1), 30, "#97e6d8"),
            (110, title, 27, "white"),
            (172, sub, 22, "#ddedff"),
        ]:
            font = ImageFont.load_default(size=size)
            lines = []
            line = ""
            for word in content.split():
                if draw.textlength(line + " " + word, font=font) > 286 and line:
                    lines.append(line)
                    line = ""
                line = (line + " " + word).strip()
            lines.append(line)
            draw.multiline_text(
                (x + 19, offset), "\n".join(lines[:2]), font=font, fill=color, spacing=5
            )
        if i < 3:
            draw.polygon(
                [(x + 334, 139), (x + 334, 163), (x + 362, 151)], fill="#16766e"
            )
    img = io.BytesIO()
    im.save(img, "PNG")
    img.seek(0)
    return img


def document(r, volume):
    d = Document()
    s = d.sections[0]
    s.left_margin = s.right_margin = Inches(0.9)
    pub = r["publication"]
    s.header.paragraphs[0].add_run(
        pub["company"] + "   /   " + volume.upper()
    ).bold = True
    footer = s.footer.paragraphs[0]
    footer.add_run(r["source"] + "     •     ")
    page = OxmlElement("w:fldSimple")
    page.set(qn("w:instr"), "PAGE")
    footer._p.append(page)
    for k, size in [("Normal", 11), ("Heading 1", 18), ("Heading 2", 13)]:
        f = d.styles[k].font
        f.name = "Calibri"
        f.size = Pt(size)
        f.color.rgb = RGBColor.from_string("173655")
    d.add_paragraph(r["agency"], style="Subtitle")
    d.add_heading(r["name"], 0)
    d.add_heading(volume + " proposal", 1)
    return d


def workbook(r):
    w = Workbook()
    s = w.active
    s.title = "Offer"
    p = r["publication"]
    code = r["currency"]
    for a, b in [
        (p["company"], r["source"]),
        ("Firm offer component", code),
        *p["prices"],
        ("Total proposed price", p["offer"]),
    ]:
        n = s.max_row + 1 if s["A1"].value else 1
        for j, value in enumerate((a, b), 1):
            c = s.cell(n, j)
            if isinstance(value, int):
                c.value = value / 100
                c.number_format = "#,##0.00"
            else:
                c.value = value
                c.data_type = "s"
            c.alignment = Alignment(wrap_text=True, vertical="center")
            dark = n <= 2 or n == len(p["prices"]) + 3
            c.font = Font(
                name="Calibri", size=12, bold=dark, color="FFFFFF" if dark else "193957"
            )
            c.fill = PatternFill(
                "solid", fgColor="15596B" if dark else ("EAF1F7" if n % 2 else "FFFFFF")
            )
        s.row_dimensions[n].height = 35
    s.column_dimensions["A"].width = 56
    s.column_dimensions["B"].width = 32
    s.freeze_panes = "A3"
    s.sheet_view.showGridLines = False
    b = io.BytesIO()
    w.save(b)
    return b.getvalue()


def build(r, t, preview=False, attachments=()):
    import domain

    require(r.get("publication"), "Prepare volumes")
    if not preview:
        require(
            domain.ready(r, t)
            and not issues(r)
            and r.get("release") == r.get("digest"),
            "Final release verification required",
        )
    p = r["publication"]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        require(len(attachments) == len(p["attachments"]), "Missing annex")
        for i, ((key, content), meta) in enumerate(
            zip(attachments, p["attachments"]), 1
        ):
            require(
                key == meta["key"] == hashlib.sha256(content).hexdigest(),
                "Annex changed",
            )
            z.writestr("Annexes/" + meta["name"], content)
        for v in ("Technical", "Business", "Commercial"):
            d = document(r, v)
            if preview:
                d.sections[0].header.paragraphs[0].add_run("   •   DRAFT FOR REVIEW")
            if v == "Technical":
                d.add_heading("Executive summary", 2)
                d.add_paragraph(p["summary"])
                d.add_heading("Solution flow", 2)
                d.add_picture(
                    diagram(
                        list(
                            zip(
                                ("Input", "Processing", "Validation", "Output"),
                                p["architecture"],
                            )
                        )
                    ),
                    width=Inches(6.55),
                )
                d.add_heading("Delivery and acceptance", 2)
                steps = [
                    ("Baseline", "Confirm scope and controls"),
                    ("Implementation", "Produce agreed outputs"),
                    ("Verification", "Trace tests to requirements"),
                    ("Handover", "Record buyer decisions"),
                ]
                d.add_picture(diagram(steps), width=Inches(6.55))
                d.add_paragraph(p["acceptance"])
                leads = list(
                    dict.fromkeys(
                        expert(x["body"])["role"]
                        for x, vol in zip(r["req"], p["volumes"])
                        if vol == "Technical"
                    )
                )
                for lead in leads:
                    d.add_heading(lead + " responsibilities", 2)
                    d.add_paragraph(expert_method(lead))
            elif v == "Business":
                d.add_heading("Accountability and staffing", 2)
                d.add_paragraph(p["management"])
                d.add_picture(
                    diagram(
                        [
                            ("Workstream lead", "Prepare the evidence"),
                            ("Quality reviewer", "Check acceptance criteria"),
                            ("Program director", "Resolve exceptions"),
                            ("Buyer", "Confirm disposition"),
                        ]
                    ),
                    width=Inches(6.55),
                )
                d.add_heading("Proposal contact", 2)
                d.add_paragraph(p["contact"])
            else:
                d.add_heading("Total proposed price", 2)
                d.add_paragraph(money(p["offer"], r["currency"]))
                table = d.add_table(rows=0, cols=2)
                table.style = "Light Shading Accent 1"
                for name, amount in [("Component", "Amount"), *p["prices"]]:
                    a, b = table.add_row().cells
                    a.text = name
                    b.text = (
                        money(amount, r["currency"])
                        if isinstance(amount, int)
                        else amount
                    )
                d.add_heading("Price basis and commercial terms", 2)
                d.add_paragraph(p["terms"])
            for i, (x, vol) in enumerate(zip(r["req"], p["volumes"]), 1):
                if vol == v:
                    d.add_heading("R" + str(i) + "  /  " + x["body"][:220], 2)
                    if len(x["body"]) > 220:
                        d.add_paragraph(x["body"])
                    d.add_paragraph(x.get("response") or "RESPONSE REQUIRED")
            b = io.BytesIO()
            d.save(b)
            z.writestr(v + ".docx", b.getvalue())
        import packet

        z.writestr(
            "Crosswalk.csv",
            packet.sheet(
                [["Reference", "Instruction", "Volume", "Section"]]
                + [
                    [str(i), x["body"], vol, "R" + str(i)]
                    for i, (x, vol) in enumerate(zip(r["req"], p["volumes"]), 1)
                ]
            ),
        )
        z.writestr("Price-schedule.xlsx", workbook(r))
    out.seek(0)
    return out


def expert_method(role):
    return {
        "Health interoperability lead": "We will agree the exchange specification, map each source field and reconcile accepted and rejected records against source totals. The buyer will receive a discrepancy register and a repeatable acceptance script.",
        "Data engineering lead": "We will catalogue inputs and transformations, establish baseline quality measures and reconcile each published output to its source. Exceptions will retain their disposition and evidence of retest.",
        "Cloud architect": "We will document service dependencies and interface contracts, validate an environment against agreed loads and rehearse restoration. The handover includes deployment records and observed recovery times.",
        "Finance systems lead": "We will reconcile each batch against its source journal and isolate discrepancies for independent review. The acceptance record will identify outstanding exceptions and their resolution.",
        "Energy systems lead": "We will validate site and load assumptions with the buyer, record commissioning measurements against design limits and resolve open items before handover.",
    }.get(
        role,
        "We will map each obligation to its deliverable, accountable workstream and acceptance evidence. The workstream lead will track open decisions to closure with the buyer.",
    )
