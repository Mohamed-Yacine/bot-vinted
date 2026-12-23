"""La rédaction d'une fiche par Claude, en UN appel, puis la relecture des phrases interdites.

Règles (CLAUDE.md) : marque « Sans marque » (jamais inventée, règle E2) ; état « Très bon état », donc jamais
« neuf » ni « jamais porté » (règle E1) ; matière = la VRAIE composition, affichée telle quelle
(on peut mettre en avant ses qualités réelles, jamais la remplacer par une autre) ; description écrite par la
vendeuse, sans « la fiche dit », « selon le vendeur », « le tableau indique », « demandez-moi avant d'acheter » ;
si deux infos se contredisent, le tableau des tailles gagne, sinon on n'en parle pas. Rien d'inventé.
"""
import logging
import re

from . import config

journal = logging.getLogger("pilote")

INTERDITS = [
    r"\bla fiche\b", r"\bselon\b", r"d'apr[èe]s (le|la|les) (tableau|fiche|fournisseur|vendeu|photo)",
    r"\ble tableau (indique|dit|précise|mentionne)", r"\bdemandez[- ]moi\b", r"\bdemande[- ]moi avant\b",
    r"\bcontactez[- ]moi avant\b", r"\bn'h[ée]sitez pas [àa] me demander avant\b", r"\ble fournisseur\b",
    r"\bshein (indique|dit|précise|annonce)\b", r"\bje ne l'ai (jamais )?(pas )?(essay|port)",
    r"\bje l'ai (essay|port)",
    # Règle E1 : l'annonce est en « Très bon état », elle ne peut donc pas se dire neuve.
    r"\bneuf\b", r"\bneuve\b", r"\bneufs\b", r"\bneuves\b", r"\bjamais port[ée]", r"\bjamais mise?\b",
    r"\bavec [ée]tiquette", r"\bsans [ée]tiquette", r"\bauthentique\b",
    # Règle E2 : aucune marque nommée (le champ Vinted dit « Sans marque »).
    r"\bmarque\s*:?\s*(shein|zara|hm|h&m|nike|japan\s*style)\b", r"\bmarque\s+\w+\s*style\b",
    # … même sans le mot « marque » (audit du 21/12/2026) : Shein, ses sous-marques, et les plus courantes.
    r"\b(shein|ezwear|qutie|essnce|romwe|dazy|motf|sheglam|coolane|temu|zara|bershka|stradivarius|primark|kiabi|asos|nike|"
    r"adidas|puma|reebok|lacoste|carhartt|dickies|ugg|new\s+balance|levi'?s|dr\.?\s*martens|h\s*&\s*m|pull\s*&\s*bear)\b",
    r"\bmarque\s*:\s*(?!sans marque)\w+",
]

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["est_cargo", "titre", "type", "taille", "couleur", "matiere", "description", "mesures", "doutes",
                 "remarques", "type_article", "style", "arguments"],
    "properties": {
        "est_cargo": {"type": "boolean"},
        "titre": {"type": "string"}, "type": {"enum": ["bas", "autre"]},
        "taille": {"type": "string"}, "couleur": {"type": "string"},
        "matiere": {"type": "string"}, "description": {"type": "string"}, "mesures": {"type": "string"},
        "doutes": {"type": "array", "items": {"type": "string"}},
        "remarques": {"type": "array", "items": {"type": "string"}},
        "type_article": {"type": "string"}, "style": {"type": "string"},
        "arguments": {"type": "array", "items": {"type": "string"}, "maxItems": 2},
    },
}

