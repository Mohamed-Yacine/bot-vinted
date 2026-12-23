"""Les règles de prix, et rien d'autre : grille, plancher, relevé, baisses, offres, bilan. Montants en centimes.

Aucune base, aucune heure, aucun hasard ici (règle DEV2) : tout est donné en paramètre. Pour lire ou enregistrer un prix,
voir depot_prix.py. Règles (réglages dans config.py, détail dans CLAUDE.md) :
- Prix affiché = achat × multiplicateur de la grille (au prorata entre deux points), arrondi au ,90 du dessus.
- Plancher = le plus haut de (achat + 10 €) et (achat × 1,4). Jamais rien sous le plancher (règles PL1 à PL5).
- Le prix du marché Vinted est une INFORMATION, jamais une cible.
- Un prix fixé à la main n'est jamais recalculé par la grille ; il remonte seulement s'il passe sous le plancher.
"""
import math
import re
import statistics
from collections import namedtuple

from . import config

TAILLES_VENDUES = ("S", "M")
JOUR = 24 * 3600


class PrixInterdit(Exception):
    pass


# --- l'argent ---------------------------------------------------------------
def euros(c):
    return "?" if c is None else ("%s%d,%02d €" % ("-" if c < 0 else "", abs(c) // 100, abs(c) % 100))


def net(v):
    return v["prix"] - v["frais"]


def marge(v):
    return None if v["cout"] is None else net(v) - v["cout"]


def centimes(texte):
    """« 58,90 € », « 58.9 » → 5890. None si ce n'est pas un prix."""
    m = re.fullmatch(r"(\d+)(?:[.,](\d{1,2}))?", re.sub(r"[\s€]", "", texte or ""))
    return int(m.group(1)) * 100 + int((m.group(2) or "0").ljust(2, "0")) if m else None


def lire_montant(texte):
    """« 29,90 », « 29.9 », « 29 € » → centimes."""
    t = texte.replace("€", "").replace(" ", "").replace(",", ".")
    try:
        return int(round(float(t) * 100))
    except ValueError:
        return None


# --- grille et plancher ---------------------------------------------------
def multiplicateur(achat, grille):
    g = sorted(grille)
    if achat <= g[0][0]:
        return g[0][1]
    if achat >= g[-1][0]:
        return g[-1][1]
    for (a1, m1), (a2, m2) in zip(g, g[1:]):
        if a1 <= achat <= a2:
            return m1 + (m2 - m1) * (achat - a1) / (a2 - a1)


def au_90_dessus(c):
    p = (c // 100) * 100 + 90
    return p if p >= c else p + 100


def au_90_dessous(c):
    p = (c // 100) * 100 + 90
    return p if p <= c else p - 100


def prix_affiche(achat, grille):
    """Le prix de la grille, remonté au plancher s'il passe dessous (règle PL1)."""
    return au_90_dessus(au_dessus_du_plancher(int(round(achat * multiplicateur(achat, grille))), plancher(achat)))


def plancher(achat):
    p = config.PLANCHER
    return max(achat + p["marge_min"], int(math.ceil(achat * p["coef_min"])))


def au_dessus_du_plancher(prix, plancher_):
    """Règle PL1 (21/12/2026) : AUCUN prix écrit ne passe sous le plancher.

    Tout prix écrit passe par ici : prix_affiche, et ArticlePrix (relevé, prix à la main, achat réel, baisse)."""
    if prix is None:
        return None
    return max(int(prix), int(plancher_ or 0))


# --- un article -------------------------------------------------------------
Changement = namedtuple("Changement", "valeurs note", defaults=(None,))      # note : (genre, texte) pour le récap du soir


class ArticlePrix:
    """Ce qui a le droit d'arriver au prix d'UN article. Reçoit sa ligne, renvoie les valeurs à enregistrer ; n'enregistre rien."""

    def __init__(self, ligne):
        self.ligne = ligne
        self.nom = ligne["titre"][:40]

    def releve(self, achat, taille, grille):
        """Prix relu chez le fournisseur : la grille, sauf prix fixé à la main ou annonce en ligne encore au-dessus du plancher."""
        if taille not in TAILLES_VENDUES:
            raise PrixInterdit("taille %s : la boutique ne vend que S et M" % taille)
        ancien, bas, note = self.ligne["prix"], plancher(achat), None
        nouveau = ancien
        if ancien is None or (not self.ligne["manuel"] and self.ligne["publie_le"] is None):
            nouveau = prix_affiche(achat, grille)
        elif not self.ligne["manuel"] and ancien < bas:
            nouveau = prix_affiche(achat, grille)
            note = ("remontee", "%s : %s → %s (Shein a monté à %s)" % (self.nom, euros(ancien), euros(nouveau), euros(achat)))
        nouveau = au_dessus_du_plancher(nouveau, bas)
        premier = self.ligne["premier_prix"]
        return Changement({"achat": achat, "taille": taille, "prix": nouveau, "plancher": bas,
                           "premier_prix": nouveau if premier is None else premier}, note)

    def fixe_a_la_main(self, montant):
        if not self.ligne["plancher"]:                        # règle PL2
            raise PrixInterdit("je ne connais pas encore le prix d'achat de cet article : "
                               "relève-le d'abord sur Shein, sinon je ne sais pas où est le plancher")
        if montant < self.ligne["plancher"]:
            raise PrixInterdit("%s est sous le plancher (%s)" % (euros(montant), euros(self.ligne["plancher"])))
        return Changement({"prix": montant, "manuel": 1})

    def paye(self, montant):
        """Le vrai prix payé change le plancher ; le prix affiché suit s'il passe dessous, même fixé à la main (règle PL3)."""
        ancien, bas, note = self.ligne["prix"], plancher(montant), None
        nouveau = ancien
        if ancien is not None and ancien < bas:
            nouveau = au_90_dessus(au_dessus_du_plancher(ancien, bas))
            note = ("remontee", "%s : %s → %s (payé %s en vrai)" % (self.nom, euros(ancien), euros(nouveau), euros(montant)))
        return Changement({"achat": montant, "plancher": bas, "prix": nouveau}, note)

    def baisse_due(self, maintenant):
        """Le nouveau prix si une baisse est due à cette heure, sinon None. Un prix fixé à la main ne baisse pas."""
        a, jours = self.ligne, config.BAISSES["jours"]
        if a["publie_le"] is None or a["vendu_le"] is not None or a["masque"] or a["manuel"] or a["baisses"] >= len(jours):
            return None
        if a["prix"] is None or not a["plancher"]:            # sans prix ou sans plancher connus : aucune baisse
            return None
        if (maintenant - a["publie_le"]) / JOUR < jours[a["baisses"]]:
            return None
        return prochaine_baisse(a["prix"], a["plancher"], a["baisses"])

    def baisse(self, montant):
        """Enregistrer une baisse relue sur Vinted. Changement sans valeurs = refusée (règle PL5)."""
        bas = self.ligne["plancher"]
        if not bas:                                           # plancher inconnu : aucune baisse
            return Changement({})
        if montant < bas:
            return Changement({}, ("refus", "%s : baisse à %s refusée, sous le plancher (%s)" % (self.nom, euros(montant), euros(bas))))
        return Changement({"prix": montant, "baisses": self.ligne["baisses"] + 1},
                          ("baisse", "%s : %s → %s" % (self.nom, euros(self.ligne["prix"]), euros(montant))))

    def resume(self, maintenant):
        """La ligne prix de la carte fiche. Lève PrixInterdit sans relevé de moins de 24 h."""
        a = self.ligne
        if a["achat"] is None or not a["releve_le"]:
            raise PrixInterdit("pas de relevé du prix fournisseur : pas de carte")
        if maintenant - a["releve_le"] > config.RELEVE_MAX:
            raise PrixInterdit("relevé du prix fournisseur trop vieux (plus de 24 h) : pas de carte")
        coupon = " (coupon %s)" % euros(a["coupon"]) if a["coupon"] else ""
        marche = "%s (%d annonces neuves, info seulement)" % (euros(a["marche"]), a["marche_n"]) if a["marche"] else "—"
        return "💶 Achat %s en %s%s · Prix affiché %s%s · Plancher %s · Marché %s" % (
            euros(a["achat"]), a["taille"], coupon, euros(a["prix"]), " (fixé à la main)" if a["manuel"] else "",
            euros(a["plancher"]), marche)


def mediane(prix_vinted):
    """Médiane d'annonces NEUVES comparables, et leur nombre. Information seulement."""
    connus = [int(p) for p in prix_vinted if p]
    return (int(statistics.median(connus)) if connus else None), len(connus)


# --- baisses ---------------------------------------------------------------
def prochaine_baisse(prix, plancher_, deja):
    """Prix après la baisse suivante, ou None s'il n'y a pas de baisse à faire."""
    b = config.BAISSES
    if deja >= b["max"] or prix <= plancher_:
        return None
    nouveau = max(au_90_dessous(int(prix * (100 - b["pourcent"]) / 100)), plancher_)
    return nouveau if nouveau < prix else None


# --- offres ----------------------------------------------------------------
def repondre_offre(offre, prix, plancher_, favoris=0, contre_offres_deja=0):
    """Renvoie ('accepter', montant) | ('contre', montant) | ('refuser', None). Jamais sous le plancher."""
    o = config.OFFRES
    seuil = o["accepte_favoris"] if favoris >= o["favoris"] else o["accepte"]
    if offre >= prix * seuil and offre >= plancher_:
        return ("accepter", offre)
    if contre_offres_deja == 0:
        contre = max(min(int(round(prix * o["contre"] / 100.0)) * 100, prix), plancher_)   # règle PL5
        if contre <= offre:
            return ("accepter", offre)     # elle propose déjà autant que notre contre-offre
        return ("contre", contre)
    if contre_offres_deja == 1:
        if offre >= plancher_:
            return ("accepter", offre)     # 2e tour : au-dessus du plancher, on ne contre pas plus bas qu'elle
        return ("contre", plancher_)       # 2e et dernière contre-offre : le plancher
    return ("refuser", None)


def offre_favoris(prix, plancher_):
    """Offre envoyée une fois aux personnes qui ont l'article en favori (articles à 40 favoris et plus)."""
    return max(au_90_dessous(int(prix * (1 - config.OFFRES["remise_favoris"]))), plancher_)


# --- la grille à lire, et le bilan ---------------------------------------------
def texte_grille(grille):
    return "📐 Grille des prix\n" + "\n".join(
        "• %s → ×%s" % (euros(a), ("%.2f" % m).rstrip("0").rstrip(".").replace(".", ","))
        for a, m in sorted(grille)) + "\nPlancher : achat + %s ou achat × %s (le plus haut)." % (
        euros(config.PLANCHER["marge_min"]), str(config.PLANCHER["coef_min"]).replace(".", ","))


def bilan(ventes, articles, grille):
    """Le bilan des dernières ventes, et une proposition de grille. `articles` : les lignes de prix connues."""
    infos = {(r["compte"], r["id"]): r for r in articles}
    marges, delais, tranches, cout_baisses = [], [], {"<25 €": 0, "25-40 €": 0, ">40 €": 0}, 0
    for v in ventes:
        a = infos.get((v["compte"] if "compte" in v.keys() else "", v["annonce"])) or infos.get(("", v["annonce"]))
        if v["cout"] is not None:
            marges.append(marge(v))
        if a and a["publie_le"]:
            delais.append((v["vendu_le"] - a["publie_le"]) / 86400)
        premier = a["premier_prix"] if a and a["premier_prix"] else v["prix"]
        tranches["<25 €" if premier < 2500 else "25-40 €" if premier <= 4000 else ">40 €"] += 1
        cout_baisses += max(0, premier - v["prix"])
    delai = statistics.median(delais) if delais else None
    facteur = 1.0
    if delai is not None and delai < 3:
        facteur = 1.05        # ça part vite : on peut monter un peu
    elif delai is not None and delai > 6:
        facteur = 0.95        # ça traîne : on descend un peu
    # Règle PL4 : jamais sous le coefficient du plancher, sinon la grille fabriquerait des prix interdits.
    proposition = [(a, round(max(config.PLANCHER["coef_min"], m * facteur), 2)) for a, m in grille]
    texte = ("📊 Bilan des %d dernières ventes\n" % len(ventes)
             + "Marge moyenne : %s\n" % (euros(int(statistics.mean(marges))) if marges else "?")
             + "Délai médian avant vente : %s\n" % ("%.1f jours" % delai if delai is not None else "?")
             + "Ventes selon le premier prix : " + ", ".join("%s %d" % x for x in tranches.items()) + "\n"
             + "Coût des offres et baisses : %s\n\n" % euros(cout_baisses)
             + "Ma proposition (%s) :\n" % ("garder la grille" if facteur == 1 else
                                            "+5 %" if facteur > 1 else "-5 %")
             + texte_grille(proposition).split("\n", 1)[1]
             + "\n\n✅ = j'applique cette grille · ✏️ = tu la modifies · ❌ = on garde l'actuelle")
    return texte, proposition
