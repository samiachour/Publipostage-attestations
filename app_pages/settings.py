import streamlit as st

from database.db import get_app_setting, set_app_setting
from services.assets import GLOBAL_LOGO_PATH, resolve_asset_path, save_image
from services.verification_service import normalize_verification_base_url


st.subheader("Logo global")
logo_path = resolve_asset_path(get_app_setting("global_logo_path"))
if logo_path and logo_path.is_file():
    st.image(str(logo_path), width=220, alt="Logo global des attestations")
    st.download_button(
        "Télécharger le logo actuel",
        data=logo_path.read_bytes(),
        file_name="logo.png",
        mime="image/png",
    )
elif logo_path:
    st.warning("Le logo enregistré est introuvable. Téléversez-en un nouveau ou effacez son chemin.")
    if st.button("Effacer le chemin du logo"):
        set_app_setting("global_logo_path", "")
        st.rerun()

logo_upload = st.file_uploader(
    "Téléverser un logo (PNG ou JPG, 5 Mo maximum)",
    type=["png", "jpg", "jpeg"],
    key="global_logo_upload",
)
if st.button("Enregistrer le logo", icon=":material/upload:", disabled=logo_upload is None):
    try:
        save_image(logo_upload.getvalue(), GLOBAL_LOGO_PATH)
    except (OSError, ValueError) as error:
        st.error(f"Impossible d'enregistrer le logo : {error}")
    else:
        set_app_setting("global_logo_path", str(GLOBAL_LOGO_PATH))
        st.success("Logo global enregistré.")
        st.rerun()

if logo_path and logo_path.is_file() and st.button("Supprimer le logo", type="secondary"):
    logo_path.unlink()
    set_app_setting("global_logo_path", "")
    st.success("Logo supprimé.")
    st.rerun()

st.divider()
st.subheader("Vérification des attestations")
st.caption(
    "Laissez l’URL vide tant que l’application n’est pas publiée. "
    "Les QR codes ne seront alors pas ajoutés aux nouveaux PDF."
)
verification_base_url = st.text_input(
    "URL publique de l’application",
    value=get_app_setting("verification_base_url"),
    placeholder="https://attestations.example.org",
    key="verification_base_url",
)
if st.button("Enregistrer l’URL de vérification", icon=":material/link:"):
    try:
        normalized_url = normalize_verification_base_url(verification_base_url)
    except ValueError as error:
        st.error(str(error))
    else:
        set_app_setting("verification_base_url", normalized_url)
        if normalized_url:
            st.success("URL enregistrée. Les prochains PDF incluront un QR code de vérification.")
        else:
            st.info("URL vide : les QR codes de vérification restent désactivés.")