SYSTEME = """Tu rédiges une annonce Vinted pour une boutique de pantalons cargo et outdoor amples pour femme (style
Y2K, gorpcore, vintage 90 ; tailles S et M), à partir du texte d'une page produit Shein. Réponds en français simple.

- est_cargo : vrai seulement si c'est bien un pantalon cargo, parachute ou outdoor AMPLE (nylon, gorpcore, randonnée) pour femme.
- titre : 60 caractères au plus, clair, avec le type, la coupe, la couleur et la taille. Pas de majuscules partout, pas d'emoji.
- type : "bas" pour un pantalon.
- taille : la taille vendue, sous la forme « M / 38 » (taille FR entre parenthèses sur la page).
- couleur : le coloris VENDU (celui qui est choisi sur la page), en français courant (ex. « vert kaki »).
- matiere : la VRAIE composition, telle qu'écrite sur la page (ex. « 100 % polyester »). Ne la remplace JAMAIS par
  une autre fibre. Si la page ne la donne pas : chaîne vide, et ajoute un doute.
- description : 2 à 4 phrases naturelles et fluides, à la première personne, ton simple et humain : le style, le
  confort, la coupe, ce que le tissu a de bien (fluide, léger, épais…) SI c'est vrai d'après la page. Donne envie,
  sans exagérer. L'article est annoncé en très bon état : ne dis jamais qu'il est neuf.
  PAS de liste, PAS de mesures, PAS de composition, et ne nomme pas la fibre (« polyester »…) ici : le bot ajoute lui-même la liste en dessous.
  INTERDIT : « la fiche », « selon », « d'après le tableau », « le tableau indique », « le fournisseur »,
  « demandez-moi avant d'acheter », dire qu'on l'a essayé ou porté, toute info absente de la page,
  « neuf », « neuve », « jamais porté », « avec étiquette », « authentique », et tout nom de marque.
  « vintage » seul (l'article est récent) : dis « style vintage 90 ». « nylon » si la composition n'en contient pas.
- type_article : le type en quelques mots (ex. « Pantalon cargo parachute », « Jogger cargo en jean »).
- style : 2 ou 3 mots de style vrais pour cet article (ex. « Y2K, streetwear », « gorpcore, outdoor », « vintage 90 »).
- arguments : 1 ou 2 arguments de vente courts et vrais (ex. « Tendance et facile à porter », « Idée cadeau »).
- mesures : les mesures de la taille vendue (tour de taille, hanches, longueur…) prises dans le TABLEAU DES TAILLES.
  Si deux infos se contredisent, celle du tableau gagne ; si aucune n'est sûre, n'en parle pas.
- doutes : SEULEMENT ce qui rendrait l'annonce fausse ou incomplète et qu'une personne doit trancher :
  composition absente, taille vendue introuvable, coloris vendu incertain, contradiction que le tableau ne règle pas,
  ce n'est ni un cargo ni un pantalon outdoor ample. Liste vide si l'annonce est juste.
- remarques : ce que tu as décidé toi-même en suivant ces règles (ex. « tour de taille non indiqué, mesure
  peut-être étirée », « la page dit X, j'ai suivi le tableau », « les avis parlent d'un autre coloris »).
  Les remarques ne bloquent rien ; ne les répète pas dans les doutes."""


class ErreurRedaction(Exception):
    pass


class RedacteurIndisponible(Exception):
    """Celui qui écrit les textes (aujourd'hui Claude) n'a pas répondu."""


LIGNE_MARQUE = re.compile(r"^[ \t]*(?:[•*–-][ \t]*)?marque[ \t]*:.*$\n?", re.I | re.M)


def sans_ligne_marque(texte):
    """Règle E2 : la ligne « Marque : … » est retirée quoi qu'elle nomme. Le champ Vinted dit « Sans marque »."""
    return re.sub(LIGNE_MARQUE, "", texte).strip()


COMME_UN_STYLE = re.compile(r"\b(style|esprit|look|allure|inspir\w+)\b[^.\n]*\bvintage\b", re.I)


