from datetime import date

import streamlit as st

from database.db import get_template, get_template_settings, list_templates, save_template
from services.data_service import get_data_for_template
from services.template_service import extract_variables, find_auto_mapping


templates = list_templates()
if not templates:
    st.warning("Créez d'abord un modèle.")
    st.stop()

template_names = {row["name"]: row["id"] for row in templates}
template_name = st.selectbox(
    "Modèle",
    list(template_names),
    index=0,
)
template_id = template_names[template_name]
st.session_state.selected_template_id = template_id
df = get_data_for_template(
    st.session_state.get("data_sheets", {}),
    template_name,
    st.session_state.get("data_df"),
)
if df is None:
    sheet_names = ", ".join(st.session_state.get("data_sheets", {}))
    st.error(
        f"Aucune feuille ne correspond au modèle « {template_name} ». "
        f"Feuilles disponibles : {sheet_names or 'aucune'}."
    )
    st.stop()
template = get_template(template_id)
variables = extract_variables(template["content"])

st.caption("Associez chaque variable à une colonne ou à une valeur fixe.")
columns = [] if df is None else list(df.columns)
mappings = {}
fixed_values = {}
template_settings = get_template_settings(template_id)
saved_mappings = template_settings.get("mappings", {})
saved_fixed_values = template_settings.get("fixed_values", {})
saved_missing_rule = template_settings.get("missing_rule", "Conserver vide")

for variable in variables:
    c1, c2 = st.columns([1, 2])
    c1.markdown(f"**{{{{{variable}}}}}**")
    options = ["Valeur fixe", "Non associé"] + columns
    previous_choice = "Valeur fixe" if variable in saved_fixed_values else (
        saved_mappings.get(variable) if saved_mappings.get(variable) in columns else find_auto_mapping(variable, columns)
    )
    if previous_choice not in options:
        previous_choice = "Non associé"
    choice = c2.selectbox(
        f"Source de {variable}",
        options,
        index=options.index(previous_choice),
        key=f"mapping_{variable}",
        label_visibility="collapsed",
    )
    if choice == "Valeur fixe":
        fixed_values[variable] = c2.text_input(
            f"Valeur fixe pour {variable}",
            value=saved_fixed_values.get(variable, ""),
            key=f"fixed_{variable}",
            label_visibility="collapsed",
        )
    elif choice != "Non associé":
        mappings[variable] = choice

st.subheader("Règles")
missing_rule = st.selectbox(
    "Valeur manquante",
    ["Conserver vide", "Afficher « Non renseigné »", "Afficher « — »"],
    index=["Conserver vide", "Afficher « Non renseigné »", "Afficher « — »"].index(saved_missing_rule),
)
date_generation = st.date_input("Date de génération", value=date.today())
lieu = st.text_input("Lieu", value="Sousse")

fixed_values.setdefault("DATE_GENERATION", date_generation.strftime("%d/%m/%Y"))
fixed_values.setdefault("LIEU", lieu)

if st.button("Sauvegarder la configuration", icon=":material/save:", type="primary"):
    settings = {
        "mappings": mappings,
        "fixed_values": fixed_values,
        "missing_rule": missing_rule,
        "quality_code": template_settings.get("quality_code", ""),
    }
    save_template(
        template["name"],
        template["kind"],
        template["content"],
        settings,
        template["source_path"],
        template_id,
    )
    st.success("Configuration adaptée aux données enregistrée.")

unmapped = [v for v in variables if v not in mappings and v not in fixed_values]
if unmapped:
    st.warning("Variables non associées : " + ", ".join(f"{{{{{v}}}}}" for v in unmapped))
else:
    st.success("Toutes les variables sont associées.")

st.session_state.field_mappings = mappings
st.session_state.fixed_values = fixed_values
st.session_state.missing_rule = missing_rule
