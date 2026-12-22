"""Les prix : grille, plancher, vrai prix d'achat, marché, baisses, offres et recalage. Montants en centimes.

Règles (voir CLAUDE.md, réglages dans config.py) :
- Prix affiché = achat × multiplicateur de la grille (au prorata entre deux points), arrondi au ,90 du dessus.
- Plancher = le plus haut de (achat + 10 €) et (achat × 1,4). Jamais rien sous le plancher.
- Règles PL1 à PL5 (21/12/2026) : un seul point d'écriture (au_dessus_du_plancher), pas de prix à la main sans
  prix d'achat, « achat <payé> » remonte le prix, la grille ne descend pas sous le coefficient du plancher,
  offres et baisses non plus. Tests : tests/test_plancher.py.
- Une carte « fiche » exige un relevé Shein dans la taille vendue de moins de 24 h.
- Le prix du marché Vinted est une INFORMATION, jamais une cible.
- Un prix fixé à la main n'est jamais recalculé.
- Baisses et offres : calculées ici, appliquées sur Vinted seulement quand config.VINTED_RELIE est vrai.
"""
import json
import math
import random
import statistics
import time

from . import base, boutique, cartes, config


class PrixInterdit(Exception):
    pass


# --- grille et plancher ---------------------------------------------------
def grille():
    """La grille en vigueur : celle validée par Yacine (recalage) sinon celle de config.py."""
    g = base.lire("grille")
    return [tuple(p) for p in json.loads(g)] if g else list(config.GRILLE)


def multiplicateur(achat, g=None):
    g = sorted(g or grille())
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


def prix_affiche(achat, g=None):
    """Le prix de la grille, remonté au plancher s'il passe dessous (règle PL1)."""
    return au_90_dessus(au_dessus_du_plancher(int(round(achat * multiplicateur(achat, g))), plancher(achat)))


def plancher(achat):
    p = config.PLANCHER
    return max(achat + p["marge_min"], int(math.ceil(achat * p["coef_min"])))


def au_dessus_du_plancher(prix, plancher_):
    """Règle PL1 (21/12/2026) : AUCUN prix écrit ne passe sous le plancher.

    Toutes les fonctions qui écrivent un prix passent par ici : releve, fixer_a_la_main, achat_reel,
    baisse_verifiee, et prix_affiche. C'est le seul endroit qui décide."""
    if prix is None:
        return None
    return max(int(prix), int(plancher_ or 0))


# --- les articles ---------------------------------------------------------
def article(ref, compte=None):
    """Retrouve un article par son identifiant exact, ou par un morceau UNIQUE de son titre.

    Règle MC1 : un article peut être sur deux comptes, avec un prix chacun. Sans `compte`, s'il y en a deux : None,
    on ne devine jamais."""
    if not ref.strip():
        return None
    with base.connexion() as c:
        tous = [r for r in c.execute("SELECT * FROM prix_articles").fetchall() if compte is None or r["compte"] == compte]
    trouves = [r for r in tous if r["id"] == ref] \
        or [r for r in tous if all(m in r["titre"].casefold() for m in ref.casefold().split())]
    return trouves[0] if len(trouves) == 1 else None


def _modifier(a, **valeurs):
    """Écrit dans la ligne de CET article sur CE compte, et aucune autre."""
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
    """Relevé du prix sur la page du fournisseur, taille cliquée, coupon déduit.

    Recalcule le prix (sauf prix manuel) ; si l'annonce passe sous le nouveau plancher, on remonte et on le note."""
    if taille not in ("S", "M"):
        raise PrixInterdit("taille %s : la boutique ne vend que S et M" % taille)
    a = article(ident, compte)
    if not a:
        raise PrixInterdit("article inconnu : %s" % ident)
    achat = int(achat)
    nouveau_plancher = plancher(achat)
    prix = a["prix"]
    if not a["manuel"] or prix is None:
        if prix is None or a["publie_le"] is None:
            prix = prix_affiche(achat)                     # pas encore en ligne : la grille
        elif prix < nouveau_plancher:
            ancien, prix = prix, prix_affiche(achat)       # en ligne et sous le plancher : on remonte
            noter_jour("remontee", "%s : %s → %s (Shein a monté à %s)" % (
                a["titre"][:40], boutique.euros(ancien), boutique.euros(prix), boutique.euros(achat)))
    prix = au_dessus_du_plancher(prix, nouveau_plancher)
    return _modifier(a, achat=achat, taille=taille, coupon=int(coupon), releve_le=time.time(), source=source, prix=prix,
                     plancher=nouveau_plancher, premier_prix=prix if a["premier_prix"] is None else a["premier_prix"])


def _introuvable(ref, compte):
    if compte is None and any(article(ref, c) for c in config.TAILLE_COMPTE):
        return "« %s » est sur plusieurs comptes : ajoute le nom du compte (%s)" % (ref, " ou ".join(config.TAILLE_COMPTE))
    return "je ne trouve pas un seul article qui corresponde à « %s »%s" % (ref, " chez " + compte if compte else "")


