from io import BytesIO
from pathlib import Path

from html.parser import HTMLParser

from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate
from reportlab.pdfgen import canvas

from services.template_service import sanitize_template_html
from services.verification_service import create_qr_png


class _PDFHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str, str]] = []
        self.parts: list[str] = []
        self.block_tag = ""
        self.alignment = ""
        self.list_stack: list[tuple[str, int]] = []
        self.inline_stack: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag in {"p", "h1", "h2", "h3", "li", "blockquote"}:
            self._finish_block()
            self.block_tag = tag
            self.alignment = self._alignment(attributes.get("style", ""))
            if tag == "li":
                if self.list_stack and self.list_stack[-1][0] == "ol":
                    list_tag, number = self.list_stack[-1]
                    self.list_stack[-1] = (list_tag, number + 1)
                    self.parts.append(f"{number}. ")
                else:
                    self.parts.append("• ")
        elif tag in {"ul", "ol"}:
            self.list_stack.append((tag, 1))
        elif tag == "br":
            self.parts.append("<br/>")
        else:
            opening, closing = self._inline_markup(tag, attributes)
            if opening:
                self.parts.append(opening)
                self.inline_stack.append((tag, closing))

    def handle_endtag(self, tag: str) -> None:
        if tag in {"p", "h1", "h2", "h3", "li", "blockquote"}:
            self._finish_block()
        elif tag in {"ul", "ol"} and self.list_stack:
            self.list_stack.pop()
        else:
            for index in range(len(self.inline_stack) - 1, -1, -1):
                if self.inline_stack[index][0] == tag:
                    while len(self.inline_stack) > index:
                        _, closing = self.inline_stack.pop()
                        self.parts.append(closing)
                    break

    def handle_data(self, data: str) -> None:
        from xml.sax.saxutils import escape as escape_xml

        self.parts.append(escape_xml(data))

    @staticmethod
    def _alignment(style: str) -> str:
        for declaration in style.split(";"):
            property_name, separator, value = declaration.partition(":")
            if separator and property_name.strip().lower() == "text-align":
                return value.strip().lower()
        return ""

    @staticmethod
    def _inline_markup(tag: str, attrs: dict[str, str | None]) -> tuple[str, str]:
        wrappers = {
            "b": "b",
            "strong": "b",
            "i": "i",
            "em": "i",
            "u": "u",
        }
        wrapper = wrappers.get(tag)
        if tag == "span":
            style = attrs.get("style", "") or ""
            if "font-weight: bold" in style:
                wrapper = "b"
            elif "font-style: italic" in style:
                wrapper = "i"
            elif "text-decoration: underline" in style:
                wrapper = "u"
        if wrapper:
            return f"<{wrapper}>", f"</{wrapper}>"
        return "", ""

    def _finish_block(self) -> None:
        text = "".join(self.parts).strip()
        if text:
            self.blocks.append((text, self.block_tag, self.alignment))
        self.parts.clear()
        self.block_tag = ""
        self.alignment = ""


def _html_to_paragraphs(html_content: str, font_name: str) -> list[Paragraph]:
    parser = _PDFHTMLParser()
    parser.feed(sanitize_template_html(html_content))
    parser.close()
    parser._finish_block()

    base_styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "AttestationBody",
        parent=base_styles["BodyText"],
        fontName=font_name,
        fontSize=11,
        leading=16,
        spaceAfter=8,
    )
    heading = ParagraphStyle(
        "AttestationHeading",
        parent=base_styles["Title"],
        fontName=font_name,
        fontSize=18,
        leading=22,
        spaceAfter=18,
    )
    alignments = {
        "left": TA_LEFT,
        "center": TA_CENTER,
        "right": TA_RIGHT,
        "justify": TA_JUSTIFY,
    }

    paragraphs = []
    for index, (text, tag, alignment) in enumerate(parser.blocks):
        if tag == "h1" or (index == 0 and not tag):
            parent = heading
        elif tag == "h2":
            parent = ParagraphStyle(
                f"AttestationSubheading{index}",
                parent=heading,
                fontSize=15,
                leading=19,
                alignment=TA_LEFT,
            )
        elif tag == "h3":
            parent = ParagraphStyle(
                f"AttestationMinorHeading{index}",
                parent=heading,
                fontSize=13,
                leading=17,
                alignment=TA_LEFT,
            )
        else:
            parent = body
        style = ParagraphStyle(
            f"AttestationParagraph{index}",
            parent=parent,
            alignment=alignments.get(alignment, parent.alignment),
        )
        paragraphs.append(Paragraph(text, style))
    return paragraphs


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


def _validated_image_path(path: str | Path | None) -> Path | None:
    if path is None:
        return None
    image_path = Path(path)
    if not image_path.is_file():
        raise FileNotFoundError(f"Image introuvable : {image_path}")
    return image_path


def _draw_image(
    page_canvas: canvas.Canvas,
    image_path: Path | None,
    x: float,
    y: float,
    width: float,
    height: float,
) -> None:
    if image_path is not None:
        page_canvas.drawImage(
            str(image_path),
            x,
            y,
            width=width,
            height=height,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )


def _draw_document_overlays(
    page_canvas: canvas.Canvas,
    *,
    quality_code: str,
    serial_number: str,
    logo_path: Path | None,
    signature_path: Path | None,
    stamp_path: Path | None,
    qr_png: bytes | None,
    font_name: str,
) -> None:
    page_canvas.saveState()
    try:
        _draw_image(page_canvas, logo_path, 20 * mm, A4[1] - 34 * mm, 45 * mm, 20 * mm)
        if serial_number:
            page_canvas.setFont(font_name, 8)
            page_canvas.drawRightString(
                A4[0] - 20 * mm,
                A4[1] - 18 * mm,
                f"N° {serial_number}",
            )
        if qr_png:
            page_canvas.drawImage(
                ImageReader(BytesIO(qr_png)),
                20 * mm,
                10 * mm,
                width=24 * mm,
                height=24 * mm,
                preserveAspectRatio=True,
                anchor="c",
                mask="auto",
            )
        _draw_image(page_canvas, signature_path, 88 * mm, 12 * mm, 42 * mm, 26 * mm)
        _draw_image(page_canvas, stamp_path, 145 * mm, 12 * mm, 26 * mm, 26 * mm)
        _draw_quality_code(page_canvas, quality_code, font_name)
    finally:
        page_canvas.restoreState()


def _page_callback(
    *,
    quality_code: str,
    serial_number: str,
    logo_path: str | Path | None,
    signature_path: str | Path | None,
    stamp_path: str | Path | None,
    qr_url: str | None,
    font_name: str,
):
    images = (
        _validated_image_path(logo_path),
        _validated_image_path(signature_path),
        _validated_image_path(stamp_path),
    )
    qr_png = create_qr_png(qr_url) if qr_url else None

    def draw_page(page_canvas: canvas.Canvas, _document) -> None:
        _draw_document_overlays(
            page_canvas,
            quality_code=quality_code,
            serial_number=serial_number,
            logo_path=images[0],
            signature_path=images[1],
            stamp_path=images[2],
            qr_png=qr_png,
            font_name=font_name,
        )

    return draw_page


def _document_margins(
    *,
    logo_path: str | Path | None,
    serial_number: str,
    signature_path: str | Path | None,
    stamp_path: str | Path | None,
    qr_url: str | None,
) -> tuple[float, float]:
    top_margin = 50 * mm if logo_path else (28 * mm if serial_number else 18 * mm)
    bottom_margin = 42 * mm if signature_path or stamp_path or qr_url else 18 * mm
    return top_margin, bottom_margin


def generate_pdf(
    html_content: str,
    output_path: str | Path,
    title: str = "Attestation",
    quality_code: str = "",
    *,
    serial_number: str = "",
    logo_path: str | Path | None = None,
    signature_path: str | Path | None = None,
    stamp_path: str | Path | None = None,
    qr_url: str | None = None,
) -> str:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    font_name = register_font()
    top_margin, bottom_margin = _document_margins(
        logo_path=logo_path,
        serial_number=serial_number,
        signature_path=signature_path,
        stamp_path=stamp_path,
        qr_url=qr_url,
    )
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
        title=title,
        author="Plateforme universitaire",
    )
    story = _html_to_paragraphs(html_content, font_name)

    draw_page = _page_callback(
        quality_code=quality_code,
        serial_number=serial_number,
        logo_path=logo_path,
        signature_path=signature_path,
        stamp_path=stamp_path,
        qr_url=qr_url,
        font_name=font_name,
    )

    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return str(output_path)


def generate_pdf_bytes(
    html_content: str,
    title: str = "Attestation",
    quality_code: str = "",
    *,
    serial_number: str = "",
    logo_path: str | Path | None = None,
    signature_path: str | Path | None = None,
    stamp_path: str | Path | None = None,
    qr_url: str | None = None,
) -> bytes:
    buffer = BytesIO()
    font_name = register_font()
    top_margin, bottom_margin = _document_margins(
        logo_path=logo_path,
        serial_number=serial_number,
        signature_path=signature_path,
        stamp_path=stamp_path,
        qr_url=qr_url,
    )

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
        title=title,
    )
    story = _html_to_paragraphs(html_content, font_name)

    draw_page = _page_callback(
        quality_code=quality_code,
        serial_number=serial_number,
        logo_path=logo_path,
        signature_path=signature_path,
        stamp_path=stamp_path,
        qr_url=qr_url,
        font_name=font_name,
    )

    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return buffer.getvalue()


def get_pdf_preview(
    html_content: str,
    title: str = "Attestation",
    quality_code: str = "",
    *,
    serial_number: str = "",
    logo_path: str | Path | None = None,
    signature_path: str | Path | None = None,
    stamp_path: str | Path | None = None,
    qr_url: str | None = None,
) -> bytes:
    return generate_pdf_bytes(
        html_content,
        title,
        quality_code,
        serial_number=serial_number,
        logo_path=logo_path,
        signature_path=signature_path,
        stamp_path=stamp_path,
        qr_url=qr_url,
    )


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
        story.extend(_html_to_paragraphs(content, font_name))

    def draw_footer(page_canvas, _document):
        _draw_quality_code(page_canvas, quality_code, font_name)

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return str(output_path)


def combine_pdf_files(input_paths: list[str | Path], output_path: str | Path) -> str:
    from pypdf import PdfWriter

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    try:
        for input_path in input_paths:
            writer.append(str(input_path))
        with output_path.open("wb") as output_file:
            writer.write(output_file)
    finally:
        writer.close()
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
