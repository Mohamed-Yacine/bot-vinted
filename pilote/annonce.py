"""Ce que le bot écrira dans le formulaire Vinted, à partir d'une fiche. Aucune page web ici : que des règles.

Règles validées par Yacine le 21/12/2026 (tests : tests/test_annonce.py) :
  C1. cargo large ou parachute → Femmes › Vêtements › Pantalons et leggings › Pantalons à jambes larges
  C2. jogger cargo → Femmes › Vêtements › Pantalons et leggings › Autres pantalons
  C3. cargo en jean → Femmes › Vêtements › Jeans (sous-catégorie choisie sur la vraie page). Un jogger EN JEAN va
      dans Jeans : c'est la matière qui range l'article chez Vinted.
  E1/E2. « Très bon état », « Sans marque ». Taille de la modèle. Colis « Petit ».
"""
import re
import unicodedata
from dataclasses import dataclass, field

from . import comptes, config, redaction

PANTALONS = ["Femmes", "Vêtements", "Pantalons et leggings"]
JEANS = ["Femmes", "Vêtements", "Jeans"]
# Règle CH1 (Eden, 22/12/2026) : les catégories HOMMES, lues sur vinted.fr. Pas de « jeans larges » chez les hommes.
PANTALONS_HOMME = ["Hommes", "Vêtements", "Pantalons"]
JEANS_HOMME = ["Hommes", "Vêtements", "Jeans", "Jeans coupe droite"]
CATEGORIES_HOMME = {"Pantalons à jambes larges": PANTALONS_HOMME + ["Pantalons à jambes larges"],
                    "Jogging": PANTALONS_HOMME + ["Jogging"], "Autres pantalons": PANTALONS_HOMME + ["Autres pantalons"],
                    "Jeans coupe droite": JEANS_HOMME}
# Dans Jeans, la sous-catégorie est lue sur la page : on prend la première qui existe dans cet ordre.
PREFERENCES_JEANS = ["Jeans larges", "Jeans boyfriend", "Jeans droits", "Autres"]

# Les couleurs de Vinted (carte du 21/12/2026). Ordre = du plus précis au plus général.
COULEURS = [("bleu marine", "Marine"), ("marine", "Marine"), ("bleu clair", "Bleu clair"), ("vert fonce", "Vert foncé"),
            ("kaki", "Kaki"), ("militaire", "Kaki"), ("camouflage", "Kaki"), ("olive", "Kaki"),
            ("noir", "Noir"), ("gris", "Gris"), ("anthracite", "Gris"), ("blanc", "Blanc"), ("creme", "Crème"),
            ("ecru", "Crème"), ("beige", "Beige"), ("sable", "Beige"), ("abricot", "Abricot"), ("orange", "Orange"),
            ("corail", "Corail"), ("bordeaux", "Bordeaux"), ("rouge", "Rouge"), ("fuchsia", "Fuchsia"), ("rose", "Rose"),
            ("lila", "Lila"), ("violet", "Violet"), ("turquoise", "Turquoise"), ("menthe", "Menthe"), ("vert", "Vert"),
            ("bleu", "Bleu"), ("marron", "Marron"), ("chocolat", "Marron"), ("camel", "Marron"),
            ("moutarde", "Moutarde"), ("jaune", "Jaune"), ("argent", "Argenté"), ("argente", "Argenté"), ("argentee", "Argenté"),
            ("dore", "Doré"), ("doree", "Doré"), ("lilas", "Lila")]
# Fibres que Vinted connaît sous ce nom (le champ Matériau est « recommandé », pas obligatoire).
FIBRES = {"coton": "Coton", "polyester": "Polyester", "viscose": "Viscose", "lin": "Lin", "laine": "Laine",
          "nylon": "Nylon", "polyamide": "Polyamide", "elasthanne": "Élasthanne", "denim": "Denim", "soie": "Soie"}


