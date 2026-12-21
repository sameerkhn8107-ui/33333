"""Real document rendering from agent-written markdown. Every output is re-opened/validated before it is stored."""
import csv
import io
import re
import zipfile

FORMATS = {
    "pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "csv": "text/csv", "txt": "text/plain", "md": "text/markdown", "png": "image/png", "jpg": "image/jpeg", "zip": "application/zip",
}


def parse(md: str) -> list:
    """-> blocks: (h, level, text) | (p, text) | (li, text) | (table, rows)"""
    blocks, table = [], []
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                table.append(cells)
            continue
        if table:
            blocks.append(("table", table))
            table = []
        if not line.strip():
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            blocks.append(("h", len(m.group(1)), clean(m.group(2))))
        elif re.match(r"^\s*([-*•]|\d+[.)])\s+", line):
            blocks.append(("li", clean(re.sub(r"^\s*([-*•]|\d+[.)])\s+", "", line))))
        else:
            blocks.append(("p", clean(line)))
    if table:
        blocks.append(("table", table))
    return blocks


def clean(t: str) -> str:
    return re.sub(r"\*\*|__|`", "", t).strip()


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("$", "").replace("₹", "").replace("%", "").strip())
    except ValueError:
        return None


def pdf(title, blocks):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape
    buf = io.BytesIO()
    st = getSampleStyleSheet()
    story = [Paragraph(escape(title), st["Title"]), Spacer(1, 8)]
    bullets = []

    def flush():
        if bullets:
            story.append(ListFlowable([ListItem(Paragraph(escape(b), st["BodyText"])) for b in bullets], bulletType="bullet"))
            bullets.clear()
    for b in blocks:
        if b[0] == "li":
            bullets.append(b[1])
            continue
        flush()
        if b[0] == "h":
            story.append(Paragraph(escape(b[2]), st["Heading%d" % min(b[1] + 0, 3)]))
        elif b[0] == "p":
            story.append(Paragraph(escape(b[1]), st["BodyText"]))
        else:
            data = [[Paragraph(escape(c), st["BodyText"]) for c in r] for r in b[1]]
            t = Table(data, repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEF6"))]))
            story += [t, Spacer(1, 8)]
    flush()
    SimpleDocTemplate(buf, pagesize=A4, title=title, leftMargin=48, rightMargin=48).build(story)
    return buf.getvalue()


def docx(title, blocks):
    from docx import Document
    d = Document()
    d.add_heading(title, 0)
    for b in blocks:
        if b[0] == "h":
            d.add_heading(b[2], min(b[1], 3))
        elif b[0] == "p":
            d.add_paragraph(b[1])
        elif b[0] == "li":
            d.add_paragraph(b[1], style="List Bullet")
        else:
            rows = b[1]
            cols = max(len(r) for r in rows)
            t = d.add_table(rows=len(rows), cols=cols)
            t.style = "Table Grid"
            for i, r in enumerate(rows):
                for j, c in enumerate(r):
                    t.cell(i, j).text = c
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def xlsx(title, blocks):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    tables = [b[1] for b in blocks if b[0] == "table"]
    ws = wb.active
    if not tables:
        ws.title = "Content"
        ws.append([title])
        for b in blocks:
            ws.append([b[2] if b[0] == "h" else b[1]])
    for n, rows in enumerate(tables):
        sh = ws if n == 0 else wb.create_sheet()
        sh.title = f"Table {n + 1}"
        for i, r in enumerate(rows):
            sh.append([(_num(c) if i and _num(c) is not None else c) for c in r])
        for c in sh[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="EEEEF6")
        last = len(rows)
        numeric = [j for j in range(len(rows[0])) if last > 1 and all(_num(r[j]) is not None for r in rows[1:] if j < len(r))]
        if numeric and last > 1:
            sh.cell(row=last + 1, column=1, value="Total").font = Font(bold=True)
            for j in numeric:
                col = chr(65 + j)
                sh.cell(row=last + 1, column=j + 1, value=f"=SUM({col}2:{col}{last})").font = Font(bold=True)
            ch = BarChart()
            ch.title = rows[0][numeric[0]]
            ch.add_data(Reference(sh, min_col=numeric[0] + 1, min_row=1, max_row=last), titles_from_data=True)
            ch.set_categories(Reference(sh, min_col=1, min_row=2, max_row=last))
            sh.add_chart(ch, f"{chr(65 + len(rows[0]) + 1)}2")
        for col in sh.columns:
            sh.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 50)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pptx(title, blocks):
    from pptx import Presentation
    from pptx.util import Pt
    p = Presentation()
    s = p.slides.add_slide(p.slide_layouts[0])
    s.shapes.title.text = title
    s.placeholders[1].text = "Generated by TEAMLO AI"
    slides, cur = [], None
    for b in blocks:
        if b[0] == "h":
            cur = [b[2], []]
            slides.append(cur)
        else:
            if cur is None:
                cur = ["Overview", []]
                slides.append(cur)
            if b[0] == "table":
                cur[1] += [" | ".join(r) for r in b[1][:8]]
            else:
                cur[1].append(b[1])
    for head, items in slides:
        for k in range(0, max(len(items), 1), 7):
            sl = p.slides.add_slide(p.slide_layouts[1])
            sl.shapes.title.text = head if k == 0 else f"{head} (cont.)"
            tf = sl.placeholders[1].text_frame
            chunk = items[k:k + 7] or [""]
            tf.text = chunk[0][:220]
            for it in chunk[1:]:
                para = tf.add_paragraph()
                para.text = it[:220]
            for para in tf.paragraphs:
                for r in para.runs:
                    r.font.size = Pt(16)
    buf = io.BytesIO()
    p.save(buf)
    return buf.getvalue()