def fixer_a_la_main(ref, prix, compte=None):
    """« prix cargo vert 29,90 » : ce prix n'est plus jamais recalculé par la grille."""
    a = article(ref, compte)
    if not a:
        raise PrixInterdit(_introuvable(ref, compte))
    if not a["plancher"]:                                 # règle PL2
        raise PrixInterdit("je ne connais pas encore le prix d'achat de cet article : "
                           "relève-le d'abord sur Shein, sinon je ne sais pas où est le plancher")
    if prix < a["plancher"]:
        raise PrixInterdit("%s est sous le plancher (%s)" % (boutique.euros(prix), boutique.euros(a["plancher"])))
    return _modifier(a, prix=prix, manuel=1)


def achat_reel(ref, paye, compte=None):
    """Prix réellement payé dans la commande (coupon compris) : corrige l'article et la marge de sa vente."""
    a = article(ref, compte)
    if not a:
        raise PrixInterdit(_introuvable(ref, compte))
    nouveau_plancher = plancher(paye)
    prix_ = a["prix"]
    if prix_ is not None and prix_ < nouveau_plancher:    # règle PL3 : le prix suit le nouveau plancher
        prix_ = au_90_dessus(au_dessus_du_plancher(prix_, nouveau_plancher))
        noter_jour("remontee", "%s : %s → %s (payé %s en vrai)" % (
            a["titre"][:40], boutique.euros(a["prix"]), boutique.euros(prix_), boutique.euros(paye)))
    a = _modifier(a, achat=paye, plancher=nouveau_plancher, prix=prix_)
    with base.connexion() as c:                           # article noté sans compte (avant MC1) : toutes ses ventes
        n = c.execute("UPDATE ventes SET cout=? WHERE annonce=? AND ? IN ('', compte)", (paye, a["id"], a["compte"])).rowcount
    return a, n


def marche(ident, prix_vinted, compte=None):
    """Médiane d'annonces NEUVES comparables. Information seulement : ne change JAMAIS le prix."""
    prix_vinted = [int(p) for p in prix_vinted if p]
    m = int(statistics.median(prix_vinted)) if prix_vinted else None
    a = article(ident, compte)
    if a:
        _modifier(a, marche=m, marche_n=len(prix_vinted))
    return m


def ligne_carte(ident, compte=None):
    """La ligne prix de la carte fiche. Lève PrixInterdit sans relevé de moins de 24 h."""
    a = article(ident, compte)
    if not a or a["achat"] is None or not a["releve_le"]:
        raise PrixInterdit("pas de relevé du prix fournisseur : pas de carte")
    if time.time() - a["releve_le"] > config.RELEVE_MAX:
        raise PrixInterdit("relevé du prix fournisseur trop vieux (plus de 24 h) : pas de carte")
    coupon = " (coupon %s)" % boutique.euros(a["coupon"]) if a["coupon"] else ""
    marche_txt = ("%s (%d annonces neuves, info seulement)" % (boutique.euros(a["marche"]), a["marche_n"])
                  if a["marche"] else "—")
    return "💶 Achat %s en %s%s · Prix affiché %s%s · Plancher %s · Marché %s" % (
        boutique.euros(a["achat"]), a["taille"], coupon, boutique.euros(a["prix"]),
        " (fixé à la main)" if a["manuel"] else "", boutique.euros(a["plancher"]), marche_txt)


# --- baisses ---------------------------------------------------------------
def prochaine_baisse(prix, plancher_, deja):
    """Prix après la baisse suivante, ou None s'il n'y a pas de baisse à faire."""
    b = config.BAISSES
    if deja >= b["max"] or prix <= plancher_:
        return None
    nouveau = max(au_90_dessous(int(prix * (100 - b["pourcent"]) / 100)), plancher_)
    return nouveau if nouveau < prix else None


def baisses_a_faire(maintenant=None):
    """Articles en ligne qui doivent baisser aujourd'hui, avec une heure étalée dans la journée."""
    maintenant = maintenant or time.time()
    jour = 24 * 3600
    a_faire = []
    with base.connexion() as c:
        liste = c.execute("SELECT * FROM prix_articles WHERE publie_le IS NOT NULL AND vendu_le IS NULL "
                          "AND masque=0 AND manuel=0").fetchall()
    for a in liste:
        age = (maintenant - a["publie_le"]) / jour
        if a["baisses"] < len(config.BAISSES["jours"]) and age >= config.BAISSES["jours"][a["baisses"]]:
            nouveau = prochaine_baisse(a["prix"], a["plancher"], a["baisses"])
            if nouveau:
                a_faire.append({"id": a["id"], "compte": a["compte"], "avant": a["prix"], "apres": nouveau,
                                "heure": maintenant + random.randint(10 * 60, 10 * 3600)})
    return sorted(a_faire, key=lambda x: x["heure"])


