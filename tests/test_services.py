from io import BytesIO
from email.message import Message
from unittest.mock import patch

import pandas as pd
import pytest

from database import db
from services import pdf_service
from services.pdf_service import _draw_quality_code
from services.data_service import (
    extract_google_drive_file_id,
    find_duplicates,
    get_data_for_template,
    missing_summary,
    read_google_drive_source,
    read_source,
)
from services.template_service import extract_variables, render_template
from services.template_service import apply_conditions, find_auto_mapping, normalize_name, resolve_row_values


def test_extract_and_render_variables():
    content = "Bonjour {{PRENOM}} {{NOM}}, inscription {{NUM_INSCRIPTION}}."
    assert extract_variables(content) == ["PRENOM", "NOM", "NUM_INSCRIPTION"]
    assert render_template(content, {
        "PRENOM": "Sara",
        "NOM": "BEN SALEM",
        "NUM_INSCRIPTION": "ISSA20260001",
    }) == "Bonjour Sara BEN SALEM, inscription ISSA20260001."


def test_missing_and_duplicate_summary():
    df = pd.DataFrame({
        "NOM": ["A", "B", "A"],
        "CIN": ["1", None, "1"],
    })
    missing = missing_summary(df)
    assert missing.loc[missing["Colonne"] == "CIN", "Cellules vides"].item() == 1
    assert find_duplicates(df, "CIN") == 2


def test_read_source_keeps_excel_sheets_and_cleans_each_sheet():
    workbook = BytesIO()
    with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
        pd.DataFrame({" NOM ": ["A", None], "Unnamed: 1": [None, None]}).to_excel(
            writer, sheet_name="Modèle A", index=False
        )
        pd.DataFrame({"CIN": ["123"]}).to_excel(writer, sheet_name="Modèle B", index=False)
    content = workbook.getvalue()

    class UploadedWorkbook(BytesIO):
        def __init__(self, value):
            super().__init__(value)
            self.name = "personnes.xlsx"
            self.size = len(value)

    sheets, source_name = read_source(UploadedWorkbook(content))

    assert source_name == "personnes.xlsx"
    assert list(sheets) == ["Modèle A", "Modèle B"]
    assert list(sheets["Modèle A"].columns) == ["NOM"]
    assert sheets["Modèle A"].to_dict("records") == [{"NOM": "A"}]


def test_saving_existing_template_updates_it_and_preserves_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "attestations.db")
    db.init_db()
    settings = {
        "mappings": {"NOM": "Nom"},
        "fixed_values": {"LIEU": "Sousse"},
        "quality_code": "Q-2026-01",
    }
    template_id = db.save_template(
        "Ancien modèle",
        "html",
        "<p>Ancien contenu</p>",
        settings,
        "modele.html",
    )

    updated_id = db.save_template(
        "Modèle modifié",
        "html",
        "<p>Nouveau contenu</p>",
        db.get_template_settings(template_id),
        "modele.html",
        template_id,
    )

    assert updated_id == template_id
    assert len(db.list_templates()) == 1
    updated = db.get_template(template_id)
    assert updated["name"] == "Modèle modifié"
    assert updated["content"] == "<p>Nouveau contenu</p>"
    assert db.get_template_settings(template_id) == settings


def test_quality_code_is_drawn_vertically_at_bottom_right():
    class RecordingCanvas:
        def __init__(self):
            self.calls = []

        def saveState(self):
            self.calls.append(("saveState",))

        def setFont(self, font_name, size):
            self.calls.append(("setFont", font_name, size))

        def translate(self, x, y):
            self.calls.append(("translate", x, y))

        def rotate(self, angle):
            self.calls.append(("rotate", angle))

        def drawString(self, x, y, text):
            self.calls.append(("drawString", x, y, text))

        def restoreState(self):
            self.calls.append(("restoreState",))

    page_canvas = RecordingCanvas()
    _draw_quality_code(page_canvas, " Q-2026-01 ", "AppFont")

    assert page_canvas.calls[0] == ("saveState",)
    assert ("rotate", 90) in page_canvas.calls
    assert ("drawString", 0, 0, "Q-2026-01") in page_canvas.calls
    assert page_canvas.calls[-1] == ("restoreState",)


def test_quality_code_is_added_to_each_pdf_output(tmp_path, monkeypatch):
    drawn_codes = []
    draw_quality_code = pdf_service._draw_quality_code

    def record_quality_code(page_canvas, quality_code, font_name):
        drawn_codes.append(quality_code)
        draw_quality_code(page_canvas, quality_code, font_name)

    monkeypatch.setattr(pdf_service, "register_font", lambda: "Helvetica")
    monkeypatch.setattr(pdf_service, "_draw_quality_code", record_quality_code)

    pdf_path = tmp_path / "attestation.pdf"
    combined_path = tmp_path / "combined.pdf"
    pdf_service.generate_pdf("<h1>Attestation</h1>", pdf_path, quality_code="Q-2026")
    preview = pdf_service.get_pdf_preview("<h1>Attestation</h1>", quality_code="Q-2026")
    pdf_service.generate_combined_pdf(
        ["<h1>Attestation</h1>"],
        combined_path,
        quality_code="Q-2026",
    )

    assert pdf_path.is_file()
    assert preview.startswith(b"%PDF")
    assert combined_path.is_file()
    assert drawn_codes == ["Q-2026", "Q-2026", "Q-2026"]


