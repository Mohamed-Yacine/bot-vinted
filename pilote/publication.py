"""L'interrupteur de la publication (règle P1, 22/12/2026) et la liste de ce qui a le droit de partir.

RIEN n'est publié ici. Coupée par défaut ; seul « on » en toutes lettres ouvre, et seulement si le bot sait publier.
"""
import time
from collections import namedtuple

from . import alertes, base, boutique, carte_envoi, chaine, comptes, config, rythme, stock, vraies_photos

CLE = "publication"


class PasEncorePossible(Exception):
    pass


def ouverte():
    return config.VINTED_RELIE and base.lire(CLE) == "on"


def ouvrir():
    """Refusé tant que la publication n'existe pas : un « on » gardé en mémoire ferait tout partir le jour venu."""
    if not config.VINTED_RELIE:
        raise PasEncorePossible("le bot ne sait pas encore publier sur Vinted")
    base.ecrire(CLE, "on")


def couper():
    base.ecrire(CLE, "off")


def publiables(compte):
    """Les fiches prêtes ET en stock, si la publication est ouverte. Sinon rien. Il leur manque encore TON accord."""
    if not ouverte():
        return []
    chaine.suivre_cartes(compte)
    return [f for f in chaine.fiches(compte, "prete") if stock.combien(compte, f["id"]) > 0]


def a_envoyer(compte):
    """Règle P8 : [(fiche, annonce)] avec un ✅ sur LEUR carte. Le seul endroit d'où une annonce peut partir."""
    prets = [(f, carte_envoi.validee(compte, f["id"])) for f in publiables(compte)
             if not de_cote(compte, f["id"]) and not carte_envoi.deja_partie(compte, f["id"])]
    return [(f, a) for f, a in prets if a]


MISE_DE_COTE = "publication_de_cote_%s_%s"


def mettre_de_cote(compte, article, duree=24 * 3600):
    """Après un échec : cet article laisse passer les autres, et n'est pas réessayé en boucle."""
    base.ecrire(MISE_DE_COTE % (compte, article), str(time.time() + duree))


def de_cote(compte, article):
    return float(base.lire(MISE_DE_COTE % (compte, article)) or 0) > time.time()


def a_trancher(compte):
    """Les fiches dont on ne sait pas si elles sont en ligne : rien d'autre ne part tant que Yacine n'a pas répondu."""
    return chaine.fiches(compte, "a_verifier")


def plus_bon(compte, fiche, annonce):
    """La dernière question, juste avant le clic : '' si tout est ENCORE vrai, sinon ce qui a changé."""
    if not ouverte() or base.en_pause():
        return "la publication vient d'être coupée"
    if not boutique.compte_autorise(compte):
        return "le compte vient d'être arrêté"
    ok, _, raison = rythme.Rythme(compte).permis(time.time())
    if not ok:
        return raison
    if not any(f["id"] == fiche["id"] and a == annonce for f, a in a_envoyer(compte)):
        return "l'annonce, son stock ou ses photos ont changé"
    return ""


Depart = namedtuple("Depart", "fiche annonce quand raison")      # fiche = None : rien ne part, et pourquoi


def depart(compte, maintenant=None):
    """LA seule porte de sortie : la prochaine annonce à publier maintenant, ou la raison pour laquelle rien ne part.
    Ouverte (P1), en stock (P2), au bon rythme (P4), compte pas arrêté (P6), validée par Yacine (P8)."""
    maintenant = maintenant or time.time()
    if not ouverte():
        return Depart(None, None, None, "la publication est coupée")
    if base.en_pause():
        return Depart(None, None, None, "le bot est en pause (« reprends » pour relancer)")
    if comptes.de(compte).manque:
        return Depart(None, None, None, "pas encore prêt, il manque : " + comptes.de(compte).manque)
    if a_trancher(compte):
        return Depart(None, None, None, "une annonce est à vérifier : réponds « en ligne %s » ou « pas en ligne %s »"
                      % ((stock.reference(a_trancher(compte)[0]),) * 2))
    if not boutique.compte_autorise(compte):
        return Depart(None, None, None, "le compte est arrêté, écris « compte ok » quand tu l'as débloqué")
    ok, quand, raison = rythme.Rythme(compte).permis(maintenant)
    if not ok:
        return Depart(None, None, quand, raison)
    prets = a_envoyer(compte)
    if not prets:
        return Depart(None, None, None, "aucune annonce validée et en stock")
    return Depart(prets[0][0], prets[0][1], None, "")


def resume(maintenant=None):
    """La réponse à « publication »."""
    if not ouverte():
        lignes = ["🔴 La publication sur Vinted est coupée : rien ne part."]
    else:
        lignes = ["🟢 La publication sur Vinted est ouverte."]
        for compte in config.TAILLE_COMPTE:
            d = depart(compte, maintenant)
            lignes.append("• %s : %s%s" % (compte, "« %s » est la prochaine" % d.annonce.titre if d.fiche else d.raison,
                                           " (à partir du %s)" % boutique.jour(d.quand) if d.quand else ""))
            lignes += ["  📸 %s : %s" % (f["titre"], vraies_photos.manque(f)) for f in publiables(compte)
                       if not vraies_photos.de(compte, f["id"])]
            lignes += ["  ⏸️ mise de côté 24 h : %s" % f["titre"] for f in publiables(compte) if de_cote(compte, f["id"])]
    return "\n".join(lignes + ["🔑 Compte arrêté : %s (%s)" % (c["nom"], c["arrete"]) for c in boutique.comptes() if c["arrete"]])


def _attend_une_carte(f):
    """Vrai si aucune carte n'attend et que Yacine n'a pas déjà dit non."""
    carte = carte_envoi.actuelle(f["compte"], f["id"])
    return not carte or (carte["statut"] == "valide" and not carte_envoi.validee(f["compte"], f["id"]))


def proposer_cartes():
    """Envoie les cartes des prochaines annonces, sans dépasser ce que la rampe permet de publier aujourd'hui."""
    for compte in config.TAILLE_COMPTE:
        if comptes.de(compte).manque:
            continue
        liste = [f for f in publiables(compte) if not de_cote(compte, f["id"]) and not carte_envoi.deja_partie(compte, f["id"])
                 and vraies_photos.de(compte, f["id"]) and not vraies_photos.arrivent_encore(compte, f["id"])]
        if not liste:
            continue
        libres = [f for f in liste if _attend_une_carte(f)]
        deja = len([f for f in liste if f not in libres
                    and carte_envoi.actuelle(compte, f["id"])["statut"] in carte_envoi.EN_COURS + ("valide",)])
        publiees = len([a for a in boutique.annonces(boutique.minuit()) if a["compte"] == compte])
        for f in libres[:max(0, chaine.permises(compte) - publiees - deja)]:
            try:
                carte_envoi.proposer(compte, f["id"])
            except ValueError as e:                        # PasPrete compris ; « annonce <article> » dit pourquoi
                alertes.noter("Pas de carte pour « %s » : %s" % (f["titre"], e), "publication")
                mettre_de_cote(compte, f["id"])
