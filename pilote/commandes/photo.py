"""Les vraies photos (règle P10) : une photo avec la légende « photo <article> », ou « photo <article> efface »."""
import json

from . import Commande
from .. import base, stock, vraies_photos
from ..telegram import ErreurTelegram

AIDE = "Mets une légende à la photo : « photo 1475 » (les 4 chiffres que donne « stock »). Je n'ai rien gardé."


def lire(texte):
    """« photo 1475 » → « 1475 », sinon None."""
    mots = texte.split()
    return " ".join(mots[1:]) if len(mots) > 1 and mots[0].casefold() == "photo" else None


class PhotoRecue(Commande):
    """Avant tout le reste : une photo n'est jamais une correction ni une question."""
    priorite = 5

    def reconnait(self, m):
        return () if m.photo else None

    def texte(self, m):
        cle = "album_%s" % m.chat_id
        ref = lire(m.texte)
        if m.album and not m.texte:                        # la suite d'un album : seule la 1re photo porte la légende
            album, _, connue = (base.lire(cle) or "").partition("|")
            ref = json.loads(connue) if album == str(m.album) else None
        if not ref:
            return AIDE
        try:
            f = stock.trouver(ref)
            if m.album:
                base.ecrire(cle, "%s|%s" % (m.album, json.dumps(ref)))
            n = vraies_photos.ajouter(f["compte"], f["id"], m.pilote.tg.telecharger(m.photo))
        except ErreurTelegram:
            return "❌ Je n'ai pas réussi à récupérer la photo. Renvoie-la."
        except ValueError as e:
            return "❌ Photo pas gardée : %s." % e
        return "📸 %s : %d vraie%s photo%s." % ((f["titre"] or "?", n) + ("s" if n > 1 else "",) * 2)


class PhotosEffacer(Commande):
    priorite = 40

    def reconnait(self, m):
        ref = lire(m.texte)
        return (ref[:-len("efface")].strip(),) if ref and ref.casefold().endswith(" efface") else None

    def texte(self, m, ref):
        try:
            f = stock.trouver(ref)
        except ValueError as e:
            return "❌ Rien effacé : %s." % e
        return "🗑️ %s : %d photo(s) effacée(s)." % (f["titre"] or "?", vraies_photos.effacer(f["compte"], f["id"]))