def _simple(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _a(mot, texte):
    return re.search(r"\b%s\b" % mot, texte) is not None


def est_en_jean(fiche):
    """Titre et matière seulement : une description peut dire « plus léger qu'un jean »."""
    t = _simple((fiche.get("titre") or "") + " " + (fiche.get("matiere") or ""))
    return _a("jean", t) or _a("jeans", t) or _a("denim", t)


def chemin_categorie(fiche):
    """C3 d'abord (la matière range l'article), puis C2, puis C1. Compte homme : les mêmes, chez les hommes (CH1)."""
    if comptes.de(fiche.get("compte")).homme:
        t = _simple(fiche.get("titre", ""))
        jogging = any(_a(m, t) for m in ("jogging", "jogger", "survetement"))
        return list(CATEGORIES_HOMME["Jeans coupe droite" if est_en_jean(fiche) else
                                     "Jogging" if jogging else "Pantalons à jambes larges"])
    if est_en_jean(fiche):
        return list(JEANS)
    if _a("jogger", _simple(fiche.get("titre", ""))):
        return PANTALONS + ["Autres pantalons"]
    return PANTALONS + ["Pantalons à jambes larges"]


def couleur_vinted(couleur):
    t = _simple(couleur)
    return next((v for mot, v in COULEURS if _a(mot, t)), None)


def materiau_vinted(matiere):
    """La fibre au plus gros pourcentage, si Vinted la connaît."""
    parts = re.findall(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:de\s+)?([a-z ]+)", _simple(matiere))
    if not parts:
        return None
    fibre = max(parts, key=lambda p: float(p[0].replace(",", ".")))[1]
    return next((nom for mot, nom in FIBRES.items() if _a(mot, fibre)), None)


def case_materiau(matiere):
    """Règle AC1 : polyester = case laissée vide, la composition est déjà écrite dans la description."""
    fibre = materiau_vinted(matiere)
    return None if fibre == "Polyester" else fibre


def prix_texte(centimes):
    return None if centimes is None else "%d,%02d" % (centimes // 100, centimes % 100)


@dataclass
class Annonce:
    titre: str
    description: str
    categorie: list
    couleur: str
    materiau: str
    prix: str
    photos: list = field(default_factory=list)
    marque: str = config.MARQUE_ANNONCE
    etat: str = config.ETAT_ANNONCE
    taille: str = "M"
    colis: str = "Petit"
    couleur_fiche: str = ""

    def problemes(self):
        """Ce qui empêche l'envoi. Liste vide = on peut remplir."""
        p = []
        if not self.photos:
            p.append("aucune photo")
        elif not any(str(f).endswith("plat.png") for f in self.photos):
            p.append("pas de photo à plat de face (règle A1)")
        if not self.titre.strip():
            p.append("titre vide")
        if not self.couleur:
            p.append("couleur « %s » inconnue chez Vinted" % self.couleur_fiche)
        if not self.prix:
            p.append("pas de prix")
        # La ligne « • État : … » a le droit de dire l'état choisi pour le champ (« neuf » compris), et lui seul.
        relu = "\n".join([self.titre] + [l for l in self.description.split("\n") if l != "• État : " + self.etat.lower()])
        if redaction.phrases_interdites(relu):
            p.append("phrase interdite dans le titre ou la description : %s" % ", ".join(redaction.phrases_interdites(relu)))
        return p


def depuis_fiche(fiche, prix_centimes, photos):
    taille = (fiche.get("taille") or "M").split("/")[0].strip() or "M"
    return Annonce(titre=fiche.get("titre") or "", description=fiche.get("description") or "",
                   categorie=chemin_categorie(fiche), couleur=couleur_vinted(fiche.get("couleur")),
                   couleur_fiche=fiche.get("couleur") or "", materiau=case_materiau(fiche.get("matiere")),
                   prix=prix_texte(prix_centimes), photos=list(photos), taille=taille)
