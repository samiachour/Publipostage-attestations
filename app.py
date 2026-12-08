from pathlib import Path

import streamlit as st

from database.db import init_db


st.set_page_config(
    page_title="Attestations universitaires",
    page_icon=":material/description:",
    layout="wide",
)

init_db()
st.session_state.setdefault("data_df", None)
st.session_state.setdefault("data_sheets", {})
st.session_state.setdefault("data_source_name", "")
st.session_state.setdefault("selected_template_id", None)
st.session_state.setdefault("field_mappings", {})
st.session_state.setdefault("fixed_values", {})
st.session_state.setdefault("missing_rule", "Conserver vide")

pages = {
    "": [
        st.Page("app_pages/dashboard.py", title="Tableau de bord", icon=":material/dashboard:", url_path="dashboard"),
        st.Page("app_pages/import_data.py", title="Importation Excel", icon=":material/upload_file:", url_path="import"),
    ],
    "Publipostage": [
        st.Page("app_pages/templates.py", title="Gestion des modèles", icon=":material/library_books:", url_path="templates"),
        st.Page("app_pages/preview.py", title="Prévisualisation", icon=":material/preview:", url_path="preview"),
        st.Page("app_pages/generate.py", title="Génération PDF", icon=":material/picture_as_pdf:", url_path="generate"),
        st.Page("app_pages/settings.py", title="Paramètres", icon=":material/settings:", url_path="settings"),
    ],
    "Vérification": [
        st.Page("app_pages/verify.py", title="Vérifier une attestation", icon=":material/verified:", url_path="verify"),
    ],
    "Suivi": [
        st.Page("app_pages/history.py", title="Historique", icon=":material/history:", url_path="history"),
    ],
}

page = st.navigation(pages, position="sidebar")
st.title(page.title, icon=page.icon)
page.run()
