"""Les prix enregistrés : le SEUL fichier qui lit et écrit la table prix_articles et la grille en vigueur.

Il ne décide d'aucun prix : il lit la ligne, demande à prix.ArticlePrix ce qui a le droit de changer, et l'enregistre.
"""
import json
import random
import time

from . import base, boutique, config, prix


# --- la grille en vigueur ---------------------------------------------------
def grille():
    """Celle validée par Yacine (recalage), sinon celle de config.py."""
    g = base.lire("grille")
    return [tuple(p) for p in json.loads(g)] if g else list(config.GRILLE)


def prix_affiche(achat):
    return prix.prix_affiche(achat, grille())


# --- lire et écrire -----------------------------------------------------------
def tous():
    with base.connexion() as c:
        return c.execute("SELECT * FROM prix_articles").fetchall()


def article(ref, compte=None):
    """Retrouve un article par son identifiant exact, ou par un morceau UNIQUE de son titre.

    Règle MC1 : un article peut être sur deux comptes, avec un prix chacun. Sans `compte`, s'il y en a deux : None,
    on ne devine jamais."""
    if not ref.strip():
        return None
    possibles = [r for r in tous() if compte is None or r["compte"] == compte]
    trouves = [r for r in possibles if r["id"] == ref] \
        or [r for r in possibles if all(m in r["titre"].casefold() for m in ref.casefold().split())]
    return trouves[0] if len(trouves) == 1 else None


def plancher_de(ident, compte):
    a = article(ident, compte)
    return a["plancher"] if a else None


def _exiger(ref, compte):
    a = article(ref, compte)
    if a:
        return a
    if compte is None and any(article(ref, c) for c in config.TAILLE_COMPTE):
        raise prix.PrixInterdit("« %s » est sur plusieurs comptes : ajoute le nom du compte (%s)"
                                % (ref, " ou ".join(config.TAILLE_COMPTE)))
    raise prix.PrixInterdit("je ne trouve pas un seul article qui corresponde à « %s »%s"
                            % (ref, " chez " + compte if compte else ""))


def _appliquer(a, changement, **autres):
    """Enregistre un changement dans la ligne de CET article sur CE compte, et aucune autre."""
    if changement.note:
        noter_jour(*changement.note)
    valeurs = dict(changement.valeurs, **autres)
    if valeurs:
        with base.connexion() as c:
            c.execute("UPDATE prix_articles SET %s WHERE id=? AND compte=?" % ",".join(n + "=?" for n in valeurs),
                      list(valeurs.values()) + [a["id"], a["compte"]])
    return article(a["id"], a["compte"])


def creer(ident, titre, compte=None):
    with base.connexion() as c:
        c.execute("INSERT OR IGNORE INTO prix_articles(id,titre,compte,cree_le) VALUES(?,?,?,?)",
                  (ident, titre, compte or "", time.time()))
    return article(ident, compte or "")


def releve(ident, achat, taille, coupon=0, source="shein", compte=None):
    """Relevé du prix sur la page du fournisseur, taille cliquée, coupon déduit."""
    a = article(ident, compte)
    if not a:
        raise prix.PrixInterdit("article inconnu : %s" % ident)
    return _appliquer(a, prix.ArticlePrix(a).releve(int(achat), taille, grille()),
                      coupon=int(coupon), releve_le=time.time(), source=source)


def fixer_a_la_main(ref, montant, compte=None):
    """« prix cargo vert 29,90 » : ce prix n'est plus jamais recalculé par la grille."""
    a = _exiger(ref, compte)
    return _appliquer(a, prix.ArticlePrix(a).fixe_a_la_main(montant))


def achat_reel(ref, paye, compte=None):
    """Prix réellement payé dans la commande (coupon compris) : corrige l'article et la marge de sa vente."""
    a = _exiger(ref, compte)
    a = _appliquer(a, prix.ArticlePrix(a).paye(paye))
    with base.connexion() as c:                           # article noté sans compte (avant MC1) : toutes ses ventes
        n = c.execute("UPDATE ventes SET cout=? WHERE annonce=? AND ? IN ('', compte)", (paye, a["id"], a["compte"])).rowcount
    return a, n


def marche(ident, prix_vinted, compte=None):
    """Range le prix du marché. Information seulement : ne change JAMAIS le prix."""
    milieu, nombre = prix.mediane(prix_vinted)
    a = article(ident, compte)
    if a:
        _appliquer(a, prix.Changement({"marche": milieu, "marche_n": nombre}))
    return milieu


def ligne_carte(ident, compte=None):
    a = article(ident, compte)
    if not a:
        raise prix.PrixInterdit("pas de relevé du prix fournisseur : pas de carte")
    return prix.ArticlePrix(a).resume(time.time())


# --- baisses ------------------------------------------------------------------
def baisses_a_faire(maintenant=None, hasard=random.randint):
    """Articles en ligne qui doivent baisser aujourd'hui, avec une heure étalée dans la journée."""
    maintenant = maintenant or time.time()
    dues = [(a, prix.ArticlePrix(a).baisse_due(maintenant)) for a in tous()]
    return sorted(({"id": a["id"], "compte": a["compte"], "avant": a["prix"], "apres": nouveau,
                    "heure": maintenant + hasard(10 * 60, 10 * 3600)} for a, nouveau in dues if nouveau), key=lambda x: x["heure"])


def baisse_verifiee(ident, prix_lu_sur_vinted, attendu, compte=None):
    """Enregistre une baisse SEULEMENT si le prix relu sur Vinted est bien le nouveau prix."""
    a = article(ident, compte)
    if prix_lu_sur_vinted != attendu or not a:
        return False
    changement = prix.ArticlePrix(a).baisse(attendu)
    _appliquer(a, changement)
    return bool(changement.valeurs)


# --- récap du soir --------------------------------------------------------------
def _cle_du_jour():
    return "prix_" + boutique.jour(time.time(), "%Y-%m-%d")


def noter_jour(genre, texte):
    cle = _cle_du_jour()
    d = json.loads(base.lire(cle, "{}"))
    d.setdefault(genre, []).append(texte)
    base.ecrire(cle, json.dumps(d, ensure_ascii=False))


def lignes_recap():
    d = json.loads(base.lire(_cle_du_jour(), "{}"))
    noms = {"baisse": "📉 Baisses", "offre": "🤝 Offres acceptées", "contre": "↩️ Contre-offres",
            "remontee": "⚠️ Prix remontés (Shein a augmenté)"}
    lignes = []
    for genre, titre in noms.items():
        if d.get(genre):
            lignes.append("%s : %d" % (titre, len(d[genre])))
            lignes += ["  • " + t for t in d[genre][:8]]
    return lignes
