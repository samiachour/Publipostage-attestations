import html

import pandas as pd
import streamlit as st

from database.db import get_template, get_template_settings
from services.data_service import get_data_for_template
from services.pdf_service import get_pdf_preview
from services.template_service import apply_conditions, render_template, resolve_row_values


template_id = st.session_state.get("selected_template_id")
if not template_id:
    st.warning("Sélectionnez d'abord un modèle.")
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

labels = [f"{index + 1} — " + " / ".join(str(v) for v in row.values[:3]) for index, row in df.iterrows()]
selected_label = st.selectbox("Personne à prévisualiser", labels)
selected_index = labels.index(selected_label)
row = df.iloc[selected_index]

values = resolve_row_values(row, mappings, fixed_values, missing_rule)
adaptive_template = apply_conditions(template["content"], row)
rendered = render_template(adaptive_template, values)
st.subheader("Rendu HTML")
st.html(rendered)

with st.expander("Prévisualisation PDF"):
    st.pdf(
        get_pdf_preview(rendered, title=template["name"], quality_code=quality_code),
        height=600,
    )

st.subheader("Données utilisées")
st.dataframe(
    pd.DataFrame({"Champ": list(values.keys()), "Valeur": list(values.values())}),
    hide_index=True,
    alt="Champs utilisés pour la personne sélectionnée",
)
