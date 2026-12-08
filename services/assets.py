from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_SIDE = 2400
DATA_DIR = Path("data")
GLOBAL_LOGO_PATH = DATA_DIR / "global" / "logo.png"


def normalize_image(data: bytes) -> bytes:
    if not data:
        raise ValueError("Le fichier image est vide.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("L'image ne doit pas dépasser 5 Mo.")

    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in {"PNG", "JPEG"}:
                raise ValueError("Seuls les formats PNG et JPG sont acceptés.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Les dimensions de l'image sont trop grandes.")
            image.verify()

        with Image.open(BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            normalized = image.convert("RGBA")
            output = BytesIO()
            normalized.save(output, format="PNG")
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Le fichier ne contient pas une image PNG ou JPG valide.") from error


def template_asset_path(template_id: int, asset_name: str) -> Path:
    if asset_name not in {"signature", "stamp"}:
        raise ValueError(f"Type d'image de modèle invalide : {asset_name}")
    return DATA_DIR / "template_assets" / str(template_id) / f"{asset_name}.png"


def save_image(data: bytes, path: Path) -> Path:
    normalized = normalize_image(data)
    return save_normalized_image(normalized, path)


def save_normalized_image(data: bytes, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def resolve_asset_path(path_value: str | None) -> Path | None:
    if not path_value:
        return None
    data_root = DATA_DIR.resolve()
    path = Path(path_value).resolve()
    if path != data_root and data_root not in path.parents:
        raise ValueError("Le chemin de l'image est en dehors du dossier de données.")
    return path


def validate_asset_paths(**assets: Path | None) -> None:
    missing = [name for name, path in assets.items() if path is not None and not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "Images configurées introuvables : "
            + ", ".join(missing)
            + ". Réenregistrez-les dans les paramètres ou le modèle."
        )


def delete_template_assets(template_id: int) -> None:
    directory = DATA_DIR / "template_assets" / str(template_id)
    if not directory.exists():
        return
    for path in directory.iterdir():
        if path.is_file():
            path.unlink()
    directory.rmdir()
