import streamlit as st

from database.db import list_generations, list_templates


templates = list_templates()
generations = list_generations()
total_generated = sum(row["pdf_count"] for row in generations)
data_df = st.session_state.get("data_df")
data_sheets = st.session_state.get("data_sheets", {})
people_loaded = sum(len(df) for df in data_sheets.values()) if data_sheets else (
    len(data_df) if data_df is not None else 0
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Modèles", len(templates), border=True)
c2.metric("Générations", len(generations), border=True)
c3.metric("PDF générés", total_generated, border=True)
c4.metric("Personnes chargées", people_loaded, border=True)

st.subheader("Démarrage rapide")
left, right = st.columns(2)
with left:
    with st.container(border=True):
        st.markdown("**1. Importer les personnes**")
        st.caption("Chargez un fichier XLSX, XLS ou CSV.")
        if st.button("Importer un fichier", icon=":material/upload_file:", width="stretch"):
            st.switch_page("app_pages/import_data.py")
with right:
    with st.container(border=True):
        st.markdown("**2. Produire les attestations**")
        st.caption("Choisissez un modèle, associez les colonnes, puis prévisualisez et générez.")
        if st.button("Choisir un modèle", icon=":material/tune:", width="stretch"):
            st.switch_page("app_pages/templates.py")

if generations:
    st.subheader("Activité récente")
    st.dataframe(
        [
            {
                "Date": row["created_at"],
                "Modèle": row["template_name"],
                "Source": row["source_name"],
                "Personnes": row["people_count"],
                "PDF": row["pdf_count"],
            }
            for row in generations[:5]
        ],
        hide_index=True,
        alt="Activité récente des générations",
    )
