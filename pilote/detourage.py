"""Sépare le vêtement du fond (modèle ISNet, sur le serveur). Il dit où est le vêtement, il ne dessine rien.

Tourne dans un programme à part : il prend 1 Go de mémoire pendant quelques secondes, et le pilote ne doit pas en souffrir.
À la main : python -m pilote.detourage photo.jpg masque.png
"""
import subprocess
import sys

from . import config

MODELE = config.DATA / "modeles" / "isnet-general-use.onnx"
COTE, ATTENTE = 1024, 180


class ErreurDetourage(Exception):
    pass


def detourer(photo, masque):
    """Écrit dans `masque` une image en gris : blanc = vêtement, noir = fond."""
    try:
        r = subprocess.run([sys.executable, "-m", "pilote.detourage", str(photo), str(masque)], cwd=str(config.DOSSIER),
                           capture_output=True, text=True, timeout=ATTENTE)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ErreurDetourage(type(e).__name__) from None
    if r.returncode:
        raise ErreurDetourage((r.stderr.strip().split("\n") or ["?"])[-1][:200])


def _calculer(photo, masque):
    import numpy as np                                    # installés seulement sur le serveur
    import onnxruntime as ort
    from PIL import Image
    image = Image.open(photo).convert("RGB")
    x = np.asarray(image.resize((COTE, COTE), Image.LANCZOS), dtype=np.float32)
    x = (x / max(float(x.max()), 1e-6) - 0.5).transpose(2, 0, 1)[None]
    reglages = ort.SessionOptions()
    reglages.intra_op_num_threads = 2
    modele = ort.InferenceSession(str(MODELE), reglages, providers=["CPUExecutionProvider"])
    y = modele.run(None, {modele.get_inputs()[0].name: x})[0][0, 0]
    y = (y - y.min()) / max(float(y.max() - y.min()), 1e-6)
    Image.fromarray((y * 255).astype("uint8")).resize(image.size, Image.LANCZOS).save(masque)


if __name__ == "__main__":
    _calculer(sys.argv[1], sys.argv[2])
