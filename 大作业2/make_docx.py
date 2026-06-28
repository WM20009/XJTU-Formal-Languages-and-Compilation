from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt


BASE = Path(__file__).resolve().parent
MD = BASE / "实验报告-QCompiler-A.md"
DOCX = BASE / "实验报告-QCompiler-A.docx"


def add_table(doc: Document, lines):
    rows = []
    for line in lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(set(c) <= {"-", ":"} for c in cells):
            continue
        rows.append(cells)
    if len(rows) < 1:
        return
    table = doc.add_table(rows=1, cols=len(rows[0]))
    table.style = "Table Grid"
    for i, cell in enumerate(rows[0]):
        table.rows[0].cells[i].text = cell
    for row in rows[1:]:
        cells = table.add_row().cells
        for i, cell in enumerate(row[: len(cells)]):
            cells[i].text = cell


def main():
    doc = Document()
    styles = doc.styles
    styles["Normal"].font.name = "宋体"
    styles["Normal"].font.size = Pt(10.5)

    lines = MD.read_text(encoding="utf-8").splitlines()
    i = 0
    in_code = False
    code_buf = []
    table_buf = []

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            if in_code:
                p = doc.add_paragraph()
                run = p.add_run("\n".join(code_buf))
                run.font.name = "Consolas"
                run.font.size = Pt(9)
                code_buf = []
                in_code = False
            else:
                in_code = True
            i += 1
            continue
        if in_code:
            code_buf.append(line)
            i += 1
            continue

        if line.startswith("|") and line.endswith("|"):
            table_buf.append(line)
            i += 1
            continue
        if table_buf:
            add_table(doc, table_buf)
            table_buf = []

        if not line.strip():
            i += 1
            continue
        if line.startswith("# "):
            p = doc.add_heading(line[2:].strip(), level=0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif line.startswith("## "):
            doc.add_heading(line[3:].strip(), level=1)
        elif line.startswith("### "):
            doc.add_heading(line[4:].strip(), level=2)
        elif line.startswith("- "):
            doc.add_paragraph(line[2:].strip(), style="List Bullet")
        elif re_numbered(line):
            text = line.split(". ", 1)[1]
            doc.add_paragraph(text, style="List Number")
        else:
            doc.add_paragraph(line)
        i += 1

    if table_buf:
        add_table(doc, table_buf)

    doc.save(DOCX)
    print(DOCX)


def re_numbered(line: str) -> bool:
    if ". " not in line:
        return False
    left = line.split(". ", 1)[0]
    return left.isdigit()


if __name__ == "__main__":
    main()
