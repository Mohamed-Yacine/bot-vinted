"""« cherche [mots ou lien] [compte] » : une recherche Shein et la chaîne des fiches. Rien n'est publié sur Vinted."""
import re
import unicodedata

from . import Commande
from .. import chaine, comptes, config

LIEN_SHEIN = re.compile(r"^https?://\S*shein\.com/\S*-p-\d+\.html\S*$", re.I)


def lire(texte, liste_comptes):
    """(mots, compte), ou None. Sans nom de compte : le premier. « Eden » et « eden », c'est pareil (règle ED4)."""
    t = unicodedata.normalize("NFC", texte).strip()
    defaut = next(iter(liste_comptes), None)
    mots = t.split()
    demande = bool(mots) and mots[0].casefold() == "cherche"
    if demande:
        mots = mots[1:]
    compte = defaut
    if mots and mots[-1].casefold() in liste_comptes:
        compte = mots.pop().casefold()
    if demande or (len(mots) == 1 and LIEN_SHEIN.match(mots[0])):
        return " ".join(mots), compte          # rien = les mots du compte, choisis au moment de chercher (S3)
    return None


def lancer(pilote, chat_id, mots, compte):
    """En tâche de fond : la recherche Shein, puis les fiches."""
    from ..__main__ import envoyer, journal          # la porte d'envoi reste celle du pilote

    def repondre(texte, photo=None):
        envoyer(pilote.tg, chat_id, texte, "reponse", photo=photo)
    reglages = comptes.de(compte)
    if reglages.manque and not reglages.recherche_ouverte:    # règle ED6
        return repondre("⏳ Le compte %s n'est pas encore prêt, je ne cherche rien. Il manque : %s."
                        % (compte, reglages.manque))
    if not mots:
        mots = reglages.mots_suivants()
        repondre("🔎 Je cherche « %s »." % mots)
    try:
        chaine.chercher(mots, compte, repondre)
    except Exception as e:
        journal.exception("recherche Shein")
        repondre("❌ La recherche s'est arrêtée : %s" % type(e).__name__)


class Cherche(Commande):
    priorite = 43

    def reconnait(self, m):
        return lire(m.texte, config.TAILLE_COMPTE)

    def executer(self, m, mots, compte):
        return m.pilote._en_parallele(lancer, m.pilote, m.chat_id, mots, compte)