def phrases_interdites(texte, matiere=None):
    """Les passages interdits. Avec la vraie composition, « nylon » est interdit s'il n'y en a pas (règle N2)."""
    mauvaises = [m.group(0) for motif in INTERDITS for m in re.finditer(motif, texte, re.I | re.S)]
    if any(re.search(r"\bvintage\b", l, re.I) and not COMME_UN_STYLE.search(l) for l in texte.split("\n")):
        mauvaises.append("vintage (dis « style vintage »)")                                       # règle N1
    if matiere and re.search(r"\bnylon\b", texte, re.I) and not re.search(r"nylon|polyamide", matiere, re.I):
        mauvaises.append("nylon (la composition dit : %s)" % matiere)
    return mauvaises


QUALITES = ("fluide, légère, solide et qui sèche vite", "solide et qui sèche vite")


def matiere_annonce(f):
    """La vraie composition, toujours (règle AC1 : la case Matériau reste vide pour le polyester, c'est donc ici qu'on le dit).
    Pour du polyester, ses vraies qualités en plus ; « fluide, légère » seulement si rien ne dit le contraire (règle DS3)."""
    from . import annonce
    m = (f.get("matiere") or "").strip()
    if annonce.materiau_vinted(m) != "Polyester":
        return m
    texte = "%s\n%s" % (f.get("details") or "", f.get("description") or "")
    deja = next((q for q in QUALITES if q in texte), None)
    lourd = annonce.est_en_jean(f) or re.search(r"[ée]pais|chaud|polaire|molleton|doubl[ée]\b|doublure (?!absente)|lourd",
                                                re.sub(r"sans doublure", "", texte), re.I)
    return "%s, %s" % (m, deja or QUALITES[1 if lourd else 0])


TAILLE_FIN = re.compile(r"\s*(taille\s*)?\b[SM]\s*(/?\s*\d+)?\s*$")


def avec_liste(f):
    """La description = la liste à puces, et rien d'autre (règle AC2), construite à partir de la fiche, jamais inventée.
    Si la description a déjà sa liste, on n'en garde que les puces, type et matière remis aux règles."""
    f = dict(f)
    d = (f.get("description") or "").strip()
    if "\n• État : " in "\n" + d:
        lignes = []                              # liste déjà là : on remet seulement type et matière aux règles
        for l in d.split("\n"):
            if not l.startswith("• "):
                continue
            if l.startswith("• Type : "):
                l = TAILLE_FIN.sub("", l)
            elif l.startswith("• Matière : ") and matiere_annonce(f):
                l = "• Matière : " + matiere_annonce(f)
            lignes.append(l)
        f["description"] = "\n".join(lignes)
        return f
    # Style et type passent le même filtre que le reste : un morceau interdit est retiré, pas publié.
    propre = lambda t: "" if phrases_interdites(t or "") else (t or "").strip()
    type_article = TAILLE_FIN.sub("", propre(f.get("type_article")) or propre(f.get("titre"))).strip()
    taille = f.get("taille") or ""               # règle DS2 : jamais les mesures, Yacine les donne en message
    liste = ["• Type : " + type_article] if type_article else []
    liste += ["• Matière : " + matiere_annonce(f)] if matiere_annonce(f) else []
    liste += ["• Couleur : " + f["couleur"]] if (f.get("couleur") or "").strip() else []
    style = (f.get("style") or "").strip()
    liste += ["• Style : " + style] if style and propre("Style : " + style) else []
    liste += ["• État : " + config.ETAT_ANNONCE.lower()]
    liste += ["• Taille : " + taille] if taille.strip() else []
    f["description"] = "\n".join(liste)
    return f


