from datetime import date

import streamlit as st

from database.db import (
    delete_template,
    get_template,
    get_template_settings,
    list_templates,
    save_template,
)
from services.assets import (
    delete_template_assets,
    normalize_image,
    resolve_asset_path,
    save_normalized_image,
    template_asset_path,
)
from services.data_service import get_data_for_template
from scripts.create_demo_assets import ensure_demo_templates
from services.rich_text_editor import rich_text_editor
from services.template_service import (
    HIDE_MISSING_PARAGRAPHS_RULE,
    extract_variables,
    find_auto_mapping,
    sanitize_template_html,
)


ensure_demo_templates()
save_notice = st.session_state.pop("template_save_notice", None)
if save_notice:
    st.success(save_notice)

templates = list_templates()
templates_by_id = {int(row["id"]): row for row in templates}

if "template_picker_pending" in st.session_state:
    st.session_state["template_picker"] = st.session_state.pop("template_picker_pending")

st.subheader("Choix du modèle")
selected_template_id = st.selectbox(
    "Modèle à gérer et configurer",
    options=[None, *templates_by_id],
    format_func=lambda template_id: (
        "Créer un nouveau modèle"
        if template_id is None
        else f"{templates_by_id[template_id]['name']} (ID {template_id})"
    ),
    key="template_picker",
)
selected = templates_by_id.get(selected_template_id)
st.session_state.selected_template_id = selected_template_id
template_tab, configuration_tab = st.tabs(["Modèle", "Configuration"])

