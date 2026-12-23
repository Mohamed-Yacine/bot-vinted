"""Décide si un message est une commande (un mot EXACT, seul) ou une phrase pour Claude."""
import difflib
import re
import unicodedata

from . import config

COMMANDES = {
    "statut": "l'état du serveur et du bot",
    "ventes": "les ventes",
    "pause": "ne plus envoyer de cartes",
    "reprends": "recommencer à envoyer les cartes",
    "tableau": "le lien du tableau de bord et les cartes",
    "tus": "ce que le bot a gardé pour lui",
    "photo": "mettre un vêtement que tu as en main sur ton parquet",
    "prix": "la grille des prix actuelle",
    "fiches": "toutes les fiches, avec leur numéro",
    "stock": "le stock de chaque article",
    "publication": "si la publication sur Vinted est ouverte ou coupée",
    "aide": "cette liste",
}
COMMANDES_ADMIN = {"invite": "créer le lien d'invitation d'Adnene"}


def commande(texte):
    """Renvoie la commande si le message ENTIER est ce mot (majuscules et / du menu acceptés), sinon None."""
    mot = unicodedata.normalize("NFC", texte).strip().casefold()
    if mot.startswith("/"):
        mot = mot[1:]
    return mot if mot in COMMANDES or mot in COMMANDES_ADMIN else None


def ordre_prix(texte):
    """« prix cargo vert 29,90 » → ('prix', 'cargo vert', '29,90') ; « achat cargo vert 6,90 » → ('achat', ...).

    Renvoie None si le message n'a pas exactement cette forme (mot-clé, article, montant à la fin)."""
    mots = unicodedata.normalize("NFC", texte).strip().split()
    if len(mots) < 3 or mots[0].casefold() not in ("prix", "achat"):
        return None
    montant = mots[-1]
    if mots[-1] in ("€", "euros") and len(mots) >= 4:
        montant, mots = mots[-2], mots[:-1]
    if not any(ch.isdigit() for ch in montant):
        return None
    return mots[0].casefold(), " ".join(mots[1:-1]), montant


def ordre_publication(texte):
    """« publication on » / « publication off », seuls dans le message (règle P1)."""
    if texte.casefold().split() == ["publication", "on"]:
        return "on"                                            # ouvrir : exactement ces deux mots
    mots = re.sub(r"[^\w\s]", " ", texte.casefold()).split()   # couper : sans chipoter sur la ponctuation
    couper = {"publication off", "publication stop", "stop publication", "coupe publication", "coupe la publication"}
    court = len(mots) <= 5 and "publication" in mots and ("off" in mots or "stop" in mots)
    return "off" if (court or " ".join(mots) in couper) and "?" not in texte else None


def ordre_stock(texte):
    """« stock <article> <nombre> » → (article, nombre) (règle P2)."""
    mots = unicodedata.normalize("NFC", texte).split()
    if len(mots) < 3 or mots[0].casefold() != "stock" or not re.fullmatch(r"[0-9]+", mots[-1]):
        return None
    return " ".join(mots[1:-1]), int(mots[-1])


REFERENCE = r"([0-9]+)(?:\s+([^\W\d]\w*))?"


def _reference(chiffres, compte):
    """« 1475 », ou « 1475 eden » si le même article est sur deux comptes (règle MC1). Un autre mot = pas une commande."""
    if compte is None:
        return chiffres
    return "%s %s" % (chiffres, compte.casefold()) if compte.casefold() in config.TAILLE_COMPTE else None


def ordre_en_ligne(texte):
    """« en ligne 1475 » → (True, '1475') ; « pas en ligne 1475 » → (False, '1475')."""
    m = re.fullmatch(r"\s*(pas\s+)?en\s+ligne\s+" + REFERENCE + r"\s*", texte, re.I)
    ref = _reference(m.group(2), m.group(3)) if m else None
    return (not m.group(1), ref) if ref else None


def est_compte_ok(texte):
    """« compte ok », seul : Yacine a débloqué un compte Vinted (règle P6)."""
    return texte.casefold().split() == ["compte", "ok"]


def ordre_annonce(texte):
    """« annonce 1475 » → '1475' : demande la carte à valider avant Vinted (règle P9)."""
    m = re.fullmatch(r"\s*annonce\s+" + REFERENCE + r"\s*", texte, re.I)
    return _reference(m.group(1), m.group(2)) if m else None


LIEN_SHEIN = re.compile(r"^https?://\S*shein\.com/\S*-p-\d+\.html\S*$", re.I)


def ordre_cherche(texte, comptes):
    """« cherche [mots ou lien] [compte] » → (mots, compte) ; un lien Shein, seul ou suivi d'un compte, aussi (règle ED4).
    Sans nom de compte : le premier. « Eden » et « eden », c'est pareil."""
    t = unicodedata.normalize("NFC", texte).strip()
    defaut = next(iter(comptes), None)
    mots = t.split()
    demande = bool(mots) and mots[0].casefold() == "cherche"
    if demande:
        mots = mots[1:]
    compte = defaut
    if mots and mots[-1].casefold() in comptes:
        compte = mots.pop().casefold()
    if demande or (len(mots) == 1 and LIEN_SHEIN.match(mots[0])):
        return " ".join(mots), compte          # rien = les mots du compte, choisis au moment de chercher (S3)
    return None


def compte_mal_ecrit(texte, comptes):
    """Règle MC2 : « cherche … edden » → « eden », le compte que Yacine voulait sûrement dire. None si tout va bien.
    Le bot refuse alors, au lieu de chercher pour le premier compte."""
    mots = unicodedata.normalize("NFC", texte).casefold().split()
    if len(mots) < 2 or not (mots[0] == "cherche" or LIEN_SHEIN.match(mots[0])) or mots[-1] in comptes:
        return None
    dernier = mots[-1].strip(".,;:!?")
    if dernier in comptes:
        return dernier
    entier = next((c for c in comptes if len(dernier) > 3 and c.startswith(dernier + "_")), None)     # « vittoria »
    return entier or next(iter(difflib.get_close_matches(dernier, list(comptes), 1, 0.75)), None)


MOTS_OK = {"ok", "okay", "fait", "c est fait", "c est passe", "c est bon", "passe", "c bon"}


def est_ok(texte):
    """« ok », « fait », « c'est passé »… seul dans le message (pour dire qu'une vérification Shein est passée)."""
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().casefold()
    t = re.sub(r"[^a-z ]", " ", t)
    return " ".join(t.split()) in MOTS_OK


def photo_recue(message):
    """L'identifiant de la photo d'un message Telegram (la plus grande version), envoyée en photo ou en fichier. Sinon None."""
    if message.get("photo"):
        return message["photo"][-1]["file_id"]
    fichier = message.get("document") or {}
    return fichier.get("file_id") if (fichier.get("mime_type") or "").startswith("image/") else None


def est_parquet(legende):
    """Légende « /parquet » : c'est le sol vide, pas un vêtement (règle DC4)."""
    return (legende or "").strip().casefold().lstrip("/") == "parquet"
