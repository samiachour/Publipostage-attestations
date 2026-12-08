from io import BytesIO
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import pandas as pd


MAX_FILE_BYTES = 20 * 1024 * 1024
ALLOWED_SUFFIXES = {".xlsx", ".xls", ".csv"}
GOOGLE_DRIVE_HOSTS = {"drive.google.com", "docs.google.com"}


class _GoogleRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_google_url(newurl, allow_download_hosts=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _NamedBytesIO(BytesIO):
    def __init__(self, content: bytes, name: str):
        super().__init__(content)
        self.name = name
        self.size = len(content)


def validate_source(filename: str, size: int) -> None:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError("Format non pris en charge. Utilisez XLSX, XLS ou CSV.")
    if size > MAX_FILE_BYTES:
        raise ValueError("Le fichier dépasse la limite autorisée de 20 Mo.")


def extract_google_drive_file_id(share_url: str) -> str:
    parsed = urlsplit(share_url.strip())
    _validate_google_url(parsed.geturl())
    if parsed.hostname not in GOOGLE_DRIVE_HOSTS:
        raise ValueError("Utilisez un lien de partage Google Drive ou Google Sheets.")

    file_id = parse_qs(parsed.query).get("id", [None])[0]
    if not file_id:
        match = re.search(r"/d/([^/]+)", parsed.path)
        file_id = match.group(1) if match else None
    if not file_id or not re.fullmatch(r"[A-Za-z0-9_-]+", file_id):
        raise ValueError("Le lien ne contient pas d'identifiant de fichier Google valide.")
    return file_id


def read_google_drive_source(share_url: str) -> tuple[dict[str, pd.DataFrame], str]:
    file_id = extract_google_drive_file_id(share_url)
    parsed_share_url = urlsplit(share_url.strip())
    if parsed_share_url.hostname == "docs.google.com" and parsed_share_url.path.startswith(
        "/spreadsheets/"
    ):
        download_url = (
            f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=xlsx"
        )
    else:
        download_url = (
            f"https://drive.google.com/uc?{urlencode({'export': 'download', 'id': file_id})}"
        )
    try:
        response = _open_google_drive_url(download_url)
    except HTTPError as exc:
        if exc.code in {401, 403}:
            raise ValueError(
                "Accès refusé par Google Drive. Activez « Toute personne disposant du lien » "
                "et vérifiez que le lien pointe vers un fichier."
            ) from exc
        raise ValueError(f"Google Drive a refusé le téléchargement (HTTP {exc.code}).") from exc
    except URLError as exc:
        raise ValueError(f"Impossible de joindre Google Drive : {exc.reason}") from exc

    try:
        _validate_google_url(response.geturl(), allow_download_hosts=True)
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) > MAX_FILE_BYTES:
            raise ValueError("Le fichier dépasse la limite autorisée de 20 Mo.")
        content = response.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            raise ValueError("Le fichier dépasse la limite autorisée de 20 Mo.")

        content_type = response.headers.get_content_type()
        if content_type == "text/html" or content.lstrip().startswith(b"<!DOCTYPE html"):
            raise ValueError(
                "Google Drive a renvoyé une page web au lieu du fichier. "
                "Vérifiez le lien et son accès public."
            )
        filename = _download_filename(response.headers, content, content_type)
    finally:
        response.close()

    validate_source(filename, len(content))
    return read_source(_NamedBytesIO(content, filename))


def _validate_google_url(url: str, allow_download_hosts: bool = False) -> None:
    parsed = urlsplit(url)
    hostname = (parsed.hostname or "").lower()
    allowed_hosts = GOOGLE_DRIVE_HOSTS
    if allow_download_hosts:
        allowed_hosts = allowed_hosts | {"drive.usercontent.google.com"}
        allowed_suffixes = (".googleusercontent.com",)
    else:
        allowed_suffixes = ()
    is_allowed_host = hostname in allowed_hosts or any(
        hostname.endswith(suffix) and hostname != suffix[1:]
        for suffix in allowed_suffixes
    )
    if parsed.scheme != "https" or not is_allowed_host or parsed.username or parsed.password:
        raise ValueError("Le lien doit utiliser HTTPS et appartenir à Google Drive.")


def _open_google_drive_url(url: str):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    opener = build_opener(_GoogleRedirectHandler())
    return opener.open(request, timeout=30)


def _download_filename(headers, content: bytes, content_type: str) -> str:
    filename = headers.get_filename()
    if filename:
        filename = re.split(r"[/\\]", filename)[-1]
        if Path(filename).suffix.lower() in ALLOWED_SUFFIXES:
            return filename

    if content.startswith(b"PK\x03\x04"):
        return "google_drive.xlsx"
    if content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
        return "google_drive.xls"
    if content_type == "text/csv" or content_type.startswith("text/"):
        return "google_drive.csv"
    raise ValueError("Le fichier Drive doit être au format XLSX, XLS ou CSV.")


def read_source(upload) -> tuple[dict[str, pd.DataFrame], str]:
    validate_source(upload.name, upload.size)
    suffix = Path(upload.name).suffix.lower()
    if suffix == ".csv":
        sheets = {"Données": pd.read_csv(upload)}
    else:
        sheets = pd.read_excel(
            upload,
            sheet_name=None,
            engine="openpyxl" if suffix == ".xlsx" else None,
        )

    cleaned_sheets = {
        sheet_name: _clean_dataframe(df)
        for sheet_name, df in sheets.items()
    }
    if not cleaned_sheets:
        raise ValueError("Le fichier ne contient aucune feuille exploitable.")
    return cleaned_sheets, upload.name


def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.loc[:, ~df.columns.astype(str).str.match(r"^Unnamed")].copy()
    df.columns = [str(column).strip() or f"COLONNE_{index + 1}" for index, column in enumerate(df.columns)]
    df = df.dropna(how="all")
    return df


def get_data_for_template(
    sheets: dict[str, pd.DataFrame],
    template_name: str,
    fallback_df: pd.DataFrame | None = None,
) -> pd.DataFrame | None:
    if not sheets:
        return fallback_df
    if len(sheets) == 1:
        return next(iter(sheets.values()))

    matches = [
        df
        for sheet_name, df in sheets.items()
        if sheet_name.strip().casefold() == template_name.strip().casefold()
    ]
    if len(matches) > 1:
        raise ValueError(f"Plusieurs feuilles correspondent au modèle « {template_name} ».")
    return matches[0] if matches else None


def missing_summary(df: pd.DataFrame) -> pd.DataFrame:
    missing = df.isna().sum()
    return pd.DataFrame({
        "Colonne": missing.index,
        "Cellules vides": missing.values,
        "Taux": (missing.values / max(len(df), 1) * 100).round(1),
    }).sort_values("Cellules vides", ascending=False)


def find_duplicates(df: pd.DataFrame, column: str | None) -> int:
    if not column or column not in df.columns:
        return 0
    return int(df[column].duplicated(keep=False).sum())
