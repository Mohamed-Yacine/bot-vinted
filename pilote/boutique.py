"""Ventes, expéditions, annonces et comptes. Les montants sont en centimes.

Ce sont les portes d'entrée pour la future liaison avec Vinted : elles rangent l'information ET préviennent.
"""
import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import alertes, base, config

DANGER = 24 * 3600   # on prévient quand il reste moins de 24 h


def euros(c):
    return "?" if c is None else ("%s%d,%02d €" % ("-" if c < 0 else "", abs(c) // 100, abs(c) % 100))


def jour(t, forme="%d/%m à %Hh%M"):
    return datetime.fromtimestamp(t, ZoneInfo(config.FUSEAU)).strftime(forme) if t else "?"


def net(v):
    return v["prix"] - v["frais"]


def marge(v):
    return None if v["cout"] is None else net(v) - v["cout"]


def _essai(essai):
    return "🧪 ESSAI, rien de réel\n" if essai else ""


def vente(numero):
    with base.connexion() as c:
        return c.execute("SELECT * FROM ventes WHERE id=?", (numero,)).fetchone()


def enregistrer_vente(numero, compte, titre, prix, **infos):
    """infos : annonce, taille, photo, acheteuse, frais, cout, fournisseur, point_depot, date_limite, vendu_le, essai"""
    permis = {"annonce", "taille", "photo", "acheteuse", "frais", "cout", "fournisseur", "point_depot", "date_limite", "vendu_le", "essai"}
    if set(infos) - permis:
        raise ValueError("informations inconnues : %s" % sorted(set(infos) - permis))
    infos.setdefault("vendu_le", time.time())
    champs = dict(id=numero, compte=compte, titre=titre, prix=prix, **infos)
    with base.connexion() as c:
        nouvelle = c.execute("INSERT OR IGNORE INTO ventes(%s) VALUES(%s)" % (",".join(champs), ",".join("?" * len(champs))),
                             list(champs.values())).rowcount == 1
    v = vente(numero)
    texte = "%s%s%s\nPrix payé : %s\nCompte : %s\nMarge : %s\nFournisseur : %s" % (
        _essai(v["essai"]), v["titre"], " (taille %s)" % v["taille"] if v["taille"] else "", euros(v["prix"]), v["compte"],
        euros(marge(v)) if v["cout"] is not None else "inconnue (prix d'achat manquant)", v["fournisseur"] or "non renseigné")
    alertes.signaler("vente", texte, cle=numero, photo=v["photo"], essai=bool(v["essai"]))
    return nouvelle


def bordereau_pret(numero, fichier):
    with base.connexion() as c:
        c.execute("UPDATE ventes SET bordereau=? WHERE id=?", (str(fichier), numero))
    v = vente(numero)
    return alertes.signaler("bordereau", "%s%s\nÀ déposer : %s\nAvant le : %s" % (
        _essai(v["essai"]), v["titre"], v["point_depot"] or "?", jour(v["date_limite"])), cle=numero)


def colis_arrive(numero):
    with base.connexion() as c:
        c.execute("UPDATE ventes SET colis_le=COALESCE(colis_le,?) WHERE id=?", (time.time(), numero))
    v = vente(numero)
    verifier_envois()
    return alertes.signaler("colis", "%s%s\nÀ envoyer avant le %s" % (_essai(v["essai"]), v["titre"], jour(v["date_limite"])), cle=numero)


def marquer_envoye(numero):
    with base.connexion() as c:
        c.execute("UPDATE ventes SET envoye_le=COALESCE(envoye_le,?) WHERE id=?", (time.time(), numero))
    alertes.regler("envoi:" + numero)


def verifier_envois():
    """Prévient quand la date limite approche et que le colis n'est pas là."""
    for v in expeditions(essai=None):
        if v["date_limite"] and not v["colis_le"] and v["date_limite"] - time.time() < DANGER:
            alertes.signaler("envoi", "%s%s\nDate limite : %s\nLe colis du fournisseur n'est pas encore là." % (
                _essai(v["essai"]), v["titre"], jour(v["date_limite"])), cle="envoi:" + v["id"], essai=bool(v["essai"]))
        else:
            alertes.regler("envoi:" + v["id"])


def marquer_arrete(nom, raison, essai=False):
    """L'arrêt lui-même, immédiat, sans message."""
    with base.connexion() as c:
        c.execute("INSERT INTO comptes(nom,arrete,essai) VALUES(?,?,?) ON CONFLICT(nom) DO UPDATE SET arrete=excluded.arrete",
                  (nom, raison, int(essai)))


def arreter_compte(nom, raison, essai=False, photo=None, ou=""):
    """Compte déconnecté ou captcha : on s'arrête sur ce compte, on ne contourne jamais."""
    marquer_arrete(nom, raison, essai)
    return alertes.signaler("compte", "%sCompte %s : %s.\nLe bot s'arrête sur ce compte. C'est à toi de le débloquer%s.\n"
                            "Quand c'est fait, écris-moi « compte ok »." % (_essai(essai), nom, raison, " : " + ou if ou else ""),
                            cle="compte:" + nom, essai=essai, photo=photo)


def debloque_le(nom):
    """L'heure du dernier déblocage : les échecs d'avant ne comptent plus."""
    return float(base.lire("debloque_" + nom) or 0)


def compte_reconnecte(nom):
    base.ecrire("debloque_" + nom, str(time.time()))
    with base.connexion() as c:
        c.execute("UPDATE comptes SET arrete=NULL WHERE nom=?", (nom,))
    return alertes.regler("compte:" + nom)


def compte_autorise(nom):
    """À vérifier avant TOUTE action sur un compte."""
    with base.connexion() as c:
        r = c.execute("SELECT arrete FROM comptes WHERE nom=?", (nom,)).fetchone()
    return not (r and r["arrete"])


def consignes(nom, texte, essai=False):
    with base.connexion() as c:
        c.execute("INSERT INTO comptes(nom,consignes,essai) VALUES(?,?,?) ON CONFLICT(nom) DO UPDATE SET consignes=excluded.consignes",
                  (nom, texte, int(essai)))


def annonce_publiee(numero, compte, titre, prix, categorie=None, publiee_le=None, essai=False):
    with base.connexion() as c:
        c.execute("INSERT OR IGNORE INTO annonces(id,compte,titre,categorie,prix,publiee_le,essai) VALUES(?,?,?,?,?,?,?)",
                  (numero, compte, titre, categorie, prix, publiee_le or time.time(), int(essai)))


# --- lectures pour le récap et le tableau de bord (essai=True : seulement les exemples) ---
def _liste(sql, essai, suite, params=()):
    filtre = "1=1" if essai is None else "essai=%d" % int(essai)
    with base.connexion() as c:
        return c.execute(sql + " WHERE " + filtre + " " + suite, params).fetchall()


def ventes(depuis=0, essai=False):
    return _liste("SELECT * FROM ventes", essai, "AND vendu_le>=? ORDER BY vendu_le DESC", (depuis,))


def expeditions(essai=False):
    return _liste("SELECT * FROM ventes", essai, "AND envoye_le IS NULL ORDER BY date_limite IS NULL, date_limite")


def annonces(depuis=0, essai=False):
    return _liste("SELECT * FROM annonces", essai, "AND publiee_le>=? ORDER BY publiee_le", (depuis,))


def comptes(essai=False):
    return _liste("SELECT * FROM comptes", essai, "ORDER BY nom")


def minuit():
    return datetime.now(ZoneInfo(config.FUSEAU)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def total(liste):
    """Chiffre d'affaires, net, marge connue, et nombre de ventes sans prix d'achat."""
    connues = [marge(v) for v in liste if marge(v) is not None]
    return {"ca": sum(v["prix"] for v in liste), "net": sum(net(v) for v in liste), "marge": sum(connues),
            "sans_cout": len(liste) - len(connues), "nombre": len(liste)}


def resume_ventes():
    auj, sem = total(ventes(minuit())), total(ventes(minuit() - timedelta(days=6).total_seconds()))
    lignes = ["💶 Ventes"]
    for nom, t in (("Aujourd'hui", auj), ("7 derniers jours", sem)):
        lignes.append("%s : %d vente(s), %s, marge %s%s" % (nom, t["nombre"], euros(t["ca"]), euros(t["marge"]),
                      " (%d sans prix d'achat)" % t["sans_cout"] if t["sans_cout"] else ""))
    return "\n".join(lignes + ([] if base.lire("vinted_relie") else ["", "Le bot n'est pas encore relié à Vinted : ces chiffres sont donc vides."]))


def noter_studio(photos, cout_centimes, quand=None):
    """Le studio photo note chaque article fabriqué : il apparaît dans le récap du soir."""
    cle = "studio_" + jour(quand or time.time(), "%Y-%m-%d")
    d = json.loads(base.lire(cle, '{"articles": 0, "photos": 0, "cout": 0}'))
    d["articles"] += 1
    d["photos"] += int(photos)
    d["cout"] += int(cout_centimes)
    base.ecrire(cle, json.dumps(d))


def studio_du_jour():
    return json.loads(base.lire("studio_" + jour(time.time(), "%Y-%m-%d"), '{"articles": 0, "photos": 0, "cout": 0}'))


def recap():
    t, pb = total(ventes(minuit())), alertes.problemes_ouverts()
    st = studio_du_jour()
    lignes = ["🌙 Récap du %s" % jour(time.time(), "%d/%m"),
              "Ventes : %d (%s)" % (t["nombre"], euros(t["ca"])),
              "Marge : %s%s" % (euros(t["marge"]), " (%d sans prix d'achat)" % t["sans_cout"] if t["sans_cout"] else ""),
              "Annonces publiées : %d" % len(annonces(minuit())),
              "Studio photo : %d article(s), %d photo(s), coût %s" % (st["articles"], st["photos"], euros(st["cout"])),
              "Problèmes en cours : %s" % (len(pb) or "aucun")]
    lignes += ["• " + p["texte"].split("\n")[0] for p in pb[:6]]
    from . import prix, shein   # importés ici : ils utilisent aussi boutique
    lignes += prix.lignes_recap()
    lignes += shein.lignes_recap()
    return "\n".join(lignes)
