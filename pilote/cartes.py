"""Les cartes à valider.

Pour demander un accord depuis n'importe quel programme du bot :
    from pilote import cartes
    numero = cartes.creer("fiche", "Texte de l'annonce", photo="images/pull.png")
    ...
    cartes.lire(numero)["statut"]  ->  'valide', 'refuse', 'corrige' (voir la carte dont parent = numero)...

Statuts : a_envoyer, en_attente, en_correction, valide, refuse, corrige, erreur.
"""
import argparse
import time
from pathlib import Path

from . import base, config

TEXTE_MAX = 3500


def creer(type_, texte, photo=None, pour=None, parent=None):
    if type_ not in config.TYPES:
        raise ValueError("type inconnu : %s" % type_)
    texte = texte.strip()
    if not texte or len(texte) > TEXTE_MAX:
        raise ValueError("le texte doit faire entre 1 et %d caractères" % TEXTE_MAX)
    pour = pour or config.TYPES[type_][1]
    if pour not in config.MEMBRES:
        raise ValueError("personne inconnue : %s" % pour)
    if photo:
        photo = str(Path(photo).expanduser().resolve())
        if not Path(photo).is_file():
            raise ValueError("photo introuvable : %s" % photo)
    with base.connexion() as c:
        return c.execute("INSERT INTO cartes(type,texte,photo,pour,parent,cree_le) VALUES(?,?,?,?,?,?)",
                         (type_, texte, photo, pour, parent, time.time())).lastrowid


def lire(numero):
    with base.connexion() as c:
        return c.execute("SELECT * FROM cartes WHERE id=?", (numero,)).fetchone()


def suivante(numero):
    """La version corrigée d'une carte (✏️), ou None."""
    with base.connexion() as c:
        return c.execute("SELECT * FROM cartes WHERE parent=? ORDER BY id DESC LIMIT 1", (numero,)).fetchone()


def par_statut(*statuts):
    with base.connexion() as c:
        return c.execute("SELECT * FROM cartes WHERE statut IN (%s) ORDER BY id" % ",".join("?" * len(statuts)), statuts).fetchall()


def changer(numero, avant, apres, **champs):
    """Change le statut seulement s'il vaut encore `avant` : un deuxième clic ne fait donc rien."""
    noms = ["statut"] + list(champs)
    with base.connexion() as c:
        return c.execute("UPDATE cartes SET %s WHERE id=? AND statut=?" % ",".join(n + "=?" for n in noms),
                         [apres] + list(champs.values()) + [numero, avant]).rowcount == 1


def commencer_correction(numero, nom):
    with base.connexion() as c:
        if c.execute("UPDATE cartes SET statut='en_correction' WHERE id=? AND statut='en_attente'", (numero,)).rowcount != 1:
            return False
        c.execute("UPDATE membres SET correction=? WHERE nom=?", (numero, nom))
        return True


def finir_correction(nom):
    with base.connexion() as c:
        c.execute("UPDATE membres SET correction=NULL WHERE nom=?", (nom,))


def remplacer(numero, correction, nouveau_texte, nom):
    """La carte corrigée laisse la place à une nouvelle version, dans la même opération."""
    nouveau_texte = nouveau_texte.strip()
    if not nouveau_texte or len(nouveau_texte) > TEXTE_MAX:
        raise ValueError("nouvelle version vide ou trop longue")
    with base.connexion() as c:
        v = c.execute("SELECT * FROM cartes WHERE id=? AND statut='en_correction'", (numero,)).fetchone()
        if not v:
            return None
        c.execute("UPDATE cartes SET statut='corrige',correction=?,decide_par=?,decide_le=? WHERE id=?",
                  (correction, nom, time.time(), numero))
        return c.execute("INSERT INTO cartes(type,texte,photo,pour,parent,cree_le) VALUES(?,?,?,?,?,?)",
                         (v["type"], nouveau_texte, v["photo"], v["pour"], numero, time.time())).lastrowid


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Envoie une carte à valider sur Telegram.")
    p.add_argument("type", choices=sorted(config.TYPES))
    p.add_argument("texte")
    p.add_argument("--photo")
    p.add_argument("--pour", choices=sorted(config.MEMBRES))
    a = p.parse_args()
    print("Carte n°%d créée." % creer(a.type, a.texte, a.photo, a.pour))
