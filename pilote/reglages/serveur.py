"""Où sont les choses : dossiers, secrets, fuseau, écran du serveur."""
import os
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent.parent
DATA = Path(os.environ.get("PILOTE_DATA", DOSSIER / "data"))
SECRETS = Path(os.environ.get("PILOTE_SECRETS", Path.home() / ".config"))
JETON_TELEGRAM = SECRETS / "telegram-bot-token"
JETON_CLAUDE = SECRETS / "claude-oauth-token"
MOT_DE_PASSE_TABLEAU = SECRETS / "tableau-mot-de-passe"   # empreinte seulement
PORT_TABLEAU = 8090
FUSEAU = "Europe/Paris"
HEURE_RECAP = 21
MODELE_CLAUDE = "sonnet"
# Écran du serveur pour l'iPhone : le lien n'est donné dans les alertes QUE si l'écran est protégé par mot de passe.
# Mot de passe obligatoire (réglé par Claude Code le 21/12/2026), joignable seulement par Tailscale.
ECRAN_SERVEUR = {"lien": "http://100.113.36.93:6080/vnc.html", "protege": True}
