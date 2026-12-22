"""L'interrupteur de la publication (règle P1) : « publication » pour l'état, « publication on » / « off »."""
import re

from . import Commande
from .. import publication


def lire(texte):
    """'on', 'off', ou None. Ouvrir demande les deux mots exacts ; couper ne chipote pas sur la ponctuation."""
    if texte.casefold().split() == ["publication", "on"]:
        return "on"
    mots = re.sub(r"[^\w\s]", " ", texte.casefold()).split()
    couper = {"publication off", "publication stop", "stop publication", "coupe publication", "coupe la publication"}
    court = len(mots) <= 5 and "publication" in mots and ("off" in mots or "stop" in mots)
    return "off" if (court or " ".join(mots) in couper) and "?" not in texte else None


class PublicationEtat(Commande):
    nom, aide, rang, priorite = "publication", "si la publication sur Vinted est ouverte ou coupée", 80, 10

    def texte(self, m):
        return publication.resume()


class PublicationInterrupteur(Commande):
    priorite = 23            # « publication off » coupe tout : AVANT une correction ✏️ en cours

    def reconnait(self, m):
        sens = lire(m.texte)
        return (sens,) if sens else None

    def texte(self, m, sens):
        """Règle P1 : seul Yacine ouvre ; tout le monde peut couper."""
        if sens == "off":
            publication.couper()
            return "🔴 Publication coupée. Rien ne part sur Vinted."
        if not m.admin:
            return "Ouvrir la publication est réservé à Yacine."
        try:
            publication.ouvrir()
        except publication.PasEncorePossible as e:
            return "🔴 Pas possible pour l'instant : %s, ce n'est pas encore construit. Rien n'est parti." % e
        return "🟢 Publication ouverte. « publication off » coupe tout."