def image(title, blocks, fmt):
    from PIL import Image, ImageDraw, ImageFont
    import textwrap
    W, H = 1240, 1754
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    try:
        big, small = ImageFont.truetype("DejaVuSans-Bold.ttf", 48), ImageFont.truetype("DejaVuSans.ttf", 26)
    except OSError:
        big = small = ImageFont.load_default()
    d.rectangle([0, 0, W, 180], fill="#16161D")
    d.text((60, 60), title[:40], font=big, fill="white")
    y = 230
    for b in blocks:
        txt = b[2] if b[0] == "h" else ("• " + b[1] if b[0] == "li" else (" | ".join(b[1][0]) if b[0] == "table" else b[1]))
        for ln in textwrap.wrap(txt, 80) or [""]:
            if y > H - 60:
                break
            d.text((60, y), ln, font=small, fill="#16161D" if b[0] != "h" else "#5B4BDB")
            y += 38
        y += 8
    buf = io.BytesIO()
    im.save(buf, "PNG" if fmt == "png" else "JPEG", quality=90)
    return buf.getvalue()


def render(title: str, md: str, fmt: str) -> bytes:
    if fmt not in FORMATS:
        raise ValueError("Unsupported format")
    if len(md.strip()) < 20:
        raise ValueError("The generated content is empty; nothing to export")
    blocks = parse(md)
    if fmt == "md":
        data = f"# {title}\n\n{md}".encode()
    elif fmt == "txt":
        data = (title + "\n\n" + "\n".join(b[2] if b[0] == "h" else (" | ".join(" | ".join(r) for r in b[1]) if b[0] == "table" else b[1]) for b in blocks)).encode()
    elif fmt == "csv":
        rows = next((b[1] for b in blocks if b[0] == "table"), None) or [[b[2] if b[0] == "h" else (b[1] if b[0] != "table" else "")] for b in blocks]
        s = io.StringIO()
        csv.writer(s).writerows(rows)
        data = s.getvalue().encode()
    elif fmt == "zip":
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("document.md", f"# {title}\n\n{md}")
            zf.writestr("document.pdf", pdf(title, blocks))
            zf.writestr("document.docx", docx(title, blocks))
            if any(b[0] == "table" for b in blocks):
                zf.writestr("tables.xlsx", xlsx(title, blocks))
        data = z.getvalue()
    elif fmt in ("png", "jpg"):
        data = image(title, blocks, fmt)
    else:
        data = {"pdf": pdf, "docx": docx, "xlsx": xlsx, "pptx": pptx}[fmt](title, blocks)
    validate(data, fmt)
    return data


def validate(data: bytes, fmt: str):
    if len(data) < 40:
        raise ValueError("Rendered file is empty")
    if fmt in ("docx", "xlsx", "pptx", "zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip() is not None:
                raise ValueError("Rendered file is corrupt")
    if fmt == "pdf" and not data.startswith(b"%PDF"):
        raise ValueError("Rendered PDF is invalid")


def extract_text(data: bytes, ctype: str, name: str) -> str:
    """Text from uploaded documents for AI analysis."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    try:
        if ext == "docx":
            from docx import Document
            return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
        if ext == "xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
            return "\n".join(" | ".join(str(c) for c in r if c is not None) for sh in wb for r in sh.iter_rows(values_only=True))
        if ext == "pptx":
            from pptx import Presentation
            return "\n".join(sh.text_frame.text for s in Presentation(io.BytesIO(data)).slides for sh in s.shapes if sh.has_text_frame)
        if ext == "pdf":
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages[:40])
        if ctype.startswith("text/") or ext in ("txt", "md", "csv", "json"):
            return data.decode("utf-8", "ignore")
    except Exception as e:  # noqa: BLE001
        return f"(could not read file: {e})"
    return ""
