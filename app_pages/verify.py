import streamlit as st

from database.db import get_verification_record


token = st.query_params.get("token", "").strip()
if not token:
    st.info("Scannez le QR code d’une attestation pour vérifier son authenticité.")
    st.stop()

attestation = get_verification_record(token)
if attestation is None:
    st.error("Cette attestation n’a pas pu être vérifiée.")
    st.stop()

st.success("Cette attestation a été émise par la plateforme.", title="Attestation vérifiée")
st.write("**Numéro :**", attestation["serial_number"])
st.write("**Modèle :**", attestation["template_name"])
st.write("**Émise le :**", attestation["issued_at"])
st.caption("Aucune donnée personnelle du titulaire n’est affichée sur cette page.")
