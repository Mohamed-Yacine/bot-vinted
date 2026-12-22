"""Le rendu d'un vrai téléphone en intérieur (règle EH4, Yacine, 22/12/2026 : « attention aux photos trop lisses »).

Le générateur rend tout net et lisse. On remet ce que fait un petit capteur : piqué un peu mou, grain plus fort dans les ombres,
bruit de couleur en taches, compression JPEG. Le vêtement ne change ni de forme ni de couleur.
"""
import io

from PIL import Image, ImageChops, ImageFilter

# Réglé à l'œil sur le velours noir : plus fort, on ne voit plus les côtes du tissu.
FORCE = {"lumiere": 4.5, "couleur": 1.5, "flou": 0.45, "jpeg": 88}


def _bruit(taille, force, grosseur):
    petit = (max(1, int(taille[0] / grosseur)), max(1, int(taille[1] / grosseur)))
    return Image.effect_noise(petit, force).resize(taille, Image.BICUBIC)


def _ajouter(canal, bruit):
    return ImageChops.add(canal, bruit, 1, -127)      # le bruit de Pillow est centré sur 127,5


def comme_un_telephone(image, force=None):
    f = dict(FORCE, **(force or {}))
    y, cb, cr = image.convert("RGB").filter(ImageFilter.GaussianBlur(f["flou"])).convert("YCbCr").split()
    fort = _ajouter(y, _bruit(y.size, f["lumiere"], 1.25))
    leger = _ajouter(y, _bruit(y.size, f["lumiere"] * 0.45, 1.25))
    y = Image.composite(leger, fort, y.point(lambda v: min(255, int(v * 1.1))))      # plus de grain dans les ombres
    cb, cr = (_ajouter(c, _bruit(c.size, f["couleur"], 3.5)) for c in (cb, cr))
    memoire = io.BytesIO()
    Image.merge("YCbCr", (y, cb, cr)).convert("RGB").save(memoire, "JPEG", quality=f["jpeg"])
    return Image.open(memoire).convert("RGB")


def appliquer(fichier):
    image = Image.open(fichier)
    image.load()
    comme_un_telephone(image).save(fichier)