with template_tab:
    if selected and st.button("Supprimer", icon=":material/delete:", type="tertiary"):
        delete_template(selected_template_id)
        delete_template_assets(selected_template_id)
        st.session_state.selected_template_id = None
        st.session_state["template_picker_pending"] = None
        st.rerun()
    st.subheader("Modifier le modèle" if selected else "Créer un modèle")
    editor_key = str(selected_template_id) if selected else "new"
    selected_settings = get_template_settings(selected_template_id) if selected else {}
    mode = st.radio(
        "Éditeur et source",
        ["Éditeur visuel", "Importer HTML", "Importer DOCX"],
        horizontal=True,
        key=f"template_source_{editor_key}",
    )
    name = st.text_input(
        "Nom du modèle",
        value=selected["name"] if selected else "Attestation personnalisée",
        key=f"template_name_{editor_key}",
    )
    quality_code = st.text_input(
        "Code qualité (affiché verticalement en bas à droite du PDF)",
        value=selected_settings.get("quality_code", ""),
        key=f"template_quality_code_{editor_key}",
    )
    content = ""

    if mode == "Éditeur visuel":
        initial_content = selected["content"] if selected else """<h1 style="text-align:center">ATTESTATION DE SCOLARITE</h1>
<p>Nous attestons que <b>{{CIVILITE}} {{NOM}} {{PRENOM}}</b>, titulaire de la CIN <b>{{CIN}}</b>, est régulièrement inscrit(e) pour l'année universitaire <b>{{ANNEE_UNIVERSITAIRE}}</b>.</p>
<p>La présente attestation est délivrée à la demande de l'intéressé(e).</p>
<p>{{DATE_GENERATION}} — {{LIEU}}</p>
<p style="text-align:right"><b>{{SIGNATAIRE}}</b></p>"""
        content = rich_text_editor(
            sanitize_template_html(initial_content),
            key=f"template_rich_content_{editor_key}",
        )
    elif mode == "Importer HTML":
        html_file = st.file_uploader(
            "Modèle HTML",
            type=["html", "htm"],
            key=f"template_html_upload_{editor_key}",
        )
        if html_file:
            content = html_file.getvalue().decode("utf-8", errors="replace")
            st.text_area("Contenu importé", content, height=220, disabled=True)
    else:
        docx_file = st.file_uploader(
            "Modèle DOCX",
            type=["docx"],
            key=f"template_docx_upload_{editor_key}",
        )
        if docx_file:
            from docx import Document
            from io import BytesIO

            document = Document(BytesIO(docx_file.getvalue()))
            paragraphs = [p.text for p in document.paragraphs]
            content = "\n".join(f"<p>{p}</p>" for p in paragraphs)
            st.caption("Une extraction simplifiée du texte DOCX est utilisée dans le MVP.")
            st.text_area("Texte extrait", content, height=220)

    authorized_assets = st.checkbox(
        "Je confirme être autorisé à utiliser la signature et le cachet officiels de ce modèle.",
        value=bool(selected_settings.get("authorized_assets", False)),
        key=f"authorized_assets_{editor_key}",
    )
    signature_upload = None
    stamp_upload = None
    if authorized_assets:
        asset_columns = st.columns(2)
        signature_path = resolve_asset_path(selected_settings.get("signature_path"))
        stamp_path = resolve_asset_path(selected_settings.get("stamp_path"))
        if signature_path:
            if signature_path.is_file():
                asset_columns[0].image(
                    str(signature_path),
                    width=180,
                    alt="Signature autorisée associée au modèle",
                )
            else:
                asset_columns[0].warning("Signature introuvable. Téléversez-la de nouveau.")
        if stamp_path:
            if stamp_path.is_file():
                asset_columns[1].image(
                    str(stamp_path),
                    width=180,
                    alt="Cachet autorisé associé au modèle",
                )
            else:
                asset_columns[1].warning("Cachet introuvable. Téléversez-le de nouveau.")
        signature_upload = asset_columns[0].file_uploader(
            "Signature scannée (PNG ou JPG, 5 Mo maximum)",
            type=["png", "jpg", "jpeg"],
            key=f"signature_upload_{editor_key}",
        )
        stamp_upload = asset_columns[1].file_uploader(
            "Cachet officiel (PNG ou JPG, 5 Mo maximum)",
            type=["png", "jpg", "jpeg"],
            key=f"stamp_upload_{editor_key}",
        )

    if content:
        variables = extract_variables(content)
        st.caption("Variables détectées : " + (", ".join(f"{{{{{v}}}}}" for v in variables) if variables else "aucune"))
        st.caption("Condition possible : `{{IF:FONCTION=Enseignant}}Texte enseignant{{ELSE}}Texte étudiant{{ENDIF}}`")

    if st.button(
        "Enregistrer les modifications" if selected else "Enregistrer le modèle",
        icon=":material/save:",
        type="primary",
        key=f"save_template_{editor_key}",
    ):
        if not name.strip() or not content.strip():
            st.error("Le nom et le contenu sont requis.")
        else:
            uploaded_assets = {
                asset_name: uploaded_file.getvalue()
                for asset_name, uploaded_file in (
                    ("signature", signature_upload),
                    ("stamp", stamp_upload),
                )
                if uploaded_file is not None
            }
            try:
                normalized_assets = {
                    asset_name: normalize_image(image_data)
                    for asset_name, image_data in uploaded_assets.items()
                }
            except ValueError as error:
                st.error(str(error))
            else:
                settings = selected_settings.copy()
                settings["authorized_assets"] = authorized_assets
                settings["quality_code"] = quality_code.strip()
                if not authorized_assets:
                    settings.pop("signature_path", None)
                    settings.pop("stamp_path", None)
                sanitized_content = sanitize_template_html(content)
                if not sanitized_content:
                    st.error("Le contenu ne contient aucun texte utilisable.")
                    st.stop()
                source_path = selected["source_path"] if selected else None
                template_id = save_template(
                    name.strip(),
                    "html",
                    sanitized_content,
                    settings,
                    source_path,
                    selected_template_id,
                )
                try:
                    for asset_name, image_data in normalized_assets.items():
                        asset_path = template_asset_path(template_id, asset_name)
                        save_normalized_image(image_data, asset_path)
                        settings[f"{asset_name}_path"] = str(asset_path)
                    if not authorized_assets:
                        delete_template_assets(template_id)
                except OSError as error:
                    st.error(f"Le modèle est enregistré, mais une image n'a pas pu être sauvegardée : {error}")
                    st.stop()
                template_id = save_template(
                    name.strip(),
                    "html",
                    sanitized_content,
                    settings,
                    source_path,
                    template_id,
                )
                st.session_state.selected_template_id = template_id
                st.session_state["template_picker_pending"] = template_id
                st.session_state.template_save_notice = (
                    "Modèle mis à jour."
                    if selected
                    else "Modèle créé."
                )
                st.rerun()

