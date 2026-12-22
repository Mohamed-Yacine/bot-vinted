"""« ok » pendant une vérification Shein (règles V2 et V4) : seul Yacine débloque, et le bot RELIT la page avant."""
import re
import time
import unicodedata

from . import Commande
from .. import config, verifications

MOTS_OK = {"ok", "okay", "fait", "c est fait", "c est passe", "c est bon", "passe", "c bon"}


def est_ok(texte):
    """« ok », « fait », « c'est passé »… seul dans le message."""
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().casefold()
    t = re.sub(r"[^a-z ]", " ", t)
    return " ".join(t.split()) in MOTS_OK


def suivre(pilote, chat_id, depuis):
    """Attend que la recherche ait relu la page, puis répond à Yacine ce qu'elle a vu."""
    etat, fin = verifications.Etat(), time.time() + config.VERIF_REPONSE_ATTENTE
    reponse = etat.reponse(depuis)
    while reponse is None and time.time() < fin:
        time.sleep(0.5)
        reponse = etat.reponse(depuis)
    pilote.dire(chat_id, {
        "reprise": "👍 Merci ! C'est passé, je reprends la recherche Shein.",
        "toujours_la": "👀 Je la vois encore à l'écran. Repasse-la, puis réécris « ok ».",
    }.get(reponse, "⏳ Noté, je relis la page dans quelques secondes."))


class VerificationOk(Commande):
    priorite = 20
    admin = True
    refus = "Seul Yacine peut débloquer une vérification Shein."

    def reconnait(self, m):
        return () if est_ok(m.texte) and verifications.Etat().en_attente() else None

    def executer(self, m):
        depuis = time.time()
        if not verifications.Etat().demander_reprise(depuis):
            return m.dire("Il n'y a plus de vérification en attente.")
        m.pilote._lancer(m.chat_id, suivre, m.pilote, m.chat_id, depuis)
