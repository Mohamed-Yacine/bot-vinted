"""La chaîne qui fabrique les fiches : recherche Shein → rédaction → prix → photos (quota du jour, R3) → validation.

RIEN n'est publié sur Vinted ici. Une fiche « prête » attend sa carte de validation (pilote/carte_envoi.py).
"""
import json
import logging
import sys
import threading
import time

from . import alertes, base, boutique, carte_fiche, claude, comptes, config, depot_fiches, depot_prix, memoire_rythme, redaction, \
    seance_photo, shein, visites_shein

journal = logging.getLogger("pilote")
_une_a_la_fois = threading.Lock()


def permises(nom, maintenant=None):
    return memoire_rythme.rythme_de(nom).permises(maintenant or time.time())


def seances_restantes():
    """Règle R3 : séances photo encore permises aujourd'hui (quota Codex), tous comptes confondus."""
    return max(0, config.STUDIO_PAR_JOUR - boutique.studio_du_jour()["articles"])


def besoin(nom, maintenant=None):
    """Publications permises aujourd'hui − déjà publiées − fiches déjà prêtes (ou en attente de réponse)."""
    carte_fiche.suivre_cartes(nom)
    publiees = len([a for a in boutique.annonces(boutique.minuit()) if a["compte"] == nom])
    pretes = len(depot_fiches.fiches(nom, "prete", "doute"))
    return max(0, permises(nom, maintenant) - publiees - pretes)


def mots_suivants(compte):
    """S3 : les mots de la prochaine recherche « cherche » tout seul, à tour de rôle."""
    reglages = comptes.de(compte)
    tour = int(base.lire(reglages.cle_tour) or 0)
    base.ecrire(reglages.cle_tour, str(tour + 1))
    return reglages.mots_du_tour(tour)


def preparer(a, compte):
    """Rédaction (un appel à Claude) + relevé du prix dans la taille cliquée."""
    reglages = comptes.de(compte)
    f = redaction.rediger(a, demander=claude.demander, systeme=reglages.redaction)
    f.update(id=a["produit"], compte=compte, url=a["url"], photos_page=a["photos"], doutes=list(f["doutes"]))
    vecu = reglages.faux_vecu and reglages.faux_vecu.search(f["description"])
    if vecu:                                                       # règle RE5
        f["doutes"].append("la description laisse croire que l'article a été porté (« %s »)" % vecu.group(0))
    if not f.pop("est_cargo"):
        f["doutes"].append(reglages.hors_niche)
    ancien = depot_prix.article(a["produit"], compte)
    if ancien and ancien["achat"] and a["prix"] > ancien["achat"]:
        f["doutes"].append("prix Shein remonté (%s → %s)" % (boutique.euros(ancien["achat"]), boutique.euros(a["prix"])))
    depot_prix.creer(a["produit"], f["titre"], compte)
    depot_prix.releve(a["produit"], a["prix"], config.TAILLE_COMPTE[compte], source="Shein, taille %s cliquée" % a["bouton_taille"],
                compte=compte)
    if config.TAILLE_COMPTE[compte] not in f["taille"]:
        f["doutes"].append("taille bizarre : « %s » au lieu de %s" % (f["taille"], config.TAILLE_COMPTE[compte]))
    if not f["mesures"].strip():
        f["doutes"].append("mesures de la taille introuvables")
    # La fiche d'abord, « vu » ensuite : quoi qu'il arrive après, l'article n'est jamais perdu.
    depot_fiches.enregistrer(dict(f, statut="redigee", doute=None, carte=None, dossier=None))
    shein.marquer_vu(compte, a["produit"], a["photos"][0])
    return f


def _lire_shein(mots, compte, repondre, page):
    """shein.chercher, avec des messages clairs en cas d'arrêt. Renvoie None si la recherche doit s'arrêter,
    False si c'est seulement cette lecture qui a cassé."""
    try:
        return shein.chercher(mots, compte, page=page)
    except shein.Abandon as e:
        if isinstance(e, shein.Verification):
            base.ecrire("shein_requete", json.dumps({"mots": mots, "compte": compte}))
        repondre("⏸️ %s" % e)
    except Exception as e:
        journal.exception("recherche Shein pendant : %s", shein.ETAPE[0])
        repondre("❌ Recherche Shein arrêtée pendant : %s\n%s : %s" % (
            shein.ETAPE[0], type(e).__name__, str(e).strip().split("\n")[0][:300]))
        return False
    return None


