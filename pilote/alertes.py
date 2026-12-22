"""Les alertes : l'essentiel seulement, jamais de spam.

À utiliser partout dans le bot :
    alertes.signaler("compte", "Compte Vittoria déconnecté", cle="compte:vittoria")
    alertes.regler("compte:vittoria")          -> un seul « ✅ réglé », si l'alerte avait sonné
    alertes.noter("Je lance la publication")   -> journal seulement (commande « tus »)

Rien n'est envoyé ici : le pilote envoie ce qui a été retenu, par pilote/envoi.py.
"""
import re
import time

from . import base, config


def signature(type_, texte):
    """Deux messages qui ne diffèrent que par les chiffres ont la même signature."""
    texte = re.sub(r"\d+(?:[.,:/\s]\d+)*", "#", texte.casefold())
    return type_ + "|" + " ".join(texte.split())


def _taire(c, texte, raison):
    c.execute("INSERT INTO tus(texte,raison,le) VALUES(?,?,?)", (texte[:500], raison, time.time()))
    c.execute("DELETE FROM tus WHERE id NOT IN (SELECT id FROM tus ORDER BY id DESC LIMIT 1000)")


def noter(texte, raison="information"):
    with base.connexion() as c:
        _taire(c, texte, raison)


def tus(n=15, depuis=24 * 3600):
    with base.connexion() as c:
        return c.execute("SELECT * FROM tus WHERE le>? ORDER BY id DESC LIMIT ?", (time.time() - depuis, n)).fetchall()


def _repete(c, sign):
    return c.execute("SELECT 1 FROM alertes WHERE signature=? AND le>? LIMIT 1", (sign, time.time() - config.SILENCE)).fetchone()


def signaler(type_, texte, cle=None, photo=None, immediat=False, essai=False):
    """Renvoie True si l'alerte va sonner, False si elle est gardée dans le journal.

    cle : identifiant stable. Pour un événement (vente, bordereau, colis), le numéro de la vente : deux ventes
    différentes sonnent toutes les deux, la même vente jamais deux fois. Pour un problème : ce qui est en panne.
    """
    regle = config.ALERTES.get(type_)
    if not regle:
        noter(texte, "type non essentiel : %s" % type_)
        return False
    texte, sign = texte.strip()[:3000], signature(type_, texte)
    maintenant = time.time()
    with base.connexion(reserver=True) as c:
        probleme = None
        if regle["nature"] == "probleme":
            cle = cle or sign
            p = c.execute("SELECT * FROM problemes WHERE cle=? AND regle_le IS NULL", (cle,)).fetchone()
            if p:
                c.execute("UPDATE problemes SET passages=passages+1, texte=? WHERE id=?", (texte, p["id"]))
                probleme, passages = p["id"], p["passages"] + 1
                if p["annonce"]:
                    _taire(c, texte, "problème déjà annoncé")
                    return False
            else:
                probleme, passages = c.execute("INSERT INTO problemes(cle,type,texte,ouvert_le,essai) VALUES(?,?,?,?,?)",
                                               (cle, type_, texte, maintenant, int(essai))).lastrowid, 1
            if type_ == "panne" and passages < 2 and not immediat:
                _taire(c, texte, "échec isolé, j'attends de voir s'il se répète")
                return False
            # « repetable » : chaque NOUVEAU problème de ce type sonne, même si le précédent, identique, date de
            # moins de 30 min (ex. : une 2e vérification Shein 5 min après la 1re). Un même problème ouvert, lui,
            # ne sonne toujours qu'une fois (voir plus haut).
            if not regle.get("repetable") and _repete(c, sign):
                _taire(c, texte, "message identique il y a moins de 30 minutes")
                return False
            c.execute("UPDATE problemes SET annonce=1 WHERE id=?", (probleme,))
        elif cle:
            if c.execute("SELECT 1 FROM alertes WHERE type=? AND cle=?", (type_, cle)).fetchone():
                _taire(c, texte, "déjà annoncé")
                return False
        elif _repete(c, sign):
            _taire(c, texte, "message identique il y a moins de 30 minutes")
            return False
        c.execute("INSERT INTO alertes(type,cle,signature,texte,photo,probleme,le) VALUES(?,?,?,?,?,?,?)",
                  (type_, cle, sign, texte, photo, probleme, maintenant))
        return True


def regler(cle):
    """Le problème est résolu. Ne sonne que si l'alerte avait sonné."""
    with base.connexion(reserver=True) as c:
        p = c.execute("SELECT * FROM problemes WHERE cle=? AND regle_le IS NULL", (cle,)).fetchone()
        if not p:
            return False
        c.execute("UPDATE problemes SET regle_le=? WHERE id=?", (time.time(), p["id"]))
        envoyee = c.execute("SELECT 1 FROM alertes a JOIN alertes_envois e ON e.alerte=a.id "
                            "WHERE a.probleme=? AND e.message_id IS NOT NULL", (p["id"],)).fetchone()
        c.execute("UPDATE alertes SET statut='annulee' WHERE probleme=? AND statut='a_envoyer'", (p["id"],))
        if not envoyee:
            _taire(c, p["texte"], "réglé tout seul")
            return False
        texte = "✅ Réglé : " + p["texte"].split("\n")[0]
        c.execute("INSERT INTO alertes(type,signature,texte,probleme,le) VALUES('regle',?,?,?,?)",
                  (signature("regle", texte), texte, p["id"], time.time()))
        return True


def relancer_les_oublies():
    """Une panne isolée jamais réglée, ou un problème tu par la règle des 30 minutes, finit par sonner."""
    limite = time.time()
    with base.connexion() as c:
        lignes = c.execute("SELECT * FROM problemes WHERE regle_le IS NULL AND annonce=0 AND ouvert_le<?",
                           (limite - config.PATIENCE_PANNE,)).fetchall()
    for p in lignes:
        with base.connexion() as c:
            if _repete(c, signature(p["type"], p["texte"])):
                continue
        signaler(p["type"], p["texte"], cle=p["cle"], immediat=True)


def problemes_ouverts(essai=False):
    """Les problèmes réels ; essai=None renvoie aussi les simulations."""
    with base.connexion() as c:
        return c.execute("SELECT * FROM problemes WHERE regle_le IS NULL AND (annonce=1 OR type!='panne') "
                         + ("" if essai is None else "AND essai=%d " % int(essai)) + "ORDER BY id").fetchall()


def probleme(numero):
    with base.connexion() as c:
        return c.execute("SELECT * FROM problemes WHERE id=?", (numero,)).fetchone()
