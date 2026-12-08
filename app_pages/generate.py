import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from database.db import get_template, get_template_settings, record_generation
from services.data_service import get_data_for_template
from services.pdf_service import generate_combined_pdf, generate_pdf
from services.template_service import apply_conditions, render_template, resolve_row_values


template_id = st.session_state.get("selected_template_id")
if not template_id:
    st.warning("Sélectionnez un modèle.")
    st.stop()

template = get_template(template_id)
if template is None:
    st.warning("Le modèle sélectionné n'existe plus.")
    st.stop()
quality_code = get_template_settings(template_id).get("quality_code", "")
df = get_data_for_template(
    st.session_state.get("data_sheets", {}),
    template["name"],
    st.session_state.get("data_df"),
)
if df is None:
    st.error(f"Aucune feuille Excel ne correspond au modèle « {template['name']} ».")
    st.stop()
mappings = st.session_state.get("field_mappings", {})
fixed_values = st.session_state.get("fixed_values", {})
missing_rule = st.session_state.get("missing_rule", "Conserver vide")

indices = st.multiselect(
    "Personnes sélectionnées",
    options=list(range(len(df))),
    format_func=lambda i: " / ".join(str(v) for v in df.iloc[i].values[:3]),
    default=list(range(min(len(df), 100))),
)
filename_pattern = st.text_input("Convention de nommage", value="Attestation_{{NOM}}_{{PRENOM}}")
combined = st.toggle("Créer aussi un PDF unique")


def values_for_row(row):
    return resolve_row_values(row, mappings, fixed_values, missing_rule)


if st.button("Générer les attestations", icon=":material/play_arrow:", type="primary", disabled=not indices):
    generated_dir = Path("generated") / f"generation_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}"
    generated_dir.mkdir(parents=True, exist_ok=True)
    pdf_paths = []
    rendered_contents = []

    progress = st.progress(0)
    for progress_index, index in enumerate(indices):
        row = df.iloc[index]
        values = values_for_row(row)
        adaptive_template = apply_conditions(template["content"], row)
        rendered = render_template(adaptive_template, values)
        rendered_contents.append(rendered)
        name_values = values.copy()
        filename = render_template(filename_pattern, name_values)
        import re
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", filename).strip(" .") or f"Attestation_{progress_index + 1}"
        pdf_path = generated_dir / f"{filename}.pdf"
        generate_pdf(rendered, pdf_path, filename, quality_code=quality_code)
        pdf_paths.append(pdf_path)
        progress.progress((progress_index + 1) / len(indices))

    zip_path = generated_dir / "attestations.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for pdf_path in pdf_paths:
            archive.write(pdf_path, arcname=pdf_path.name)

    combined_path = None
    if combined:
        combined_path = generated_dir / "attestations_regroupees.pdf"
        generate_combined_pdf(rendered_contents, combined_path, quality_code=quality_code)

    with st.expander("Télécharger les attestations individuelles"):
        for pdf_path in pdf_paths:
            st.download_button(
                pdf_path.name,
                data=pdf_path.read_bytes(),
                file_name=pdf_path.name,
                mime="application/pdf",
                key=f"pdf_{pdf_path.name}_{generated_dir.name}",
            )

    record_generation(
        template["name"],
        st.session_state.get("data_source_name", "Inconnu"),
        len(indices),
        len(pdf_paths),
        str(zip_path),
        str(combined_path) if combined_path else None,
    )
    st.success(f"{len(pdf_paths)} attestations générées.")
    st.download_button(
        "Télécharger toutes les attestations (ZIP)",
        data=zip_path.read_bytes(),
        file_name="attestations.zip",
        mime="application/zip",
        width="stretch",
    )
    if combined_path:
        st.download_button(
            "Télécharger le PDF regroupé",
            data=combined_path.read_bytes(),
            file_name="attestations_regroupees.pdf",
            mime="application/pdf",
            width="stretch",
        )
