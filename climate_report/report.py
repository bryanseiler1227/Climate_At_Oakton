"""Write the report as a Word document in the layout of the original paper."""
import re
import shutil
import subprocess
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

FONT = "Times New Roman"


def _style(style, size=12, bold=False, italic=False):
    style.font.name, style.font.size = FONT, Pt(size)
    style.font.bold, style.font.italic = bold, italic
    style.font.color.rgb = RGBColor(0, 0, 0)
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(a), FONT)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        fonts.attrib.pop(qn(a), None)
    style.paragraph_format.space_before = style.paragraph_format.space_after = Pt(0)
    style.paragraph_format.line_spacing = 2


def _field(run, code):
    for kind, text in (("begin", None), (None, code), ("end", None)):
        el = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            el.set(qn("w:fldCharType"), kind)
        else:
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def _runs(par, text):
    """*text* becomes italic (species names)."""
    for i, piece in enumerate(re.split(r"\*([^*]+)\*", text)):
        if piece:
            par.add_run(piece).italic = True if i % 2 else None


def write_docx(blocks, figures, ctx, path):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Inches(1)
    _style(doc.styles["Normal"])
    _style(doc.styles["Heading 1"], bold=True)
    _style(doc.styles["Heading 2"], bold=True, italic=True)
    _style(doc.styles["Caption"], size=10, italic=True)
    for h in ("Heading 1", "Heading 2"):
        doc.styles[h].paragraph_format.keep_with_next = True

    title = f"Climate at {ctx.name}"
    doc.core_properties.title, doc.core_properties.author = title, ctx.author
    head = sec.header.paragraphs[0]
    head.paragraph_format.line_spacing = 1
    head.style.paragraph_format.tab_stops.clear_all()      # Word's default header tabs would catch the number mid-page
    head.paragraph_format.tab_stops.add_tab_stop(Inches(6.5), alignment=2)
    head.add_run(title.upper() + "\t")
    _field(head.add_run(), "PAGE")

    def center(text="", bold=False, italic=False):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.bold, r.italic = bold, italic

    for _ in range(7):
        center()
    center(title + ":", bold=True)
    center(f"A Statistical Analysis of Climate Patterns {ctx.near[0].upper() + ctx.near[1:]}", bold=True)
    center()
    for line in (ctx.author, ctx.affiliation):
        if line:
            center(line)
    center()
    center(date.today().strftime("%B %Y"))

    page_break_before = {"Abstract", "Introduction", "Methods", "Results", "Management Recommendations", "Conclusion", "References"}
    for kind, *rest in blocks:
        if kind == "h1":
            p = doc.add_heading(rest[0], 1)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.page_break_before = rest[0] in page_break_before
        elif kind == "h2":
            p = doc.add_heading(rest[0], 2)
            p.paragraph_format.first_line_indent = Inches(0.5)
        elif kind == "p":
            p = doc.add_paragraph()
            p.paragraph_format.first_line_indent = Inches(0.5)
            _runs(p, rest[0])
        elif kind == "ref":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Inches(0.5), Inches(-0.5)
            _runs(p, rest[0])
        elif kind == "fig":
            key, caption = rest
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.line_spacing = 1
            p.paragraph_format.keep_with_next = True
            pic = p.add_run().add_picture(str(figures[key]), width=Inches(5.8))
            pic._inline.docPr.set("descr", caption)
            c = doc.add_paragraph(caption, style="Caption")
            c.alignment = WD_ALIGN_PARAGRAPH.CENTER
            c.paragraph_format.line_spacing = 1.15
            c.paragraph_format.space_after = Pt(12)
    doc.save(path)
    return path


def to_pdf(path):
    """Also make a PDF when LibreOffice is installed. Word users can use File > Save As > PDF."""
    exe = shutil.which("soffice") or shutil.which("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    if not exe:
        return None
    try:
        subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", str(path.parent), str(path)],
                       check=True, capture_output=True, timeout=180)
    except (subprocess.SubprocessError, OSError):
        return None
    pdf = path.with_suffix(".pdf")
    return pdf if pdf.exists() else None


def write_checklist(ctx, llm, error, path):
    """What a person should look at before relying on the report."""
    s, L = ctx.station, []
    L += [f"# Before you share: Climate at {ctx.name}", "",
          "The numbers, figures, and Results text come straight from the station data. Check these by hand:", "",
          f"- [ ] **Station fits the site.** {s.label} is {s.distance:.0f} miles away."
          + (f" It sits about {abs(ctx.elevation_gap):,.0f} ft {'below' if ctx.elevation_gap < 0 else 'above'} the site."
             if ctx.elevation_gap is not None else " Elevation could not be checked.")]
    if llm:
        L += ["- [ ] **Recommendations make sense** to someone who knows the site."]
        for p in llm["problems"]:
            L.append(f"- [ ] **Unresolved check:** {p}")
        L += [f"- [ ] **Source not read:** {u}" for u in llm["unread"]]
        if llm["species"]:
            L += ["", "## Species claims to verify", ""]
            L += [f"- [ ] {x['common_name']} ({x['scientific_name'].strip('*')}): {x['claim']} [source]({x['source_url']})" for x in llm["species"]]
        L += ["", "## Research notes the recommendations were written from", "", llm["notes"]]
    else:
        L.append("- [ ] **Recommendations are generic.** The language model was not used"
                 + (f" ({error})" if error else "") + ", so add species and practices for this site yourself.")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