def baisse_verifiee(ident, prix_lu_sur_vinted, attendu, compte=None):
    """Enregistre une baisse SEULEMENT si le prix relu sur Vinted est bien le nouveau prix."""
    if prix_lu_sur_vinted != attendu:
        return False
    a = article(ident, compte)
    if not a or not a["plancher"]:                         # plancher inconnu : aucune baisse
        return False
    if attendu < a["plancher"]:                           # règle PL5 : jamais enregistré sous le plancher
        noter_jour("refus", "%s : baisse à %s refusée, sous le plancher (%s)" % (
            a["titre"][:40], boutique.euros(attendu), boutique.euros(a["plancher"])))
        return False
    _modifier(a, prix=attendu, baisses=a["baisses"] + 1)
    noter_jour("baisse", "%s : %s → %s" % (a["titre"][:40], boutique.euros(a["prix"]), boutique.euros(attendu)))
    return True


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


# --- récap et recalage -----------------------------------------------------
def noter_jour(genre, texte):
    cle = "prix_" + boutique.jour(time.time(), "%Y-%m-%d")
    d = json.loads(base.lire(cle, "{}"))
    d.setdefault(genre, []).append(texte)
    base.ecrire(cle, json.dumps(d, ensure_ascii=False))


def lignes_recap():
    d = json.loads(base.lire("prix_" + boutique.jour(time.time(), "%Y-%m-%d"), "{}"))
    noms = {"baisse": "📉 Baisses", "offre": "🤝 Offres acceptées", "contre": "↩️ Contre-offres",
            "remontee": "⚠️ Prix remontés (Shein a augmenté)"}
    lignes = []
    for genre, titre in noms.items():
        if d.get(genre):
            lignes.append("%s : %d" % (titre, len(d[genre])))
            lignes += ["  • " + t for t in d[genre][:8]]
    return lignes


def texte_grille(g=None):
    return "📐 Grille des prix\n" + "\n".join(
        "• %s → ×%s" % (boutique.euros(a), ("%.2f" % m).rstrip("0").rstrip(".").replace(".", ","))
        for a, m in sorted(g or grille())) + "\nPlancher : achat + %s ou achat × %s (le plus haut)." % (
        boutique.euros(config.PLANCHER["marge_min"]), str(config.PLANCHER["coef_min"]).replace(".", ","))


def bilan(ventes):
    """Le bilan des dernières ventes, et une proposition de grille."""
    with base.connexion() as c:
        infos = {(r["compte"], r["id"]): r for r in c.execute("SELECT * FROM prix_articles").fetchall()}
    marges, delais, tranches, cout_baisses = [], [], {"<25 €": 0, "25-40 €": 0, ">40 €": 0}, 0
    for v in ventes:
        a = infos.get((v["compte"] if "compte" in v.keys() else "", v["annonce"])) or infos.get(("", v["annonce"]))
        if v["cout"] is not None:
            marges.append(boutique.marge(v))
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
    proposition = [(a, round(max(config.PLANCHER["coef_min"], m * facteur), 2)) for a, m in grille()]
    texte = ("📊 Bilan des %d dernières ventes\n" % len(ventes)
             + "Marge moyenne : %s\n" % (boutique.euros(int(statistics.mean(marges))) if marges else "?")
             + "Délai médian avant vente : %s\n" % ("%.1f jours" % delai if delai is not None else "?")
             + "Ventes selon le premier prix : " + ", ".join("%s %d" % x for x in tranches.items()) + "\n"
             + "Coût des offres et baisses : %s\n\n" % boutique.euros(cout_baisses)
             + "Ma proposition (%s) :\n" % ("garder la grille" if facteur == 1 else
                                            "+5 %" if facteur > 1 else "-5 %")
             + texte_grille(proposition).split("\n", 1)[1]
             + "\n\n✅ = j'applique cette grille · ✏️ = tu la modifies · ❌ = on garde l'actuelle")
    return texte, proposition


def verifier_recalage():
    """Toutes les 10 ventes : carte de bilan. La grille ne change qu'après le ✅ de Yacine."""
    en_cours = base.lire("recalage_carte")
    if en_cours:
        carte = cartes.lire(int(en_cours))
        if carte["statut"] == "valide":
            base.ecrire("grille", base.lire("recalage_grille"))
            base.ecrire("recalage_carte", "")
        elif carte["statut"] in ("refuse", "corrige", "erreur"):
            base.ecrire("recalage_carte", "")     # ✏️ : la version corrigée repasse par une nouvelle carte
        return
    toutes = boutique.ventes()
    fait = int(base.lire("recalage_fait", "0"))
    if len(toutes) // config.RECALAGE_TOUTES <= fait:
        return
    texte, proposition = bilan(toutes[-config.RECALAGE_TOUTES:])
    numero = cartes.creer("finance", texte)
    base.ecrire("recalage_carte", str(numero))
    base.ecrire("recalage_grille", json.dumps(proposition))
    base.ecrire("recalage_fait", str(len(toutes) // config.RECALAGE_TOUTES))


def lire_montant(texte):
    """« 29,90 », « 29.9 », « 29 € » → centimes."""
    t = texte.replace("€", "").replace(" ", "").replace(",", ".")
    try:
        return int(round(float(t) * 100))
    except ValueError:
        return None
