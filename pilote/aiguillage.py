"""Comprendre un message : chaque règle vit dans la commande qui s'en sert (pilote/commandes/, bloc A du 22/12/2026).

Ce fichier ne garde que les anciennes portes d'entrée, pour ne rien casser de ce qui les appelait.
Une nouvelle commande ne s'ajoute PAS ici : elle s'ajoute dans pilote/commandes/.
"""
from .commandes import registre
from .commandes import annonce, cherche, compte_ok, en_ligne, prix_ordre, publication, stock, verification_ok


def commande(texte):
    """Le nom de la commande si le message ENTIER est son mot-clé, sinon None."""
    return registre().mot_cle(texte)


def ordre_prix(texte):
    return prix_ordre.lire(texte)


def ordre_stock(texte):
    return stock.lire(texte)


def ordre_publication(texte):
    return publication.lire(texte)


def ordre_annonce(texte):
    r = annonce.lire(texte)
    return r[0] if r else None


def ordre_en_ligne(texte):
    return en_ligne.lire(texte)


def ordre_cherche(texte, comptes):
    return cherche.lire(texte, comptes)


def est_ok(texte):
    return verification_ok.est_ok(texte)


def est_compte_ok(texte):
    return compte_ok.est_compte_ok(texte)


def __getattr__(nom):
    """COMMANDES et COMMANDES_ADMIN : construites à partir des commandes elles-mêmes."""
    if nom in ("COMMANDES", "COMMANDES_ADMIN"):
        return registre().liste_aide(admin=nom.endswith("ADMIN"))
    raise AttributeError(nom)
