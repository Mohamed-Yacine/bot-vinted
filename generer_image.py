"""Génère une image en lançant une discussion Codex CLI (compte ChatGPT, sans API).

Modèle : gpt-6-luna, effort max.

Exemples :
  .venv/bin/python generer_image.py "un pull en laine beige posé sur un lit"
  .venv/bin/python generer_image.py "même vêtement, fond blanc studio" --photo photos/pull.jpg --nom pull_studio
"""
import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
SORTIE = DOSSIER / "images"
MODELE = "gpt-6-luna"
EFFORT = "max"


def main():
    p = argparse.ArgumentParser(description="Génère une image via Codex CLI.")
    p.add_argument("description", help="Ce que l'image doit montrer")
    p.add_argument("--photo", help="Photo de départ (optionnelle), pour partir d'un vrai vêtement")
    p.add_argument("--nom", help="Nom du fichier, sans extension (sinon date et heure)")
    args = p.parse_args()

    codex = shutil.which("codex")
    if not codex:
        sys.exit("Codex introuvable : vérifie que la commande `codex` marche dans le Terminal.")

    SORTIE.mkdir(exist_ok=True)
    nom = args.nom or datetime.now().strftime("image_%Y%m%d_%H%M%S")
    fichier = SORTIE / f"{nom}.png"
    if fichier.exists():
        sys.exit(f"{fichier.name} existe déjà : choisis un autre --nom.")

    consigne = (
        f"Génère une image : {args.description}\n"
        f"Enregistre-la en PNG exactement ici : {fichier.relative_to(DOSSIER)}\n"
        "Ne modifie aucun autre fichier. Réponds seulement OK quand c'est fait."
    )

    commande = [
        codex, "exec",
        "-m", MODELE,
        "-c", f'model_reasoning_effort="{EFFORT}"',
        "-C", str(DOSSIER),
        "-s", "workspace-write",   # Codex peut écrire seulement dans ce dossier
        "--skip-git-repo-check",
        "--color", "never",
    ]
    if args.photo:
        photo = Path(args.photo).expanduser().resolve()
        if not photo.is_file():
            sys.exit(f"Photo introuvable : {photo}")
        commande += ["-i", str(photo)]
    # La consigne passe par l'entrée standard : avec -i, Codex la prendrait sinon pour une image.
    print(f"Codex ({MODELE}, effort {EFFORT}) travaille… ça peut prendre une minute.")
    resultat = subprocess.run(commande, cwd=DOSSIER, input=consigne, text=True)

    if fichier.is_file():
        print(f"Image enregistrée : {fichier}")
    else:
        sys.exit(f"Pas d'image créée (code Codex {resultat.returncode}). Regarde le message ci-dessus.")


if __name__ == "__main__":
    main()