def test_template_uses_matching_sheet_or_single_sheet_fallback():
    model_a = pd.DataFrame({"NOM": ["A"]})
    model_b = pd.DataFrame({"NOM": ["B"]})

    assert get_data_for_template(
        {"Modèle A": model_a, "Modèle B": model_b}, " modèle a "
    ) is model_a
    assert get_data_for_template({"Feuille quelconque": model_a}, "Modèle A") is model_a
    assert get_data_for_template({"Modèle A": model_a, "Modèle B": model_b}, "Modèle C") is None


def test_extract_google_drive_file_id_from_share_links():
    assert extract_google_drive_file_id(
        "https://drive.google.com/file/d/abc_123-XYZ/view?usp=sharing"
    ) == "abc_123-XYZ"
    assert extract_google_drive_file_id(
        "https://docs.google.com/spreadsheets/d/sheet_123/edit"
    ) == "sheet_123"
    assert extract_google_drive_file_id(
        "https://drive.google.com/open?id=query_123"
    ) == "query_123"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/file/d/abc123",
        "http://drive.google.com/file/d/abc123/view",
        "https://drive.google.com/file/d/invalid%2Fid/view",
    ],
)
def test_extract_google_drive_file_id_rejects_invalid_links(url):
    with pytest.raises(ValueError):
        extract_google_drive_file_id(url)


def test_read_google_drive_source_parses_downloaded_excel():
    workbook = BytesIO()
    pd.DataFrame({"Client_ID": ["C001", "C002"]}).to_excel(
        workbook, index=False, engine="openpyxl"
    )
    headers = Message()
    headers.add_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    headers.add_header("Content-Disposition", "attachment", filename="clients.xlsx")

    class FakeResponse:
        def __init__(self):
            self.headers = headers
            self.closed = False

        def geturl(self):
            return "https://drive.usercontent.google.com/download?id=file_123"

        def read(self, size):
            return workbook.getvalue()[:size]

        def close(self):
            self.closed = True

    response = FakeResponse()
    with patch("services.data_service._open_google_drive_url", return_value=response) as open_url:
        sheets, source_name = read_google_drive_source(
            "https://drive.google.com/file/d/file_123/view?usp=sharing"
        )

    assert open_url.call_args.args[0].startswith("https://drive.google.com/uc?")
    assert source_name == "clients.xlsx"
    assert sheets["Sheet1"]["Client_ID"].tolist() == ["C001", "C002"]
    assert response.closed


def test_google_sheets_links_use_excel_export():
    headers = Message()
    headers.add_header("Content-Type", "text/html")
    response = type(
        "FakeResponse",
        (),
        {
            "headers": headers,
            "geturl": lambda self: "https://docs.google.com/spreadsheets/export",
            "read": lambda self, size: b"<html>not downloaded</html>",
            "close": lambda self: None,
        },
    )()
    with patch("services.data_service._open_google_drive_url", return_value=response) as open_url:
        with pytest.raises(ValueError, match="page web"):
            read_google_drive_source(
                "https://docs.google.com/spreadsheets/d/sheet_123/edit"
            )

    assert open_url.call_args.args[0] == (
        "https://docs.google.com/spreadsheets/d/sheet_123/export?format=xlsx"
    )


def test_adaptive_template_condition():
    template = "<p>Commun</p>{{IF:FONCTION=Enseignant}}<p>Exerce comme enseignant</p>{{ELSE}}<p>Est étudiant</p>{{ENDIF}}"
    teacher = apply_conditions(template, {"FONCTION": "Enseignant"})
    student = apply_conditions(template, {"FONCTION": "Étudiant"})
    assert "Exerce comme enseignant" in teacher
    assert "Est étudiant" not in teacher
    assert "Est étudiant" in student


def test_auto_mapping_and_row_resolution():
    assert normalize_name("Année universitaire") == "ANNEE_UNIVERSITAIRE"
    assert find_auto_mapping("NUM_INSCRIPTION", ["Nom", "Num inscription", "CIN"]) == "Num inscription"
    values = resolve_row_values(
        {"NOM": "Ben Salem", "CIN": None},
        {"NOM": "NOM", "CIN": "CIN"},
        {"LIEU": "Sousse"},
        "Afficher « — »",
    )
    assert values == {"LIEU": "Sousse", "NOM": "Ben Salem", "CIN": "—"}
