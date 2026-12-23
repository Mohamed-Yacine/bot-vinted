"""Les messages que le bot envoie de lui-même : les alertes retenues par alertes.py et le bilan du soir."""
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from . import alertes, base, boutique, config
from .envoi import definitif, envoyer
from .telegram import ErreurTelegram

journal = logging.getLogger("pilote")


def bouton_corriger(numero):
    return {"inline_keyboard": [[{"text": "🔧 Corriger", "callback_data": "c:%d" % numero}]]}


def envoyer_alertes(tg):
    """Envoie ce que les règles ont retenu. Une pause retient les cartes, jamais les alertes."""
    with base.connexion() as c:
        attente = c.execute("SELECT * FROM alertes WHERE statut='a_envoyer' ORDER BY id").fetchall()
    for a in attente:
        p = alertes.probleme(a["probleme"]) if a["probleme"] else None
        regle = config.ALERTES[p["type"] if p else a["type"]]
        presents = [m for m in (base.membre(n) for n in regle["pour"]) if m] or [m for m in [base.membre(config.ADMIN)] if m]
        if not presents:
            return
        texte = a["texte"] if a["type"] == "regle" else regle["titre"] + "\n" + a["texte"]
        for m in presents:
            with base.connexion() as c:
                if c.execute("SELECT 1 FROM alertes_envois WHERE alerte=? AND nom=?", (a["id"], m["nom"])).fetchone():
                    continue
            plus = {}
            if p and a["type"] != "regle" and m["nom"] == config.ADMIN and regle.get("corriger", True):
                plus["reply_markup"] = bouton_corriger(p["id"])
            try:
                numero = envoyer(tg, m["chat_id"], texte, "alerte", photo=a["photo"], **plus)["message_id"]
            except ErreurTelegram as e:
                journal.error("alerte %d non envoyée à %s : %s", a["id"], m["nom"], e)
                if not definitif(e):
                    return
                numero = None
            with base.connexion() as c:
                c.execute("INSERT OR REPLACE INTO alertes_envois VALUES(?,?,?,?)", (a["id"], m["nom"], m["chat_id"], numero))
        with base.connexion() as c:
            c.execute("UPDATE alertes SET statut='envoyee' WHERE id=? AND statut='a_envoyer'", (a["id"],))


def envoyer_recap(tg, maintenant=None):
    """Une seule fois par soir, à partir de 21 h, heure de Paris."""
    maintenant = maintenant or datetime.now(ZoneInfo(config.FUSEAU))
    jour = maintenant.strftime("%Y-%m-%d")
    if maintenant.hour < config.HEURE_RECAP:
        return
    for nom in config.MEMBRES:
        m = base.membre(nom)
        if m and base.lire("recap_" + nom) != jour:
            envoyer(tg, m["chat_id"], boutique.recap(), "recap")
            base.ecrire("recap_" + nom, jour)
