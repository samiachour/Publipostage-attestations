from pathlib import Path
import random

import pandas as pd

from database.db import init_db, list_templates, save_template


DEMO_DIR = Path("data")


def create_demo_excel() -> Path:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    path = DEMO_DIR / "demo_personnes.xlsx"
    rows = []
    prenoms = ["Ines", "Yassine", "Sara", "Mohamed", "Ameni", "Omar", "Nadia", "Khalil"]
    noms = ["Ben Salem", "Jouini", "Trabelsi", "Ayari", "Mansour", "Bouazizi", "Khelifi", "Dridi"]
    for index in range(1, 51):
        rows.append({
            "CIVILITE": "Monsieur" if index % 2 else "Madame",
            "NOM": noms[(index - 1) % len(noms)].upper(),
            "PRENOM": prenoms[(index - 1) % len(prenoms)],
            "CIN": f"{10000000 + index}",
            "NUM_INSCRIPTION": f"ISSA{2026}{index:04d}",
            "SPECIALITE": ["Informatique", "Énergies renouvelables", "Génie industriel"][index % 3],
            "CLASSE": f"L{(index % 3) + 1}",
            "ANNEE_UNIVERSITAIRE": "2025-2026",
            "DATE_NAISSANCE": f"{1988 + (index % 15):04d}-{(index % 12) + 1:02d}-{(index % 27) + 1:02d}",
            "FONCTION": "Étudiant" if index % 5 else "Enseignant",
        })
    pd.DataFrame(rows).to_excel(path, index=False)
    return path


def ensure_demo_templates() -> None:
    init_db()
    if list_templates():
        return
    templates = [
        (
            "Attestation de scolarité",
            """<h1 style="text-align:center">ATTESTATION DE SCOLARITE</h1>
<p>Nous attestons que <b>{{CIVILITE}} {{NOM}} {{PRENOM}}</b>, titulaire de la CIN <b>{{CIN}}</b>, est régulièrement inscrit(e) à l'Institut Supérieur des Sciences Appliquées et de Technologie de Sousse pour l'année universitaire <b>{{ANNEE_UNIVERSITAIRE}}</b>.</p>
<p>Cette attestation est délivrée sur demande de l'intéressé(e) pour servir et valoir ce que de droit.</p>
<p>{{DATE_GENERATION}} — {{LIEU}}</p>
<p style="text-align:right"><b>{{SIGNATAIRE}}</b></p>""",
        ),
        (
            "Attestation de réussite",
            """<h1 style="text-align:center">ATTESTATION DE REUSSITE</h1>
<p>L'établissement atteste que <b>{{CIVILITE}} {{NOM}} {{PRENOM}}</b>, matricule <b>{{NUM_INSCRIPTION}}</b>, a réussi avec succès son parcours en <b>{{SPECIALITE}}</b> pour l'année universitaire <b>{{ANNEE_UNIVERSITAIRE}}</b>.</p>
<p>Fait à {{LIEU}}, le {{DATE_GENERATION}}.</p>
<p style="text-align:right"><b>{{SIGNATAIRE}}</b></p>""",
        ),
        (
            "Attestation de fonction",
            """<h1 style="text-align:center">ATTESTATION DE FONCTION</h1>
{{IF:FONCTION=Enseignant}}<p>Nous attestons que <b>{{CIVILITE}} {{NOM}} {{PRENOM}}</b>, CIN <b>{{CIN}}</b>, exerce au sein de notre établissement en qualité d'enseignant(e).</p>{{ELSE}}<p>Nous attestons que <b>{{CIVILITE}} {{NOM}} {{PRENOM}}</b>, CIN <b>{{CIN}}</b>, est régulièrement inscrit(e) comme étudiant(e).</p>{{ENDIF}}
<p>Cette attestation est remise pour les besoins administratifs.</p>
<p>{{LIEU}}, le {{DATE_GENERATION}}</p>
<p style="text-align:right"><b>{{SIGNATAIRE}}</b></p>""",
        ),
    ]
    for name, content in templates:
        save_template(name, "html", content, {})
