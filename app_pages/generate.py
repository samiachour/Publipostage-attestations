import re
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from database.db import (
    get_app_setting,
    get_template,
    get_template_settings,
    issue_attestation,
    mark_attestation_issued,
    record_generation,
)
from services.assets import resolve_asset_path, validate_asset_paths
from services.data_service import get_data_for_template
from services.pdf_service import combine_pdf_files, generate_pdf
from services.template_service import (
    HIDE_MISSING_PARAGRAPHS_RULE,
    apply_conditions,
    render_template,
    resolve_row_values,
)
from services.verification_service import build_verification_url


template_id = st.session_state.get("selected_template_id")
if not template_id:
    st.warning("Sélectionnez un modèle.")
    st.stop()

template = get_template(template_id)
if template is None:
    st.warning("Le modèle sélectionné n'existe plus.")
    st.stop()
template_settings = get_template_settings(template_id)
quality_code = template_settings.get("quality_code", "")
missing_rule = template_settings.get("missing_rule", HIDE_MISSING_PARAGRAPHS_RULE)
logo_path = resolve_asset_path(get_app_setting("global_logo_path"))
authorized_assets = bool(template_settings.get("authorized_assets"))
signature_path = resolve_asset_path(
    template_settings.get("signature_path") if authorized_assets else None
)
stamp_path = resolve_asset_path(
    template_settings.get("stamp_path") if authorized_assets else None
)
try:
    validate_asset_paths(
        logo=logo_path,
        signature=signature_path,
        stamp=stamp_path,
    )
except FileNotFoundError as error:
    st.error(str(error))
    st.stop()
verification_base_url = get_app_setting("verification_base_url")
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

indices = st.multiselect(
    "Personnes sélectionnées",
    options=list(range(len(df))),
    format_func=lambda i: " / ".join(str(v) for v in df.iloc[i].values[:3]),
    default=list(range(min(len(df), 100))),
)
filename_pattern = st.text_input("Convention de nommage", value="Attestation_{{NOM}}_{{PRENOM}}")
combined = st.toggle("Créer aussi un PDF unique")
if not verification_base_url:
    st.info("Les QR codes sont désactivés. Configurez l’URL publique dans **Paramètres** après le déploiement.")


def values_for_row(row):
    return resolve_row_values(row, mappings, fixed_values, missing_rule)


if st.button("Générer les attestations", icon=":material/play_arrow:", type="primary", disabled=not indices):
    generated_dir = Path("generated") / f"generation_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}"
    generated_dir.mkdir(parents=True, exist_ok=True)
    pdf_paths = []

    progress = st.progress(0)
    for progress_index, index in enumerate(indices):
        row = df.iloc[index]
        values = values_for_row(row)
        attestation = issue_attestation(template_id, template["name"])
        values["NUMERO_ATTESTATION"] = attestation["serial_number"]
        adaptive_template = apply_conditions(template["content"], row)
        rendered = render_template(
            adaptive_template,
            values,
            hide_missing_paragraphs=missing_rule == HIDE_MISSING_PARAGRAPHS_RULE,
        )
        name_values = values.copy()
        filename = render_template(filename_pattern, name_values, escape_values=False)
        import re
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", filename).strip(" .") or f"Attestation_{progress_index + 1}"
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", filename).strip(" .")
        filename = filename or f"Attestation_{progress_index + 1}"
        filename = f"{filename}_{attestation['serial_number']}"
        pdf_path = generated_dir / f"{filename}.pdf"
        generate_pdf(
            rendered,
            pdf_path,
            filename,
            quality_code=quality_code,
            serial_number=attestation["serial_number"],
            logo_path=logo_path,
            signature_path=signature_path,
            stamp_path=stamp_path,
            qr_url=build_verification_url(
                verification_base_url,
                attestation["verification_token"],
            ),
        )
        mark_attestation_issued(attestation["id"])
        pdf_paths.append(pdf_path)
        progress.progress((progress_index + 1) / len(indices))

    zip_path = generated_dir / "attestations.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for pdf_path in pdf_paths:
            archive.write(pdf_path, arcname=pdf_path.name)

    combined_path = None
    if combined:
        combined_path = generated_dir / "attestations_regroupees.pdf"
        combine_pdf_files(pdf_paths, combined_path)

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
