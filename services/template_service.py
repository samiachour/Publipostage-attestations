from html import escape, unescape
from html.parser import HTMLParser
import re
import unicodedata
from typing import Iterable, Mapping

from pandas import isna


VARIABLE_PATTERN = re.compile(r"\{\{\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_]*)\s*\}\}")
CONDITION_PATTERN = re.compile(
    r"\{\{\s*IF\s*:\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_]*)\s*(=|!=)\s*([^}]+)\}\}"
    r"(.*?)"
    r"\{\{\s*ENDIF\s*\}\}",
    re.IGNORECASE | re.DOTALL,
)
ELSE_PATTERN = re.compile(r"\{\{\s*ELSE\s*\}\}", re.IGNORECASE)
PARAGRAPH_PATTERN = re.compile(r"<p\b[^>]*>.*?</p\s*>", re.IGNORECASE | re.DOTALL)
ALLOWED_TAGS = {
    "b", "blockquote", "br", "div", "em", "h1", "h2", "h3", "i", "li",
    "ol", "p", "span", "strong", "u", "ul",
}
VOID_TAGS = {"br"}
DANGEROUS_TAGS = {"iframe", "object", "script", "style", "svg"}
HIDE_MISSING_PARAGRAPHS_RULE = "Masquer le paragraphe entier qui contient le champ vide"


def extract_variables(template: str) -> list[str]:
    variables = []
    for variable in VARIABLE_PATTERN.findall(template):
        if variable.lower() not in {"if", "endif", "else"} and ":" not in variable:
            if not re.match(r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_]*$", variable):
                continue
            if variable not in variables:
                variables.append(variable)
    for match in re.finditer(r"\{\{\s*IF\s*:\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_]*)", template, re.I):
        variables.append(match.group(1)) if match.group(1) not in variables else None
    return variables


class _TemplateHTMLSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.output: list[str] = []
        self.open_tags: list[str] = []
        self.skipped_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skipped_depth:
            if tag in DANGEROUS_TAGS:
                self.skipped_depth += 1
            return
        if tag in DANGEROUS_TAGS:
            self.skipped_depth = 1
            return
        if tag not in ALLOWED_TAGS:
            return

        normalized_tag = "p" if tag == "div" else tag
        if normalized_tag == "p" and "p" in self.open_tags:
            self._close_through("p")
        safe_attrs = self._safe_attributes(attrs)
        self.output.append(f"<{normalized_tag}{safe_attrs}>")
        if normalized_tag not in VOID_TAGS:
            self.open_tags.append(normalized_tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.skipped_depth:
            if tag in DANGEROUS_TAGS:
                self.skipped_depth -= 1
            return
        if tag in DANGEROUS_TAGS or tag not in ALLOWED_TAGS:
            return
        self._close_through("p" if tag == "div" else tag)

    def handle_data(self, data: str) -> None:
        if not self.skipped_depth:
            self.output.append(escape(data))

    def _safe_attributes(self, attrs: list[tuple[str, str | None]]) -> str:
        safe_styles = []
        for name, value in attrs:
            if name.lower() != "style" or not value:
                continue
            for declaration in value.split(";"):
                property_name, separator, property_value = declaration.partition(":")
                property_name = property_name.strip().lower()
                property_value = property_value.strip().lower()
                allowed_values = {
                    "text-align": {"left", "center", "right", "justify"},
                    "font-weight": {"normal", "bold"},
                    "font-style": {"normal", "italic"},
                    "text-decoration": {"none", "underline", "line-through"},
                }
                if (
                    separator
                    and property_name in allowed_values
                    and property_value in allowed_values[property_name]
                ):
                    safe_styles.append(f"{property_name}: {property_value}")
        return f' style="{escape("; ".join(safe_styles), quote=True)}"' if safe_styles else ""

    def _close_through(self, tag: str) -> None:
        if tag not in self.open_tags:
            return
        while self.open_tags:
            open_tag = self.open_tags.pop()
            self.output.append(f"</{open_tag}>")
            if open_tag == tag:
                break

    def get_html(self) -> str:
        while self.open_tags:
            self.output.append(f"</{self.open_tags.pop()}>")
        return "".join(self.output)


def sanitize_template_html(template: str) -> str:
    sanitizer = _TemplateHTMLSanitizer()
    sanitizer.feed(unescape(template))
    sanitizer.close()
    return sanitizer.get_html().strip()


def render_template(
    template: str,
    values: dict[str, str],
    *,
    hide_missing_paragraphs: bool = False,
    escape_values: bool = True,
) -> str:
    if hide_missing_paragraphs:
        def keep_paragraph(match: re.Match[str]) -> str:
            variables = VARIABLE_PATTERN.findall(match.group(0))
            if any(not str(values.get(variable, "")).strip() for variable in variables):
                return ""
            return match.group(0)

        template = PARAGRAPH_PATTERN.sub(keep_paragraph, template)

    def replace(match):
        value = str(values.get(match.group(1), ""))
        return escape(value) if escape_values else value

    return VARIABLE_PATTERN.sub(replace, template)


def normalize_name(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")


def find_auto_mapping(variable: str, columns: Iterable[str]) -> str | None:
    expected = normalize_name(variable)
    for column in columns:
        if normalize_name(column) == expected:
            return str(column)
    return None


def apply_conditions(template: str, row: Mapping[str, object]) -> str:
    def replace_condition(match):
        key, operator, expected, body = match.groups()
        actual = ""
        for row_key, row_value in row.items():
            if normalize_name(row_key) == normalize_name(key):
                actual = "" if row_value is None else str(row_value)
                break
        actual = actual.strip().casefold()
        expected = expected.strip().strip("\"'")
        is_match = actual == expected.casefold()
        if operator == "!=":
            is_match = not is_match
        if ELSE_PATTERN.search(body):
            true_body, false_body = ELSE_PATTERN.split(body, maxsplit=1)
            return true_body if is_match else false_body
        return body if is_match else ""

    previous = None
    rendered = template
    while rendered != previous:
        previous = rendered
        rendered = CONDITION_PATTERN.sub(replace_condition, rendered)
    return rendered


def resolve_row_values(
    row: Mapping[str, object],
    mappings: Mapping[str, str],
    fixed_values: Mapping[str, str],
    missing_rule: str = "Conserver vide",
) -> dict[str, str]:
    values = dict(fixed_values)
    for variable, column in mappings.items():
        value = row.get(column)
        try:
            is_missing = value is None or bool(isna(value))
        except (TypeError, ValueError):
            is_missing = value is None
        if is_missing or (isinstance(value, str) and not value.strip()):
            value = {
                "Afficher « Non renseigné »": "Non renseigné",
                "Afficher « — »": "—",
            }.get(missing_rule, "")
        values[variable] = str(value)
    return values
