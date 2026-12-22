"""Les commandes Telegram (bloc A, 22/12/2026) : une commande = un fichier + une classe.

Ajouter une commande = poser un fichier dans ce dossier, et rien d'autre : le registre la trouve toute seule, « aide »
la liste, et le pilote l'appelle. Le pilote ne connaît aucune commande par son nom.

L'ORDRE DE PASSAGE est une règle, pas un hasard (`priorite`, petit = regardé en premier) :
   5  une photo : c'est une vraie photo d'article (P10)
  10  un mot-clé seul (statut, pause, publication…)
  20  une réponse attendue : « ok » d'une vérification Shein, « compte ok », « en ligne 1475 »
  23  « publication off » : coupe tout, donc AVANT une correction ✏️ en cours
  30  une correction ✏️ en cours : tout le reste du message lui appartient
  40  les ordres : stock, annonce, prix, cherche
  99  tout le reste : c'est Claude qui répond
"""
import importlib
import pkgutil
import unicodedata

from .. import config


class Message:
    """Un message reçu d'une personne branchée, et de quoi lui répondre."""

    def __init__(self, texte, nom, chat_id, moi=None, pilote=None, photo=None, album=None):
        self.texte, self.nom, self.chat_id, self.moi, self.pilote = texte, nom, chat_id, moi, pilote
        self.photo, self.album = photo, album          # les numéros Telegram de la photo et de son album ; `texte` = la légende

    @property
    def mot(self):
        """Le message entier réduit à un mot-clé : « /Statut » → « statut », « pause café » → « pause café »."""
        m = unicodedata.normalize("NFC", self.texte).strip().casefold()
        return m[1:] if m.startswith("/") else m

    @property
    def mots(self):
        return unicodedata.normalize("NFC", self.texte).strip().split()

    @property
    def admin(self):
        return self.nom == config.ADMIN

    def dire(self, texte, **plus):
        return self.pilote.dire(self.chat_id, texte, **plus)


class Commande:
    """À hériter. Le minimum : `nom` (le mot-clé) et `texte(m)`, ou `reconnait(m)` et `executer(m, quoi)`."""

    nom = ""                 # le mot tapé seul ; "" si la commande n'est pas un mot-clé
    aide = ""                # ce qu'en dit « aide » ; "" = pas listée
    rang = 50                # la place dans la liste de « aide »
    admin = False            # réservée à Yacine
    refus = "Cette commande est réservée à Yacine."
    priorite = 50

    def reconnait(self, m):
        """Ce qu'il faut passer à `executer`, ou None si ce n'est pas cette commande. () = reconnue, sans argument."""
        return () if self.nom and m.mot == self.nom else None

    def executer(self, m, *quoi):
        """Ce que la commande fait. `quoi` = ce que `reconnait` a renvoyé, déplié."""
        return m.dire(self.texte(m, *quoi))

    def texte(self, m, *args):
        raise NotImplementedError


class Registre:
    """Toutes les commandes trouvées dans ce dossier, dans l'ordre où on les regarde."""

    def __init__(self, commandes=None):
        self.commandes = sorted(commandes if commandes is not None else _decouvrir(),
                                key=lambda c: (c.priorite, c.rang, type(c).__name__))

    def traiter(self, m):
        """Fait ce que le message demande. Renvoie ce que la commande a renvoyé."""
        for c in self.commandes:
            quoi = c.reconnait(m)
            if quoi is None:
                continue
            if c.admin and not m.admin:
                return m.dire(c.refus)
            return c.executer(m, *quoi)

    def mot_cle(self, texte):
        """Le nom de la commande si le message ENTIER est son mot-clé, sinon None."""
        m = Message(texte, "", 0)
        return next((c.nom for c in self.commandes if c.nom and c.reconnait(m) is not None), None)

    def par_mot(self, nom):
        return next(c for c in self.commandes if c.nom == nom)

    def liste_aide(self, admin):
        """{mot : explication} pour « aide », dans l'ordre des rangs."""
        return {c.nom: c.aide for c in sorted(self.commandes, key=lambda c: (c.rang, c.nom))
                if c.nom and c.aide and c.admin == admin}


_registre = None


def _decouvrir():
    trouvees = []
    for info in pkgutil.iter_modules(__path__):
        module = importlib.import_module("%s.%s" % (__name__, info.name))
        trouvees += [objet() for objet in vars(module).values()
                     if isinstance(objet, type) and issubclass(objet, Commande) and objet is not Commande
                     and objet.__module__ == module.__name__]
    return trouvees


def registre():
    global _registre
    if _registre is None:
        _registre = Registre()
    return _registre
