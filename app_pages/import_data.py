import streamlit as st

from services.data_service import (
    find_duplicates,
    missing_summary,
    read_google_drive_source,
    read_source,
)


st.caption("Importez les personnes depuis un tableur. Le fichier source n'est pas modifié.")

upload = st.file_uploader(
    "Fichier Excel ou CSV",
    type=["xlsx", "xls", "csv"],
)

with st.expander("Importer depuis Google Drive"):
    st.caption(
        "Le fichier doit être partagé avec l’option « Toute personne disposant du lien ». "
        "Formats acceptés : XLSX, XLS et CSV (20 Mo maximum)."
    )
    drive_url = st.text_input(
        "Lien de partage Google Drive",
        key="google_drive_url",
        placeholder="https://drive.google.com/file/d/…/view",
    )
    load_from_drive = st.button(
        "Charger depuis Google Drive",
        icon=":material/cloud_download:",
        disabled=not drive_url.strip(),
    )

if load_from_drive:
    try:
        sheets, source_name = read_google_drive_source(drive_url)
        st.session_state.data_sheets = sheets
        st.session_state.data_df = next(iter(sheets.values()))
        st.session_state.data_source_name = source_name
        people_count = sum(len(df) for df in sheets.values())
        st.success(
            f"{people_count} personnes chargées depuis Google Drive "
            f"({len(sheets)} feuille(s))."
        )
    except Exception as exc:
        st.error(str(exc))
        st.stop()
elif upload:
    try:
        sheets, source_name = read_source(upload)
        st.session_state.data_sheets = sheets
        st.session_state.data_df = next(iter(sheets.values()))
        st.session_state.data_source_name = source_name
        people_count = sum(len(df) for df in sheets.values())
        st.success(
            f"{people_count} personnes chargées depuis {source_name} "
            f"({len(sheets)} feuille(s))."
        )
    except Exception as exc:
        st.error(str(exc))
        st.stop()

sheets = st.session_state.get("data_sheets", {})
if not sheets and st.session_state.get("data_df") is None:
    st.info("Aucune donnée importée. Vous pouvez utiliser les données de démonstration incluses.")
    if st.button("Créer les données de démonstration", icon=":material/table_view:"):
        from scripts.create_demo_assets import create_demo_excel

        path = create_demo_excel()
        st.success(f"Fichier créé : {path}")
        st.code(str(path))
    st.stop()

if sheets:
    if len(sheets) > 1:
        st.caption("Pour les fichiers à plusieurs feuilles, le nom de chaque feuille doit correspondre au nom d’un modèle.")
    selected_sheet = st.selectbox("Feuille à afficher", list(sheets), key="import_sheet_preview")
    df = sheets[selected_sheet]
else:
    df = st.session_state.data_df

search = st.text_input("Rechercher", icon=":material/search:", key="import_search")
filtered = df
if search:
    mask = df.astype(str).apply(lambda column: column.str.contains(search, case=False, na=False)).any(axis=1)
    filtered = df[mask]

c1, c2, c3 = st.columns(3)
c1.metric("Personnes", len(df), border=True)
c2.metric("Colonnes", len(df.columns), border=True)
c3.metric("Résultats filtrés", len(filtered), border=True)

duplicate_column = st.selectbox(
    "Détecter les doublons selon",
    options=[""] + list(df.columns),
)
if duplicate_column:
    duplicate_count = find_duplicates(df, duplicate_column)
    if duplicate_count:
        st.warning(f"{duplicate_count} lignes sont associées à des valeurs dupliquées dans « {duplicate_column} ».")
    else:
        st.success("Aucun doublon détecté.")

st.subheader("Aperçu")
st.dataframe(filtered, hide_index=True, alt="Aperçu des personnes importées")

st.subheader("Valeurs manquantes")
missing = missing_summary(df)
st.dataframe(missing, hide_index=True, alt="Résumé des cellules vides")
