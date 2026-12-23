"""Retrouver une fiche par son numéro (« 1475 »), et le stock (règle P2, en sommeil : config.STOCK_EXIGE) : le nombre de pièces que Yacine a VRAIMENT en main, article par article.

Zéro par défaut : un article qu'on n'a pas n'est jamais publiable.
"""
from . import base, carte_fiche, comptes, config, depot_fiches

STOCK_MAX = 99      # au-delà, c'est sûrement une faute de frappe
SUIVIES = ("prete", "doute", "en_ligne", "a_verifier")
ETATS = {"en_ligne": " (en ligne)", "a_verifier": " (à vérifier sur Vinted)"}


class ArticleIntrouvable(ValueError):
    pass


def combien(compte, article):
    with base.connexion() as c:
        r = c.execute("SELECT pieces FROM stock WHERE compte=? AND article=?", (compte, article)).fetchone()
    return r["pieces"] if r else 0


def fixer(compte, article, pieces):
    if not 0 <= pieces <= STOCK_MAX:
        raise ValueError("le stock doit être entre 0 et %d" % STOCK_MAX)
    with base.connexion() as c:
        c.execute("INSERT INTO stock(compte,article,pieces) VALUES(?,?,?) "
                  "ON CONFLICT(compte,article) DO UPDATE SET pieces=excluded.pieces", (compte, article, pieces))


def suivies():
    """Les fiches dont on peut donner le stock, tous comptes confondus."""
    toutes = []
    for compte in config.TAILLE_COMPTE:
        carte_fiche.suivre_cartes(compte)
        toutes += depot_fiches.fiches(compte, *SUIVIES)
    return toutes


def _correspond(f, ref):
    if ref.isdigit():
        # Un numéro court est une carte ; à partir de 4 chiffres, c'est la fin de la référence Shein.
        return f["id"].endswith(ref) if len(ref) >= 4 else f["carte"] == int(ref)
    return all(mot in (f["titre"] or "").casefold() for mot in ref.casefold().split())


def trouver(ref):
    """LA fiche désignée ; aucune ou plusieurs = erreur, on ne devine jamais."""
    article, compte = comptes.separer(ref)
    trouvees = [f for f in suivies() if article and compte in (None, f["compte"]) and _correspond(f, article)]
    if len(trouvees) != 1:
        raise ArticleIntrouvable("%s « %s »%s" % (
            "plusieurs articles pour" if trouvees else "je ne trouve pas", ref,
            ", précise lequel : " + " ou ".join("« %s »" % reference(f) for f in trouvees[:4]) if trouvees else ""))
    return trouvees[0]


def reference(f):
    """Les derniers chiffres (4 au moins) qui désignent CETTE fiche et aucune autre ; le nom du compte en plus si le
    même article est aussi sur un autre compte (règle MC1)."""
    toutes = suivies()
    autres = [g["id"] for g in toutes if g["id"] != f["id"]]
    chiffres = next((f["id"][-n:] for n in range(4, len(f["id"])) if not any(a.endswith(f["id"][-n:]) for a in autres)), f["id"])
    ailleurs = any(g["id"] == f["id"] and g["compte"] != f["compte"] for g in toutes)
    return "%s %s" % (chiffres, f["compte"]) if ailleurs else chiffres


def ligne(f):
    return "%s · %s : %d%s" % (reference(f), f["titre"] or "?", combien(f["compte"], f["id"]), ETATS.get(f["statut"], ""))


def liste():
    lignes = [ligne(f) for f in suivies()]
    return "📦 Stock\n" + ("\n".join("• " + l for l in lignes) or "Aucune fiche pour l'instant.") \
        + "\n\nPour changer : « stock 1234 3 » (les 4 chiffres du début de ligne, puis le nombre de pièces que tu as)."