def traiter(articles, compte, repondre, a_faire):
    """Rédaction, puis photos et validation tant que le quota photo du jour le permet (règle R3).
    Une panne sur un article ne perd rien et n'arrête pas les autres. Renvoie les séances qui restent."""
    mis_de_cote, pourquoi = 0, "le quota de %d séances photo du jour est atteint" % config.STUDIO_PAR_JOUR
    for a in articles:
        try:
            f = preparer(a, compte)
        except Exception as e:
            journal.exception("rédaction de %s pour %s", a["produit"], compte)
            ecarte = depot_fiches.noter_echec(compte, a["produit"], str(e))
            repondre("❌ %s : %s: %s\n%s" % (a["url"], type(e).__name__, str(e)[:300], "3e échec : article écarté." if ecarte
                                            else "Je réessaie à une prochaine recherche."))
            continue
        if a_faire <= 0:
            f.update(statut="redigee", doute=None, carte=None, dossier=None)
            depot_fiches.enregistrer(f)
            mis_de_cote += 1                    # règle M1 : pas la fiche entière, une ligne à la fin
            continue
        try:
            f, texte, planche = seance_photo.photos_et_validation(f, compte)
        except Exception as e:
            if getattr(e, "arrete_les_photos", False):      # Codex en panne : ce n'est pas la faute de l'article
                a_faire, pourquoi = 0, str(e)
                mis_de_cote += 1
                continue
            journal.exception("photos de %s pour %s", f["id"], compte)
            ecarte = depot_fiches.noter_echec(compte, f["id"], "%s: %s" % (type(e).__name__, e))
            repondre("⚠️ Photos arrêtées pour « %s » (%s: %s).\n%s" % (
                f["titre"], type(e).__name__, str(e)[:300], "3e échec : article écarté." if ecarte else
                "La fiche est gardée, je réessaie à la prochaine recherche."))
            continue
        if f["statut"] == "ecartee":
            repondre("⏭️ Article sauté, rien fabriqué : %s\n%s" % (f["doute"], f["url"]))
            continue
        a_faire -= 1
        if f["statut"] == "prete":
            repondre("✅ Fiche prête : %s\n%s\nSa carte arrive (✅ / ✏️ / ❌), avec tous les champs Vinted. Rien n'est publié."
                     % (f["titre"], comptes.etiquette(f)))
        else:
            repondre("⚠️ Fiche avec un doute : carte n°%d envoyée.\n%s" % (f["carte"], f["doute"]))
    if mis_de_cote:
        repondre("🗂️ %d article(s) mis de côté pour demain : %s." % (mis_de_cote, pourquoi) if a_faire <= 0 and "quota" in pourquoi
                 else "🗂️ %d article(s) mis de côté, repris à la prochaine recherche : %s." % (mis_de_cote, pourquoi))
    return a_faire


