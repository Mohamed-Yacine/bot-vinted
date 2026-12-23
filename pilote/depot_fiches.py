"""Les fiches enregistrées et leur dossier : le seul fichier qui écrit la table `fiches` (avec publieur, au moment du clic).

Une fiche = un article sur UN compte (règle MC1). Elle ne décide de rien : ni du texte, ni du prix, ni de la suite.
"""
import time

from . import base, config, shein

CHAMPS = ("id", "compte", "url", "titre", "type", "taille", "couleur", "matiere", "description", "mesures", "dossier", "statut",
          "doute", "carte")


def fiches(nom, *statuts):
    with base.connexion() as c:
        return c.execute("SELECT * FROM fiches WHERE compte=? AND statut IN (%s) ORDER BY cree_le"
                         % ",".join("?" * len(statuts)), (nom,) + statuts).fetchall()


def lire(compte, ident):
    with base.connexion() as c:
        return c.execute("SELECT * FROM fiches WHERE compte=? AND id=?", (compte, ident)).fetchone()


def enregistrer(f):
    """Crée ou remplace la fiche entière. Un champ absent est vidé : pour n'en changer que quelques-uns, voir changer()."""
    with base.connexion() as c:
        c.execute("INSERT OR REPLACE INTO fiches(%s,cree_le) VALUES(%s,?)" % (",".join(CHAMPS), ",".join("?" * len(CHAMPS))),
                  [f.get(k) for k in CHAMPS] + [time.time()])


def changer(compte, ident, **valeurs):
    """Change seulement ces champs, de CETTE fiche sur CE compte."""
    inconnus = set(valeurs) - set(CHAMPS)
    if inconnus or not valeurs:
        raise ValueError("champs de fiche inconnus : %s" % sorted(inconnus))
    with base.connexion() as c:
        c.execute("UPDATE fiches SET %s WHERE id=? AND compte=?" % ",".join(n + "=?" for n in valeurs),
                  list(valeurs.values()) + [ident, compte])


def dossier_article(compte, produit):
    d = config.DATA / "comptes" / compte / "articles" / produit
    d.mkdir(parents=True, exist_ok=True)
    return d


def noter_echec(compte, produit, raison):
    """Une panne sur cet article : il est repris plus tard, puis écarté après config.ECHECS_MAX. Vrai s'il est écarté."""
    cle = "echecs_%s_%s" % (compte, produit)
    n = int(base.lire(cle) or 0) + 1
    base.ecrire(cle, str(n))
    if n < config.ECHECS_MAX:
        return False
    shein.marquer_vu(compte, produit, None)
    with base.connexion() as c:
        c.execute("UPDATE fiches SET statut='ecartee', doute=? WHERE id=? AND compte=? AND statut='redigee'",
                  ("%d échecs : %s" % (n, raison[:300]), produit, compte))
    return True
