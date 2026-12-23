"""Pose un vrai vêtement détouré sur le parquet de Yacine (règles DC1 à DC5, 23/12/2026).

Aucune image n'est inventée : le vêtement est celui de la photo reçue (seulement recadré et mis à l'échelle), le sol est une vraie photo.
"""
from PIL import Image, ImageFilter, ImageOps

LARGEUR, HAUTEUR = 1200, 1600                             # portrait 3:4, comme les autres photos
PART = 0.86                                               # le vêtement occupe au plus 86 % du cadre
SURFACE = (0.03, 0.90)                                    # part de la photo détourée : en dehors, le détourage est raté
VIDE_MAX = 0.25                                           # trou au milieu du vêtement : au-delà, il en manque sûrement un morceau
FLOU_MAX = 0.06                                           # part de points « ni vêtement ni fond » : au-delà, il a hésité
OMBRES = ((16, 20, 22, 0.38), (4, 6, 5, 0.40))            # décalage x, y, flou, force : lumière qui vient de la gauche


class PhotoARefaire(Exception):
    """La photo ne permet pas un bon résultat : le message dit à Yacine quoi changer."""


def _net(masque):
    return masque.point(lambda v: 255 if v > 127 else 0)


def coupes(masque, marge=3):
    """Les bords de la photo que le vêtement touche : il lui manque un bout de ce côté."""
    x0, y0, x1, y1 = _net(masque).getbbox() or (marge, marge, masque.width - marge, masque.height - marge)
    return [nom for nom, touche in (("à gauche", x0 < marge), ("en haut", y0 < marge), ("à droite", x1 > masque.width - marge),
                                    ("en bas", y1 > masque.height - marge)) if touche]


def vide(masque):
    """La part de vide ENTRE les bords gauche et droit du vêtement, ligne par ligne (0 = plein)."""
    petit = _net(masque.convert("L").resize((200, 266)))
    points, dedans, plein = petit.load(), 0, 0
    for y in range(petit.height):
        xs = [x for x in range(petit.width) if points[x, y]]
        if xs:
            dedans, plein = dedans + xs[-1] - xs[0] + 1, plein + len(xs)
    return 1 - plein / dedans if dedans else 0


def verifier(masque):
    """Règle DC3 : un détourage raté n'est jamais livré."""
    histo, total = masque.convert("L").histogram(), masque.width * masque.height
    surface, hesite = sum(histo[128:]) / total, sum(histo[40:216]) / total
    if not SURFACE[0] <= surface <= SURFACE[1] or hesite > FLOU_MAX:
        raise PhotoARefaire("je n'arrive pas à séparer le vêtement du fond. Pose-le sur un fond d'une autre couleur "
                            "(clair sur foncé, ou foncé sur clair), bien à plat, sans autre objet autour")


def composer(photo, masque, sol):
    """Règle DC1 : le vêtement, tel quel, au milieu du parquet, avec son ombre."""
    verifier(masque)
    x0, y0, x1, y1 = _net(masque).getbbox()
    cadre = (max(0, x0 - 12), max(0, y0 - 12), min(photo.width, x1 + 12), min(photo.height, y1 + 12))
    vetement, alpha = photo.convert("RGB").crop(cadre), masque.convert("L").crop(cadre)
    alpha = alpha.point(lambda v: 0 if v < 110 else 255 if v > 200 else int((v - 110) * 255 / 90))
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))       # pas de liseré de l'ancien fond
    echelle = min(LARGEUR * PART / vetement.width, HAUTEUR * PART / vetement.height)
    taille = (max(1, round(vetement.width * echelle)), max(1, round(vetement.height * echelle)))
    vetement, alpha = vetement.resize(taille, Image.LANCZOS), alpha.resize(taille, Image.LANCZOS)
    image = ImageOps.fit(sol.convert("RGB"), (LARGEUR, HAUTEUR), Image.LANCZOS)
    x, y = (LARGEUR - taille[0]) // 2, (HAUTEUR - taille[1]) // 2
    for dx, dy, flou, force in OMBRES:
        ombre = Image.new("L", image.size, 0)
        ombre.paste(alpha, (x + dx, y + dy))
        ombre = ombre.filter(ImageFilter.GaussianBlur(flou)).point(lambda v, f=force: int(v * f))
        image.paste((30, 24, 20), (0, 0, LARGEUR, HAUTEUR), ombre)
    image.paste(vetement, (x, y), alpha)
    return image