with configuration_tab:
    if selected is None:
        st.info("Sélectionnez un modèle pour configurer ses variables.")
    else:
        template = get_template(selected_template_id)
        if template is None:
            st.error("Le modèle sélectionné n'existe plus.")
        else:
            st.subheader(f"Configuration de « {template['name']} »")
            df = get_data_for_template(
                st.session_state.get("data_sheets", {}),
                template["name"],
                st.session_state.get("data_df"),
            )
            if df is None:
                sheet_names = ", ".join(st.session_state.get("data_sheets", {}))
                st.warning(
                    f"Importez les données avant de configurer les variables. "
                    f"Feuilles disponibles : {sheet_names or 'aucune'}."
                )
            else:
                variables = extract_variables(template["content"])
                st.caption("Associez chaque variable à une colonne ou à une valeur fixe.")
                columns = list(df.columns)
                template_settings = get_template_settings(selected_template_id)
                saved_mappings = template_settings.get("mappings", {})
                saved_fixed_values = template_settings.get("fixed_values", {})
                mappings = {}
                fixed_values = {}
                saved_missing_rule = template_settings.get(
                    "missing_rule",
                    HIDE_MISSING_PARAGRAPHS_RULE,
                )

                for variable in variables:
                    mapping_column, input_column = st.columns([1, 2])
                    mapping_column.markdown(f"**{{{{{variable}}}}}**")
                    options = ["Valeur fixe", "Non associé", *columns]
                    previous_choice = (
                        "Valeur fixe"
                        if variable in saved_fixed_values
                        else saved_mappings.get(variable)
                        if saved_mappings.get(variable) in columns
                        else find_auto_mapping(variable, columns)
                    )
                    if previous_choice not in options:
                        previous_choice = "Non associé"
                    choice = input_column.selectbox(
                        f"Source de {variable}",
                        options,
                        index=options.index(previous_choice),
                        key=f"mapping_{selected_template_id}_{variable}",
                        label_visibility="collapsed",
                    )
                    if choice == "Valeur fixe":
                        fixed_values[variable] = input_column.text_input(
                            f"Valeur fixe pour {variable}",
                            value=saved_fixed_values.get(variable, ""),
                            key=f"fixed_{selected_template_id}_{variable}",
                            label_visibility="collapsed",
                        )
                    elif choice != "Non associé":
                        mappings[variable] = choice

                st.subheader("Règles")
                missing_rule_options = [
                    HIDE_MISSING_PARAGRAPHS_RULE,
                    "Conserver vide",
                    "Afficher « Non renseigné »",
                    "Afficher « — »",
                ]
                if saved_missing_rule not in missing_rule_options:
                    saved_missing_rule = HIDE_MISSING_PARAGRAPHS_RULE
                missing_rule = st.selectbox(
                    "Valeur manquante",
                    missing_rule_options,
                    index=missing_rule_options.index(saved_missing_rule),
                    key=f"mapping_missing_rule_{selected_template_id}",
                )
                date_generation = st.date_input(
                    "Date de génération",
                    value=date.today(),
                    key=f"mapping_generation_date_{selected_template_id}",
                )
                lieu = st.text_input(
                    "Lieu",
                    value=saved_fixed_values.get("LIEU", "Sousse"),
                    key=f"mapping_generation_place_{selected_template_id}",
                )
                fixed_values.setdefault(
                    "DATE_GENERATION",
                    date_generation.strftime("%d/%m/%Y"),
                )
                fixed_values.setdefault("LIEU", lieu)

                if st.button(
                    "Sauvegarder la configuration",
                    icon=":material/save:",
                    type="primary",
                    key=f"save_configuration_{selected_template_id}",
                ):
                    settings = template_settings.copy()
                    settings.update(
                        {
                            "mappings": mappings,
                            "fixed_values": fixed_values,
                            "missing_rule": missing_rule,
                        }
                    )
                    save_template(
                        template["name"],
                        template["kind"],
                        template["content"],
                        settings,
                        template["source_path"],
                        selected_template_id,
                    )
                    st.success("Configuration adaptée aux données enregistrée.")

                unmapped = [
                    variable
                    for variable in variables
                    if variable not in mappings and variable not in fixed_values
                ]
                if unmapped:
                    st.warning(
                        "Variables non associées : "
                        + ", ".join(f"{{{{{variable}}}}}" for variable in unmapped)
                    )
                else:
                    st.success("Toutes les variables sont associées.")

                st.session_state.field_mappings = mappings
                st.session_state.fixed_values = fixed_values
                st.session_state.missing_rule = missing_rule
