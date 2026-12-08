from io import BytesIO
from pathlib import Path

from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer
from reportlab.pdfgen import canvas


def register_font():
    candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    ]
    for path in candidates:
        if path.exists():
            try:
                pdfmetrics.registerFont(TTFont("AppFont", str(path)))
                return "AppFont"
            except Exception:
                continue
    return "Helvetica"


def html_to_plain_text(html: str) -> str:
    import html as html_module
    import re

    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.I)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return html_module.unescape(text).strip()


def _draw_quality_code(page_canvas: canvas.Canvas, quality_code: str, font_name: str) -> None:
    code = quality_code.strip()
    if not code:
        return
    page_canvas.saveState()
    try:
        page_canvas.setFont(font_name, 7)
        page_canvas.translate(A4[0] - 8 * mm, 12 * mm)
        page_canvas.rotate(90)
        page_canvas.drawString(0, 0, code)
    finally:
        page_canvas.restoreState()


def generate_pdf(
    html_content: str,
    output_path: str | Path,
    title: str = "Attestation",
    quality_code: str = "",
) -> str:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    font_name = register_font()
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
        author="Plateforme universitaire",
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "AttestationBody",
        parent=styles["BodyText"],
        fontName=font_name,
        fontSize=11,
        leading=16,
        alignment=TA_LEFT,
        spaceAfter=8,
    )
    heading = ParagraphStyle(
        "AttestationHeading",
        parent=styles["Title"],
        fontName=font_name,
        fontSize=18,
        leading=22,
        alignment=1,
        spaceAfter=18,
    )
    text = html_to_plain_text(html_content)
    blocks = [block.strip() for block in text.split("\n\n") if block.strip()]
    story = []
    for index, block in enumerate(blocks):
        block = block.replace("\n", "<br/>")
        story.append(Paragraph(block, heading if index == 0 else body))
        if index == 0:
            story.append(Spacer(1, 4 * mm))

    def draw_footer(page_canvas, _document):
        _draw_quality_code(page_canvas, quality_code, font_name)

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return str(output_path)


def generate_pdf_bytes(
    html_content: str,
    title: str = "Attestation",
    quality_code: str = "",
) -> bytes:
    buffer = BytesIO()
    font_name = register_font()
    class NumberedCanvas(canvas.Canvas):
        pass

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
    )
    styles = getSampleTextStyle(font_name)
    text = html_to_plain_text(html_content)
    story = []
    for index, block in enumerate([b.strip() for b in text.split("\n\n") if b.strip()]):
        block = block.replace("\n", "<br/>")
        story.append(Paragraph(block, styles["heading"] if index == 0 else styles["body"]))

    def draw_footer(page_canvas, _document):
        _draw_quality_code(page_canvas, quality_code, font_name)

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return buffer.getvalue()


def get_pdf_preview(
    html_content: str,
    title: str = "Attestation",
    quality_code: str = "",
) -> bytes:
    return generate_pdf_bytes(html_content, title, quality_code)


def generate_combined_pdf(
    contents: list[str],
    output_path: str | Path,
    quality_code: str = "",
) -> str:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    font_name = register_font()
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    styles = getSampleTextStyle(font_name)
    story = []
    for index, content in enumerate(contents):
        if index:
            story.append(PageBreak())
        for block_index, block in enumerate([b.strip() for b in html_to_plain_text(content).split("\n\n") if b.strip()]):
            block = block.replace("\n", "<br/>")
            story.append(Paragraph(block, styles["heading"] if block_index == 0 else styles["body"]))

    def draw_footer(page_canvas, _document):
        _draw_quality_code(page_canvas, quality_code, font_name)

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return str(output_path)


def getSampleTextStyle(font_name: str):
    styles = getSampleStyleSheet()
    return {
        "body": ParagraphStyle(
            "PreviewBody",
            parent=styles["BodyText"],
            fontName=font_name,
            fontSize=11,
            leading=16,
        ),
        "heading": ParagraphStyle(
            "PreviewHeading",
            parent=styles["Title"],
            fontName=font_name,
            fontSize=18,
            leading=22,
            alignment=1,
            spaceAfter=18,
        ),
    }
