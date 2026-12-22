"""La carte « 🚀 Annonce à valider » (règles P8 et P9, 22/12/2026). Tests : tests/test_carte_envoi.py.

P8 : rien ne part sur Vinted sans un ✅ sur la carte de cette annonce, même si la fiche n'a aucun doute.
P9 : la carte montre les 10 champs tels qu'ils seront remplis, et ✏️ peut changer n'importe lequel.

La carte EST l'annonce : ce qui partira est relu dans la carte validée, jamais refait à partir de la fiche.
"""
import hashlib
import re
import time
from dataclasses import replace
from pathlib import Path

from . import annonce, base, boutique, cartes, champs, prix, stock, vinted

FIN = "— fin de l'annonce —"
# (ce que Yacine lit, le champ de Annonce). La description vient après, sur plusieurs lignes.
LIGNES = [("Titre", "titre"), ("Catégorie", "categorie"), ("Marque", "marque"), ("Taille", "taille"), ("État", "etat"),
          ("Couleur", "couleur"), ("Matériau", "materiau"), ("Prix", "prix"), ("Colis", "colis")]
EN_COURS = ("a_envoyer", "en_attente", "en_correction")


class PasPrete(ValueError):
    pass


class Illisible(ValueError):
    pass


# --- écrire et relire la carte ------------------------------------------------------------
def _montrer(a, champ):
    v = getattr(a, champ)
    return {"categorie": lambda: v[-1], "prix": lambda: v + " €"}.get(champ, lambda: v or champs.AUCUN)()


def texte(a, fiche, refus=()):
    lignes = ["⚠️ Pas changé : " + r for r in refus] + ([""] if refus else [])
    lignes += ["%s : %s" % (nom, _montrer(a, champ)) for nom, champ in LIGNES]
    p, n = prix.article(fiche["id"], fiche["compte"]), stock.combien(fiche["compte"], fiche["id"])
    infos = "💶 Achat %s · Plancher %s\n📦 %d en stock%s\n📸 %d photo(s)" % (
        boutique.euros(p["achat"]), boutique.euros(p["plancher"]), n,
        "" if n else " : elle ne partira pas tant que tu n'as pas la pièce (« stock %s 1 »)" % stock.reference(fiche), len(a.photos))
    return "\n".join(lignes) + "\n\nDescription :\n" + a.description + "\n" + FIN + "\n" + infos


def appliquer(carte):
    """Juste après le ✅ : le prix de la carte devient celui de l'article."""
    f = _fiche_de(carte)
    validee(f["compte"], f["id"])


def lire(texte_):
    """Les 10 valeurs écrites sur la carte, telles quelles."""
    m = re.search(r"^(.*?)^Description :\n(.*?)\n" + re.escape(FIN), texte_, re.S | re.M)
    if not m:
        raise Illisible("la carte n'est plus lisible")
    lues = {"description": m.group(2).strip()}
    for nom, champ in LIGNES:
        l = re.search(r"^%s :[ \t]*(.*)$" % nom, m.group(1), re.M)
        lues[champ] = l.group(1).strip() if l else ""          # ligne effacée par une correction = champ vidé
    return lues


def _annonce(texte_, photos):
    """La carte (toujours écrite par `texte`, donc propre) → l'annonce à envoyer."""
    v = lire(texte_)
    v["categorie"] = list(champs.CATEGORIES[v["categorie"]])
    v["prix"] = annonce.prix_texte(vinted.centimes(v["prix"]))
    v["materiau"] = None if v["materiau"] == champs.AUCUN else v["materiau"]
    return annonce.Annonce(photos=photos, couleur_fiche=v["couleur"], **v)


# --- retrouver ----------------------------------------------------------------------------
def _fiche(compte, article):
    with base.connexion() as c:
        f = c.execute("SELECT * FROM fiches WHERE compte=? AND id=?", (compte, article)).fetchone()
    return dict(f) if f else None


def _fiche_de(carte):
    """La fiche d'une carte, en remontant ses versions corrigées jusqu'à la première."""
    while carte["parent"]:
        carte = cartes.lire(carte["parent"])
    with base.connexion() as c:
        e = c.execute("SELECT * FROM envois WHERE carte=?", (carte["id"],)).fetchone()
    return _fiche(e["compte"], e["article"])


def _envoi(compte, article):
    with base.connexion() as c:
        return c.execute("SELECT * FROM envois WHERE compte=? AND article=? ORDER BY carte DESC LIMIT 1",
                         (compte, article)).fetchone()


def actuelle(compte, article):
    """La dernière version de la carte de cette annonce, ou None."""
    e = _envoi(compte, article)
    carte = cartes.lire(e["carte"]) if e else None
    while carte and carte["statut"] == "corrige":
        carte = cartes.suivante(carte["id"])
    return carte


