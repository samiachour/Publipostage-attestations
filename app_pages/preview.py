import html

import pandas as pd
import streamlit as st

from database.db import get_app_setting, get_template, get_template_settings
from services.assets import resolve_asset_path, validate_asset_paths
from services.data_service import get_data_for_template
from services.pdf_service import get_pdf_preview
from services.template_service import (
    HIDE_MISSING_PARAGRAPHS_RULE,
    apply_conditions,
    render_template,
    resolve_row_values,
)


template_id = st.session_state.get("selected_template_id")
if not template_id:
    st.warning("Sélectionnez d'abord un modèle.")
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

labels = [f"{index + 1} — " + " / ".join(str(v) for v in row.values[:3]) for index, row in df.iterrows()]
selected_label = st.selectbox("Personne à prévisualiser", labels)
selected_index = labels.index(selected_label)
row = df.iloc[selected_index]

values = resolve_row_values(row, mappings, fixed_values, missing_rule)
values["NUMERO_ATTESTATION"] = "APERÇU"
adaptive_template = apply_conditions(template["content"], row)
rendered = render_template(
    adaptive_template,
    values,
    hide_missing_paragraphs=missing_rule == HIDE_MISSING_PARAGRAPHS_RULE,
)
st.subheader("Rendu HTML")
st.html(rendered)

with st.expander("Prévisualisation PDF"):
    st.pdf(
        get_pdf_preview(
            rendered,
            title=template["name"],
            quality_code=quality_code,
            serial_number="APERÇU",
            logo_path=logo_path,
            signature_path=signature_path,
            stamp_path=stamp_path,
        ),
        height=600,
        alt="Aperçu PDF de l'attestation",
    )
    st.caption("Le QR de vérification est ajouté uniquement aux attestations émises.")

st.subheader("Données utilisées")
st.dataframe(
    pd.DataFrame({"Champ": list(values.keys()), "Valeur": list(values.values())}),
    hide_index=True,
    alt="Champs utilisés pour la personne sélectionnée",
)
