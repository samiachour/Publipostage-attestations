from pathlib import Path

import streamlit as st

from database.db import list_generations


generations = list_generations()
if not generations:
    st.info("Aucune génération enregistrée.")
    st.stop()

for row in generations:
    with st.container(border=True):
        c1, c2, c3 = st.columns([3, 2, 2])
        c1.markdown(f"**{row['template_name']}**")
        c1.caption(f"{row['created_at']} — {row['source_name']}")
        c2.metric("Personnes", row["people_count"])
        c3.metric("PDF", row["pdf_count"])

        if row["zip_path"] and Path(row["zip_path"]).exists():
            st.download_button(
                "Télécharger le ZIP",
                data=Path(row["zip_path"]).read_bytes(),
                file_name="attestations.zip",
                mime="application/zip",
                key=f"zip_{row['id']}",
            )
        if row["combined_pdf_path"] and Path(row["combined_pdf_path"]).exists():
            st.download_button(
                "Télécharger le PDF regroupé",
                data=Path(row["combined_pdf_path"]).read_bytes(),
                file_name="attestations_regroupees.pdf",
                mime="application/pdf",
                key=f"combined_{row['id']}",
            )
