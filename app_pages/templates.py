import streamlit as st

from database.db import (
    delete_template,
    get_template_settings,
    list_templates,
    save_template,
)
from scripts.create_demo_assets import ensure_demo_templates
from services.template_service import extract_variables


ensure_demo_templates()
save_notice = st.session_state.pop("template_save_notice", None)
if save_notice:
    st.success(save_notice)

templates = list_templates()
templates_by_id = {int(row["id"]): row for row in templates}

left, right = st.columns([1, 2])
with left:
    st.subheader("Modèles")
    selected_template_id = st.selectbox(
        "Choisir un modèle à modifier",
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
    if selected and st.button("Supprimer", icon=":material/delete:", type="tertiary"):
        delete_template(selected_template_id)
        st.session_state.selected_template_id = None
        st.rerun()

with right:
    st.subheader("Modifier le modèle" if selected else "Créer un modèle")
    editor_key = str(selected_template_id) if selected else "new"
    selected_settings = get_template_settings(selected_template_id) if selected else {}
    mode = st.radio(
        "Source",
        ["Éditeur HTML", "Importer HTML", "Importer DOCX"],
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

    if mode == "Éditeur HTML":
        content = st.text_area(
            "Contenu HTML",
            height=260,
            value=selected["content"] if selected else """<h1 style="text-align:center">ATTESTATION DE SCOLARITE</h1>
<p>Nous attestons que <b>{{CIVILITE}} {{NOM}} {{PRENOM}}</b>, titulaire de la CIN <b>{{CIN}}</b>, est régulièrement inscrit(e) pour l'année universitaire <b>{{ANNEE_UNIVERSITAIRE}}</b>.</p>
<p>La présente attestation est délivrée à la demande de l'intéressé(e).</p>
<p>{{DATE_GENERATION}} — {{LIEU}}</p>
<p style="text-align:right"><b>{{SIGNATAIRE}}</b></p>""",
            key=f"template_content_{editor_key}",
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
            settings = selected_settings
            settings["quality_code"] = quality_code.strip()
            source_path = selected["source_path"] if selected else None
            template_id = save_template(
                name.strip(),
                "html",
                content,
                settings,
                source_path,
                selected_template_id,
            )
            st.session_state.selected_template_id = template_id
            st.session_state.template_save_notice = (
                "Modèle mis à jour."
                if selected
                else "Modèle créé."
            )
            st.rerun()
