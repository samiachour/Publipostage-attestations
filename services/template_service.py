import re
import unicodedata
from typing import Iterable, Mapping


VARIABLE_PATTERN = re.compile(r"\{\{\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_]*)\s*\}\}")
CONDITION_PATTERN = re.compile(
    r"\{\{\s*IF\s*:\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_]*)\s*(=|!=)\s*([^}]+)\}\}"
    r"(.*?)"
    r"\{\{\s*ENDIF\s*\}\}",
    re.IGNORECASE | re.DOTALL,
)
ELSE_PATTERN = re.compile(r"\{\{\s*ELSE\s*\}\}", re.IGNORECASE)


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


def render_template(template: str, values: dict[str, str]) -> str:
    def replace(match):
        return str(values.get(match.group(1), ""))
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
        if value is None or (hasattr(value, "strip") and not str(value).strip()):
            value = {"Afficher « Non renseigné »": "Non renseigné", "Afficher « — »": "—"}.get(missing_rule, "")
        elif str(value).strip() == "":
            value = {"Afficher « Non renseigné »": "Non renseigné", "Afficher « — »": "—"}.get(missing_rule, "")
        values[variable] = str(value)
    return values
