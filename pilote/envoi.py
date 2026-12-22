"""LA fonction d'envoi. Tout message du bot passe par `envoyer`, nulle part ailleurs.

Natures qui passent toujours : "reponse" (tu as écrit ou cliqué) et "carte" (ton accord est demandé).
"alerte" n'est acceptée que si les règles de pilote/alertes.py l'ont retenue ; "recap" une fois par soir.
Toute autre nature va au journal (commande « tus »).
"""
import os

from . import alertes
from .telegram import ErreurTelegram

LEGENDE_MAX = 900


def envoyer(tg, chat_id, texte, nature, photo=None, **plus):
    """Renvoie le message Telegram (avec 'legende': True si le texte est la légende de la photo), ou None si tu."""
    if nature not in ("reponse", "carte", "alerte", "recap"):
        alertes.noter(texte, "nature non essentielle : %s" % nature)
        return None
    if photo and os.path.isfile(photo):
        if len(texte) <= LEGENDE_MAX:
            return dict(tg.appel("sendPhoto", photo=photo, delai=90, chat_id=chat_id, caption=texte, **plus), legende=True)
        titre = next((l for l in texte.split("\n") if l.startswith("🔖")), "")      # la photo dit de quelle fiche elle parle
        tg.appel("sendPhoto", photo=photo, delai=90, chat_id=chat_id, **({"caption": titre} if titre else {}))
    elif photo:
        texte += "\n\n⚠️ Photo introuvable."
    return dict(tg.appel("sendMessage", chat_id=chat_id, text=texte[:4000],
                         link_preview_options={"is_disabled": True}, **plus), legende=False)


def definitif(erreur):
    """Vrai si réessayer ne servirait à rien."""
    return isinstance(erreur, ErreurTelegram) and erreur.code in (400, 403, 413)