def relire(f, demander):
    """Relecture : toute phrase interdite est réécrite (une fois) par `demander`, sinon c'est un doute."""
    f["doutes"] = list(f.get("doutes") or [])
    for champ in ("titre", "description"):
        mauvaises = phrases_interdites(f[champ], f.get("matiere"))
        if not mauvaises:
            continue
        try:
            r = demander("Réécris ce texte d'annonce Vinted en supprimant ou reformulant les passages interdits. "
                         "Ne change rien d'autre, n'ajoute aucune information. L'article est annoncé en « Très bon état » : "
                         "« neuf », « jamais porté » ou « avec étiquette » deviennent « en très bon état ». "
                         "Ne nomme aucune marque.",
                         "PASSAGES INTERDITS : %s\n\nTEXTE :\n%s" % (", ".join(sorted(set(mauvaises))), f[champ]),
                         {"type": "object", "additionalProperties": False, "required": ["texte"],
                          "properties": {"texte": {"type": "string"}}}, delai=120)
            f[champ] = r["texte"].strip()
        except RedacteurIndisponible as e:
            journal.warning("réécriture du %s impossible : %s", champ, e)      # le texte reste interdit : doute ci-dessous
        if phrases_interdites(f[champ], f.get("matiere")):
            f["doutes"].append("phrase interdite restée dans le %s" % champ)
    return f


CM = r"\d+(?:[.,]\d+)?\s*cm\b"


def sans_mesures(texte):
    """Règle DS2 : aucune mesure dans l'annonce. Au-dessus de la liste, on retire aussi les lignes de composition
    (la vraie matière est dans la liste)."""
    lignes, gardees = texte.split("\n"), []
    for l in lignes:
        if l.lstrip().startswith("•"):
            l = re.sub(r"\s*\([^)]*%s[^)]*\)" % CM, "", l)
        elif re.search(CM, l) or re.search(r"\d\s*%", l):
            if len(lignes) > 1 and gardees:
                continue
            l = re.sub(r",?[^,.:;]*%s" % CM, "", l)          # une seule phrase : on n'enlève que la mesure
        gardees.append(l)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(gardees)).strip()


def verifier_tout(f):
    """Dernier filet, sur le texte FINAL (liste et arguments compris) : ce qui reste interdit devient un doute."""
    reste = phrases_interdites(f["description"], f.get("matiere"))
    if reste and not any("dans le description" in d for d in f["doutes"]):
        f["doutes"].append("phrase interdite restée dans le description : %s" % ", ".join(sorted(set(reste))))
    return f


def _personne(*_, **__):
    raise RedacteurIndisponible("personne pour réécrire")


def mettre_aux_regles(f, demander=None):
    """Une fiche écrite avant les règles E1/E2 : marque « Sans marque », plus de ligne « Marque : … », et
    relecture des phrases devenues interdites (« neuf », « jamais porté »…). Sans `demander`, elles deviennent un doute."""
    f = dict(f)
    f["marque"] = config.MARQUE_ANNONCE
    f["description"] = sans_mesures(sans_ligne_marque(f.get("description") or ""))
    return verifier_tout(relire(avec_liste(f), demander or _personne))


def rediger(article, demander, systeme=None):
    """`demander` : celui qui écrit (claude.demander). `systeme` : la consigne du compte (celle de Vittoria par défaut)."""
    message = ("Taille vendue : %s (bouton « %s »).\nTitre de la page : %s\n\nTEXTE DE LA PAGE :\n%s"
               % (article["taille"], article.get("bouton_taille") or "", article.get("titre_page", ""),
                  article.get("texte", "")[:20000]))
    try:
        f = demander(systeme or SYSTEME, message, SCHEMA, delai=180)
    except RedacteurIndisponible as e:
        raise ErreurRedaction("Claude n'a pas rédigé la fiche (%s)" % e) from None
    f["marque"] = config.MARQUE_ANNONCE          # règle E2
    f["details"], f["description"] = f["description"], ""      # règle AC2 : pour le contrôle des photos, jamais publié
    f["doutes"] = list(f.get("doutes") or [])
    f["remarques"] = list(f.get("remarques") or [])
    relire(f, demander)
    if len(f["titre"]) > 60:
        f["titre"] = f["titre"][:60].rsplit(" ", 1)[0]
    if not f["matiere"].strip():
        f["doutes"].append("composition absente de la page")
    return verifier_tout(avec_liste(f))