def _empreinte(photos):
    h = hashlib.sha256()
    for p in photos:
        h.update(p.name.encode() + hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


# --- les trois actions ----------------------------------------------------------------------
def proposer(compte, article):
    """Crée la carte (ou renvoie celle qui attend déjà, ou celle déjà validée et toujours bonne)."""
    carte, f = actuelle(compte, article), _fiche(compte, article)
    if deja_partie(compte, article):
        raise PasPrete("je ne sais pas encore si elle est en ligne" if f and f["statut"] == "a_verifier"
                       else "l'annonce est déjà en ligne")
    if carte and (carte["statut"] in EN_COURS or validee(compte, article)):
        return carte["id"]
    if not f or f["statut"] != "prete":
        raise PasPrete("la fiche n'est pas prête : elle a encore un doute, ou elle a été refusée")
    p, photos = prix.article(article, compte), vinted.photos_de(f)
    if not p or not p["prix"] or not p["plancher"]:
        raise PasPrete("je ne connais pas encore son prix d'achat")
    if carte and carte["statut"] == "valide":            # déjà validée un jour : on garde tes modifications
        a = replace(_annonce(carte["texte"], photos), prix=annonce.prix_texte(p["prix"]))
    else:
        a = annonce.depuis_fiche(f, p["prix"], photos)
    if a.problemes():
        raise PasPrete(" ; ".join(a.problemes()))
    planche = Path(f["dossier"]) / "planche.jpg"          # les photos de l'annonce côte à côte
    n = cartes.creer("envoi", texte(a, f), photo=planche if planche.is_file() else photos[0])
    with base.connexion() as c:
        c.execute("INSERT INTO envois(carte,compte,article,photos,le) VALUES(?,?,?,?,?)",
                  (n, compte, article, _empreinte(photos), time.time()))
    return n


def corriger(carte, phrase, corriger_texte):
    """✏️ : Claude applique la phrase au texte, puis CHAQUE champ changé est vérifié. Renvoie la nouvelle carte."""
    f = _fiche_de(carte)
    photos = vinted.photos_de(f)
    a, avant, apres = _annonce(carte["texte"], photos), lire(carte["texte"]), lire(corriger_texte(carte["texte"], phrase))
    regles, refus = champs.Regles(f), []
    for nom, champ in LIGNES + [("Description", "description")]:
        if apres[champ] == avant[champ]:
            continue
        try:
            if not apres[champ] and champ != "materiau":       # seul le matériau est facultatif chez Vinted
                raise champs.Refus("ce champ est obligatoire")
            a = replace(a, **{champ: regles.verifier(champ, apres[champ])})
        except champs.Refus as e:
            refus.append("%s, %s" % (nom.lower(), e))
    return texte(replace(a, description=_accorder(a)), f, refus)


def _accorder(a):
    """La liste de la description dit le même état et la même taille que les champs."""
    lignes = []
    for l in a.description.split("\n"):
        if l.startswith("• État : "):
            l = "• État : " + a.etat.lower()
        elif l.startswith("• Taille : ") and l[len("• Taille : "):].split("/")[0].strip() != a.taille:
            l = "• Taille : " + a.taille
        lignes.append(l)
    return "\n".join(lignes)


def deja_partie(compte, article):
    """Vrai si cet article est en ligne, ou l'est peut-être. L'historique des clics fait foi, pas le statut de la fiche."""
    with base.connexion() as c:
        return c.execute("SELECT 1 FROM publications WHERE compte=? AND article=? AND etat IN ('clic','incertain','en_ligne')",
                         (compte, article)).fetchone() is not None


def annonce_validee(compte, article):
    """L'annonce telle qu'elle est écrite sur la dernière carte, sans revérifier (elle est déjà partie, ou peut-être)."""
    return _annonce(actuelle(compte, article)["texte"], vinted.photos_de(_fiche(compte, article)))


def validee(compte, article):
    """L'annonce qui a le ✅ et qui est toujours bonne (mêmes photos, prix au-dessus du plancher du jour), sinon None."""
    carte, f = actuelle(compte, article), _fiche(compte, article)
    if not carte or carte["statut"] != "valide" or not f:
        return None
    photos = vinted.photos_de(f)
    if _empreinte(photos) != _envoi(compte, article)["photos"]:
        return None
    a, plancher = _annonce(carte["texte"], photos), champs.plancher_de(article, compte)
    voulu = vinted.centimes(a.prix)
    if plancher is None or voulu < plancher or a.problemes():
        return None
    # Au premier regard après le ✅, le prix validé devient celui de tout le bot. S'il change ENSUITE (« prix … 35 »),
    # la carte ne dit plus le bon prix : il en faut une nouvelle.
    applique = "carte_prix_applique_%d" % carte["id"]
    if prix.article(article, compte)["prix"] != voulu:
        if base.lire(applique):
            return None
        prix.fixer_a_la_main(article, voulu, compte)
    if not base.lire(applique):
        base.ecrire(applique, "oui")
    return a
