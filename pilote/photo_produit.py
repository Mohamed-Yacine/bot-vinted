"""/photo : Yacine envoie la photo d'un vêtement qu'il a en main, le bot la rend sur son parquet. Rien n'est publié."""
import time
import uuid

from PIL import Image, ImageOps

from . import config, decor, detourage

COTE_MAX = 2400                                           # au-delà, le résultat n'y gagne rien


def dossier():
    d = config.DATA / "photos_produits"
    d.mkdir(parents=True, exist_ok=True)
    return d


def sol():
    return config.DATA / "decor" / "parquet.jpg"


def ouvrir(fichier):
    """La photo, dans le bon sens. PhotoARefaire si ce n'est pas une image que je sais lire (HEIC de l'iPhone)."""
    try:
        with Image.open(fichier) as i:
            image = ImageOps.exif_transpose(i).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        raise decor.PhotoARefaire("je n'arrive pas à lire ce fichier. Envoie-la comme une photo normale, pas comme un fichier") from None
    image.thumbnail((COTE_MAX, COTE_MAX), Image.LANCZOS)
    return image


def changer_sol(fichier):
    """Règle DC4 : la photo du parquet vide devient le nouveau décor."""
    image = ouvrir(fichier)
    if image.width > image.height:
        image = image.rotate(90, expand=True)
    sol().parent.mkdir(parents=True, exist_ok=True)
    provisoire = sol().with_name("parquet_nouveau.jpg")
    image.save(provisoire, quality=93)
    provisoire.replace(sol())


def mettre_en_scene(fichier, detourer=detourage.detourer):
    """Renvoie (photo finie, message). PhotoARefaire dit quoi changer ; la photo reçue n'est jamais modifiée."""
    if not sol().is_file():
        raise decor.PhotoARefaire("il me manque ton parquet. Envoie-moi une photo du sol vide, avec la légende /parquet")
    propre = ouvrir(fichier)
    base = dossier() / ("%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:8]))      # deux photos dans la même seconde
    source, masque, sortie = (base.with_name(base.name + fin) for fin in ("_source.png", "_masque.png", "_studio.jpg"))
    propre.save(source)
    detourer(source, masque)
    with Image.open(masque) as m, Image.open(sol()) as s:
        m = m.convert("L")
        decor.composer(propre, m, s).save(sortie, quality=93)
        manque, trou = decor.coupes(m), decor.vide(m) > decor.VIDE_MAX
    texte = "📸 Voilà ton vêtement sur le parquet. Seul le fond a changé, rien n'est publié."
    if manque:                                            # règle DC2
        texte += "\n⚠️ Il est coupé %s : reprends la photo d'un peu plus loin." % " et ".join(manque)
    if trou:                                              # règle DC3 : un blanc sur un mur blanc perd son dos
        texte += ("\n⚠️ Regarde bien : il manque sûrement un morceau au milieu. Reprends la photo sur un fond d'une autre "
                  "couleur (blanc sur foncé, foncé sur clair).")
    return sortie, texte
