from io import BytesIO
from urllib.parse import quote, urlsplit, urlunsplit

import qrcode


def normalize_verification_base_url(value: str) -> str:
    value = value.strip().rstrip("/")
    if not value:
        return ""
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Saisissez une URL de base HTTP(S), sans identifiants ni paramètres.")
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("Une URL publique doit utiliser HTTPS.")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))


def build_verification_url(base_url: str, verification_token: str) -> str | None:
    base_url = normalize_verification_base_url(base_url)
    if not base_url:
        return None
    return f"{base_url}/verify?token={quote(verification_token, safe='')}"


def create_qr_png(url: str) -> bytes:
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