def chercher(mots, compte, repondre, page=None, maintenant=None):
    """repondre(texte, photo=None) : réponse Telegram à la personne qui a lancé la recherche.

    D'abord on FINIT les fiches déjà rédigées qui attendent leurs photos (prix relu sur Shein, moins de 24 h),
    puis on cherche de nouveaux articles."""
    if compte not in config.TAILLE_COMPTE:                      # règle MC2
        return repondre("❌ Rien lancé : je ne connais pas le compte « %s »." % compte)
    if not _une_a_la_fois.acquire(blocking=False):
        return repondre("Une recherche Shein est déjà en cours, je la termine d'abord.")
    try:
        alertes.regler("shein-verification")    # vieille alerte d'une recherche finie : plus d'actualité
        maintenant = maintenant or time.time()
        ok, quand, raison = visites_shein.feu_vert(maintenant)
        if not ok:
            base.ecrire("shein_requete", json.dumps({"mots": mots, "compte": compte}))
            base.ecrire("shein_a_reprendre", str(quand))
            return repondre("⏰ %s : je lancerai « %s » %s à %s, tout seul." % (
                raison, mots, "demain" if boutique.jour(quand, "%d") != boutique.jour(maintenant, "%d") else "aujourd'hui",
                boutique.jour(quand, "%H:%M")))
        visites_shein.noter_recherche(maintenant)
        a_faire = seances_restantes()           # règle R2 : la rampe ne limite plus les photos
        repondre("🔎 Je cherche « %s » sur Shein pour %s (taille %s). Séances photo encore possibles aujourd'hui : %d."
                 % (mots, compte, config.TAILLE_COMPTE[compte], a_faire))
        for attente in depot_fiches.fiches(compte, "redigee"):
            if a_faire <= 0:
                break
            repondre("📸 D'abord, je finis la fiche déjà rédigée : %s" % attente["titre"])
            articles = _lire_shein(attente["url"], compte, repondre, page)
            if articles is None:
                return
            if articles is False:                 # cette page-là a cassé : on n'arrête pas la recherche pour autant
                depot_fiches.noter_echec(compte, attente["id"], "page Shein illisible")
                continue
            if not articles:
                depot_fiches.changer(compte, attente["id"], statut="ecartee",
                                     doute="plus disponible en taille %s sur Shein" % config.TAILLE_COMPTE[compte])
                repondre("⏭️ Plus disponible en taille %s, fiche abandonnée." % config.TAILLE_COMPTE[compte])
                continue
            a_faire = traiter(articles, compte, repondre, a_faire)
        articles = _lire_shein(mots, compte, repondre, page)
        if articles is None or articles is False:
            return
        if not articles:
            repondre("Rien de nouveau trouvé dans la taille %s (ou tout est déjà sur le compte). "
                     "Le détail est dans « tus »." % config.TAILLE_COMPTE[compte])
        else:
            a_faire = traiter(articles, compte, repondre, a_faire)
        manque = besoin(compte)
        cle = "manque_%s_%s" % (compte, boutique.jour(time.time(), "%Y-%m-%d"))
        if manque > 0 and not base.lire(cle):
            base.ecrire(cle, "oui")
            repondre("🪫 Il manque encore %d article(s) pour %s aujourd'hui : relance une recherche." % (manque, compte))
    finally:
        # Une recherche est finie : plus aucune vérification n'est attendue. On ferme l'alerte si elle était restée
        # ouverte (ex. : recherche arrêtée pendant l'attente), pour que « statut » ne la montre plus en cours.
        alertes.regler("shein-verification")
        _une_a_la_fois.release()


def a_reprendre(maintenant=None):
    """Après une vérification non passée : la recherche est relancée 2 h plus tard."""
    quand = float(base.lire("shein_a_reprendre", "0") or 0)
    requete = base.lire("shein_requete")
    if not quand or not requete or (maintenant or time.time()) < quand:
        return None
    base.ecrire("shein_a_reprendre", "")
    base.ecrire("shein_requete", "")
    return json.loads(requete)


if __name__ == "__main__":
    # python -m pilote.chaine refaire <compte> <article>…   (photo portée seulement)
    # python -m pilote.chaine regles <compte>               (remet les annonces prêtes aux règles d'écriture)
    from . import vinted
    if sys.argv[1] == "refaire":
        for _ident in sys.argv[3:]:
            print(_ident, seance_photo.refaire_photo(sys.argv[2], _ident, vinted._telegram_vers_yacine()), flush=True)
    elif sys.argv[1] == "regles":
        for _f in depot_fiches.fiches(sys.argv[2], "prete", "doute"):
            _p = redaction.mettre_aux_regles(dict(_f, doutes=[]), demander=claude.demander)
            depot_fiches.changer(sys.argv[2], _f["id"], titre=_p["titre"], description=_p["description"])
            print("==", _f["id"], _p["doutes"], "\n" + _p["titre"] + "\n" + _p["description"], flush=True)
