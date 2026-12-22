"""La chaîne qui fabrique les fiches : recherche Shein → rédaction → prix → photos (quota du jour, R3) → validation.

RIEN n'est publié sur Vinted ici. Une fiche « prête » attend sa carte de validation (pilote/carte_envoi.py).
"""
import json
import re
import sys
import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import alertes, base, boutique, cartes, claude, comptes, config, prix, redaction, shein

_une_a_la_fois = threading.Lock()


# --- la rampe d'un compte ----------------------------------------------------------
def en_doute(nom):
    """Les heures des clics dont on ne sait pas encore s'ils ont donné une annonce : ils comptent comme une annonce."""
    with base.connexion() as c:
        return [l["le"] for l in c.execute("SELECT le FROM publications WHERE compte=? AND etat IN ('clic','incertain')", (nom,))]


def jour_du_compte(nom, maintenant=None):
    """Le jour de la rampe : 1 + le nombre de jours AVANT aujourd'hui où ce compte a vraiment publié (Yacine, 22/12/2026).
    DEBUT_COMPTES : seulement pour un compte déjà ancien, qui publiait avant le bot (compté en jours du calendrier)."""
    aujourd = datetime.fromtimestamp(maintenant or time.time(), ZoneInfo(config.FUSEAU)).date()
    if config.DEBUT_COMPTES.get(nom):
        return (aujourd - date.fromisoformat(config.DEBUT_COMPTES[nom])).days + 1
    jours = {boutique.jour(a["publiee_le"], "%Y-%m-%d") for a in boutique.annonces() if a["compte"] == nom}
    jours |= {boutique.jour(t, "%Y-%m-%d") for t in en_doute(nom)}
    return 1 + len([j for j in jours if j < aujourd.isoformat()])


def permises(nom, maintenant=None):
    j = jour_du_compte(nom, maintenant)
    return config.RAMPE[j - 1] if j <= len(config.RAMPE) else config.RAMPE_ENSUITE


def fiches(nom, *statuts):
    with base.connexion() as c:
        return c.execute("SELECT * FROM fiches WHERE compte=? AND statut IN (%s) ORDER BY cree_le"
                         % ",".join("?" * len(statuts)), (nom,) + statuts).fetchall()


def carte_doute(f, texte, photo=None):
    """La carte d'une fiche en doute. Le DOUTE est raccourci s'il est long, jamais l'annonce ; sur une seule ligne."""
    entete = "⚠️ Doute : %s\n\n" % " ".join((f["doute"] or "?").split())[:1000]
    return cartes.creer("fiche", (entete + texte)[:cartes.TEXTE_MAX], photo=photo)


CARTE = re.compile(r"(?:⚠️ Doute : [^\n]*\n\n)?(?:🔖 [^\n]*\n\n)?(?P<titre>[^\n]+)\n\n(?P<description>.*?)\n\nTaille : (?P<taille>[^·\n]+?) · "
                   r"Couleur : (?P<couleur>[^·\n]+?) · Matière : (?P<matiere>[^·\n]+?) · Marque", re.S)


def reporter_correction(f, carte):
    """✏️ validée : le texte corrigé de la carte devient celui de la fiche, prix compris.
    Si quelque chose ne passe pas (illisible, prix sous le plancher, mot interdit), une nouvelle carte dit pourquoi."""
    f, souci = dict(f), None
    m = CARTE.match(carte["texte"])
    if not m:
        souci = "je n'ai pas pu relire ta correction, l'annonce n'a pas changé"
    else:
        f.update({k: v.strip() for k, v in m.groupdict().items()})
        interdits = redaction.phrases_interdites(f["titre"] + "\n" + f["description"])
        if interdits:
            souci = "mots interdits dans ta correction : %s" % ", ".join(sorted(set(interdits)))
        a, p = prix.article(f["id"], f["compte"]), re.search(r"Prix affiché (\d+)(?:[.,](\d{2}))?", carte["texte"])
        voulu = int(p.group(1)) * 100 + int(p.group(2) or 0) if p else None
        if a and voulu and voulu != a["prix"]:
            try:
                prix.fixer_a_la_main(f["id"], voulu, f["compte"])
            except prix.PrixInterdit as e:
                souci = "prix non changé : %s" % e
    f.update(statut="doute" if souci else "prete", doute=souci, carte=None if not souci else f["carte"])
    if souci:
        f["carte"] = carte_doute(f, texte_fiche(f), photo=carte["photo"])
    with base.connexion() as c:
        c.execute("UPDATE fiches SET titre=?,description=?,taille=?,couleur=?,matiere=?,statut=?,doute=?,carte=? "
                  "WHERE id=? AND compte=?", [f[k] for k in ("titre", "description", "taille", "couleur", "matiere", "statut",
                                                             "doute", "carte", "id", "compte")])


def suivre_cartes(nom):
    """Une fiche « doute » suit la réponse à sa carte : ✅ → prête, ❌ → refusée (elle libère sa place),
    ✏️ → on suit la version corrigée, dont le texte est reporté dans la fiche une fois validée."""
    for f in fiches(nom, "doute"):
        carte = cartes.lire(f["carte"]) if f["carte"] else None
        while carte and carte["statut"] == "corrige":
            carte = cartes.suivante(carte["id"])
        if not carte:
            continue
        if carte["statut"] == "valide" and carte["id"] != f["carte"]:
            reporter_correction(f, carte)
            continue
        statut = {"valide": "prete", "refuse": "refusee"}.get(carte["statut"])
        if statut:
            with base.connexion() as c:
                c.execute("UPDATE fiches SET statut=? WHERE id=? AND compte=?", (statut, f["id"], nom))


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


def seances_restantes():
    """Règle R3 : séances photo encore permises aujourd'hui (quota Codex), tous comptes confondus."""
    return max(0, config.STUDIO_PAR_JOUR - boutique.studio_du_jour()["articles"])


def besoin(nom, maintenant=None):
    """Publications permises aujourd'hui − déjà publiées − fiches déjà prêtes (ou en attente de réponse)."""
    suivre_cartes(nom)
    publiees = len([a for a in boutique.annonces(boutique.minuit()) if a["compte"] == nom])
    pretes = len(fiches(nom, "prete", "doute"))
    return max(0, permises(nom, maintenant) - publiees - pretes)


# --- rythme de la recherche Shein (règles 4 et 5) -------------------------------------------
def _demain_matin(maintenant):
    d = datetime.fromtimestamp(maintenant, ZoneInfo(config.FUSEAU))
    lendemain = (d + timedelta(days=1)).replace(hour=config.SHEIN_REPRISE_HEURE, minute=0, second=0, microsecond=0)
    return lendemain.timestamp()


def visite_permise(maintenant=None):
    """Les limites communes à TOUTE visite sur Shein (recherche ou contrôle du prix) : trois vérifications arrêtent
    tout jusqu'au lendemain matin, et au plus une visite par heure. Même réponse que feu_vert."""
    maintenant = maintenant or time.time()
    jour = boutique.jour(maintenant, "%Y-%m-%d")
    if int(base.lire("shein_verifs_" + jour) or 0) >= config.SHEIN_VERIFS_MAX:
        return False, _demain_matin(maintenant), "%d vérifications Shein aujourd'hui, je laisse Shein tranquille" \
            % config.SHEIN_VERIFS_MAX
    # Trois vérifications tard hier soir : la pause tient jusqu'à l'heure de reprise, minuit ne l'efface pas.
    d = datetime.fromtimestamp(maintenant, ZoneInfo(config.FUSEAU))
    if d.hour < config.SHEIN_REPRISE_HEURE:
        hier = (d.date() - timedelta(days=1)).isoformat()
        if int(base.lire("shein_verifs_" + hier) or 0) >= config.SHEIN_VERIFS_MAX:
            return False, d.replace(hour=config.SHEIN_REPRISE_HEURE, minute=0, second=0, microsecond=0).timestamp(), \
                "%d vérifications Shein hier, je laisse Shein tranquille" % config.SHEIN_VERIFS_MAX
    derniere = float(base.lire("shein_derniere") or 0)
    if maintenant - derniere < config.SHEIN_ECART:
        return False, derniere + config.SHEIN_ECART, "une seule recherche par heure"
    return True, None, ""


def feu_vert(maintenant=None):
    """(True, None, '') si une recherche peut partir maintenant, sinon (False, quand, raison)."""
    maintenant = maintenant or time.time()
    faites = int(base.lire("shein_recherches_" + boutique.jour(maintenant, "%Y-%m-%d")) or 0)
    ok, quand, raison = visite_permise(maintenant)
    if faites >= config.SHEIN_PAR_JOUR and "aujourd'hui" not in raison:
        return False, _demain_matin(maintenant), "%d recherches déjà faites aujourd'hui" % config.SHEIN_PAR_JOUR
    return ok, quand, raison


def noter_visite(maintenant=None):
    base.ecrire("shein_derniere", str(maintenant or time.time()))


def noter_recherche(maintenant=None):
    maintenant = maintenant or time.time()
    cle = "shein_recherches_" + boutique.jour(maintenant, "%Y-%m-%d")
    base.ecrire(cle, str(int(base.lire(cle) or 0) + 1))
    noter_visite(maintenant)


# --- étapes ---------------------------------------------------------------------------
def dossier_article(compte, produit):
    d = config.DATA / "comptes" / compte / "articles" / produit
    d.mkdir(parents=True, exist_ok=True)
    return d


def enregistrer(f):
    champs = ["id", "compte", "url", "titre", "type", "taille", "couleur", "matiere", "description", "mesures",
              "dossier", "statut", "doute", "carte"]
    with base.connexion() as c:
        c.execute("INSERT OR REPLACE INTO fiches(%s,cree_le) VALUES(%s,?)" % (",".join(champs), ",".join("?" * len(champs))),
                  [f.get(k) for k in champs] + [time.time()])


def preparer(a, compte):
    """Rédaction (un appel à Claude) + relevé du prix dans la taille cliquée."""
    reglages = comptes.de(compte)
    f = redaction.rediger(a, **({"systeme": reglages.redaction} if reglages.redaction else {}))
    f.update(id=a["produit"], compte=compte, url=a["url"], photos_page=a["photos"], doutes=list(f["doutes"]))
    vecu = reglages.faux_vecu and reglages.faux_vecu.search(f["description"])
    if vecu:                                                       # règle RE5
        f["doutes"].append("la description laisse croire que l'article a été porté (« %s »)" % vecu.group(0))
    if not f.pop("est_cargo"):
        f["doutes"].append(reglages.hors_niche)
    ancien = prix.article(a["produit"], compte)
    if ancien and ancien["achat"] and a["prix"] > ancien["achat"]:
        f["doutes"].append("prix Shein remonté (%s → %s)" % (boutique.euros(ancien["achat"]), boutique.euros(a["prix"])))
    prix.creer(a["produit"], f["titre"], compte)
    prix.releve(a["produit"], a["prix"], config.TAILLE_COMPTE[compte], source="Shein, taille %s cliquée" % a["bouton_taille"],
                compte=compte)
    if config.TAILLE_COMPTE[compte] not in f["taille"]:
        f["doutes"].append("taille bizarre : « %s » au lieu de %s" % (f["taille"], config.TAILLE_COMPTE[compte]))
    if not f["mesures"].strip():
        f["doutes"].append("mesures de la taille introuvables")
    # La fiche d'abord, « vu » ensuite : quoi qu'il arrive après, l'article n'est jamais perdu.
    enregistrer(dict(f, statut="redigee", doute=None, carte=None, dossier=None))
    shein.marquer_vu(compte, a["produit"], a["photos"][0])
    return f


ANGLES = {"type": "object", "additionalProperties": False, "required": ["photos"], "properties": {"photos": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
                               "required": ["fichier", "angle", "coloris_vendu"],
                               "properties": {"fichier": {"type": "string"},
                                              "angle": {"enum": ["face", "profil", "dos", "detail", "autre"]},
                                              "coloris_vendu": {"type": "boolean"}}}}}}


def lire_photos(f, dossier, telecharger=None):
    """Verrou a et d : Claude lit les photos du fournisseur et note l'angle VRAIMENT photographié et le coloris."""
    import urllib.request
    brut = dossier / "fournisseur_page"
    brut.mkdir(exist_ok=True)
    noms = {}
    for i, url in enumerate(f["photos_page"][:12], 1):
        fichier = brut / ("%02d.jpg" % i)
        if not fichier.exists():
            if telecharger:
                telecharger(url, fichier)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                fichier.write_bytes(urllib.request.urlopen(req, timeout=60).read())
        noms[fichier.name] = url
    r = claude.regarder(
        "Tu contrôles des photos de produit pour un studio photo. Réponds seulement par le JSON demandé.",
        "Lis chaque image du dossier fournisseur_page avec l'outil Read : %s.\nLe pantalon vendu est : %s, coloris « %s ».\n"
        "Pour chaque image : angle = l'angle du PANTALON vraiment photographié (face, profil, dos, detail = gros plan "
        "d'une poche ou du tissu, autre = pas utilisable). coloris_vendu = vrai seulement si le pantalon visible est "
        "bien dans ce coloris (pas un autre coloris de la même page)." % (", ".join(sorted(noms)), f["titre"], f["couleur"]),
        dossier, ANGLES)
    photos = [{"url": noms[p["fichier"].split("/")[-1]], "angle": p["angle"], "coloris_vendu": True}
              for p in r["photos"] if p["coloris_vendu"] and p["angle"] != "autre" and p["fichier"].split("/")[-1] in noms]
    return photos


CONTROLE_FINAL = {"type": "object", "additionalProperties": False, "required": ["conforme", "couleur_ok", "raison"],
                  "properties": {"conforme": {"type": "boolean"}, "couleur_ok": {"type": "boolean"},
                                 "raison": {"type": "string"}}}


def controle_final(f, dossier, fournisseur, planche):
    """Avant d'accepter : Claude regarde la photo du fournisseur et les photos de l'annonce côte à côte."""
    try:
        return claude.regarder(
            "Tu fais le dernier contrôle d'une annonce avant publication. Réponds seulement par le JSON demandé.",
            "Lis avec Read : A = %s (photo du fournisseur) et B = %s (les photos de l'annonce).\n"
            "Annonce : %s — couleur annoncée « %s ».\nconforme = vrai si le pantalon de B est le même que celui de A "
            "(coupe, poches, détails), sans yeux visibles (la bouche et le menton peuvent l'être) ni texte ou logo. couleur_ok = vrai si la couleur de A, de B "
            "et la couleur annoncée concordent. raison = ce qui cloche (vide si tout va bien)."
            % (fournisseur.relative_to(dossier), planche.relative_to(dossier), f["titre"], f["couleur"]),
            dossier, CONTROLE_FINAL)
    except claude.ErreurClaude:
        return None


def texte_fiche(f, resultat=None):
    lignes = [comptes.etiquette(f), ""] if f.get("id") and f.get("compte") else []
    lignes += [f["titre"], "", f["description"], "",
              "Taille : %s · Couleur : %s · Matière : %s · Marque : %s"
              % (f["taille"], f["couleur"], f["matiere"] or "?", f.get("marque") or config.MARQUE_ANNONCE)]
    try:
        lignes.append(prix.ligne_carte(f["id"], f.get("compte")))
    except prix.PrixInterdit as e:
        lignes.append("💶 " + str(e))
    if resultat:
        lignes.append("📸 %d photo(s) contrôlée(s)%s" % (len(resultat["livrees"]), "".join(
            "\n• non faite : " + n[:200] for n in resultat["non_faites"])))
    if (f.get("mesures") or "").strip():
        lignes.append("📏 Mesures (pour répondre en message, pas dans l'annonce) : " + f["mesures"].strip()[:300])
    if f.get("remarques"):
        lignes.append("ℹ️ " + " · ".join(f["remarques"])[:600])
    return "\n".join(lignes)


def reprendre_studio(dossier):
    """Si la séance photo de cet article est déjà terminée (studio.json), on reprend ses photos contrôlées
    au lieu de tout refaire (et de dépenser le quota Codex une 2e fois)."""
    try:
        r = json.loads((dossier / "studio.json").read_text())
    except (OSError, ValueError):
        return None
    livrees = [dossier / "photos" / ("%s.png" % j["vue"]) for j in r.get("vues", [])
               if j.get("livree") and j["vue"] in ("face", "plat", "plat_dos")]      # l'annonce (règle A1)
    livrees = [p for p in livrees if p.is_file()]
    if not livrees:
        return None
    return {"livrees": livrees, "journal": r["vues"], "non_faites": r.get("non_faites", []),
            "generees": 0, "cout": 0, "minutes": 0, "texte": ""}


def planche_et_controle(f, dossier, livrees, studio_mod):
    """La planche des photos de l'annonce et le dernier contrôle. Renvoie (planche, doutes)."""
    planche = dossier / "planche.jpg"
    studio_mod.planche(livrees, planche)
    fournisseur = sorted((dossier / "fournisseur").glob("*_face.jpg")) or sorted((dossier / "fournisseur").glob("*.jpg"))
    c = controle_final(f, dossier, fournisseur[0], planche)
    if c is None:
        return planche, ["dernier contrôle impossible (Claude n'a pas répondu)"]
    if not c["couleur_ok"]:
        return planche, ["la couleur ne colle pas avec les photos : %s" % c["raison"]]
    if not c["conforme"]:
        return planche, ["photos différentes du fournisseur : %s" % c["raison"]]
    return planche, []


def refaire_photo(compte, ident, repondre, studio_mod=None):
    """Règle RF1 : refait SEULEMENT la photo portée de face. Ratée ou en panne : la fiche repasse en doute."""
    if studio_mod is None:
        sys.path.insert(0, str(config.DOSSIER))
        import studio as studio_mod
    with base.connexion() as c:
        f = dict(c.execute("SELECT * FROM fiches WHERE id=? AND compte=?", (ident, compte)).fetchone())
    if f["statut"] not in ("prete", "doute"):                 # en ligne, à vérifier, refusée… : on n'y touche plus
        repondre("❌ « %s » : photo non refaite, la fiche est « %s »." % (f["titre"], f["statut"]))
        return f["statut"]
    dossier = dossier_article(compte, ident)
    face = dossier / "photos" / "face.png"
    avant = face.read_bytes() if face.is_file() else None
    try:
        r = studio_mod.fabriquer(compte, dossier, config.DATA / "comptes" / compte / "references",
                                 json.loads((dossier / "article.json").read_text()), vues=["face"])
        boutique.noter_studio(len(r["livrees"]), r["cout"])
        doutes = [] if r["livrees"] else ["photo portée refusée : %s" % r["journal"][0]["controle"]]
    except Exception as e:
        if avant and not face.is_file():
            face.write_bytes(avant)
        doutes = ["photo portée à refaire, séance arrêtée (%s: %s)" % (type(e).__name__, e)]
    planche, repris = None, reprendre_studio(dossier)
    if repris:
        planche, soucis = planche_et_controle(f, dossier, repris["livrees"], studio_mod)
        doutes += soucis
    f.update(statut="doute" if doutes else "prete", doute=" ; ".join(doutes) or None, carte=None)
    if doutes:
        f["carte"] = carte_doute(f, texte_fiche(f), photo=str(planche) if planche else None)
    with base.connexion() as c:
        c.execute("UPDATE fiches SET statut=?,doute=?,carte=? WHERE id=? AND compte=?",
                  (f["statut"], f["doute"], f["carte"], ident, compte))
    if doutes:
        repondre("⚠️ Photo portée à revoir pour « %s » : carte n°%d envoyée." % (f["titre"], f["carte"]))
    else:
        repondre("✅ Photo portée refaite et contrôlée (rien n'est publié) :\n\n" + texte_fiche(f), photo=str(planche))
    return f["statut"]


def photos_et_validation(f, compte, studio_mod=None):
    """Séance photo (4 verrous du studio) puis validation : acceptée seule, ou carte avec la raison du doute."""
    if studio_mod is None:
        sys.path.insert(0, str(config.DOSSIER))
        import studio as studio_mod
    dossier = dossier_article(compte, f["id"])
    f["dossier"] = str(dossier)
    refs = config.DATA / "comptes" / compte / "references"
    resultat = None
    try:
        photos = lire_photos(f, dossier)
        if not photos:
            raise studio_mod.Ecarte("aucune photo du fournisseur dans le coloris vendu (verrou d)")
        if not any(p["angle"] == "face" for p in photos) and not reprendre_studio(dossier):
            # Sans vraie photo de face chez le fournisseur, pas d'annonce possible : on saute AVANT le studio.
            f.update(statut="ecartee", doute="pas de vraie photo de face chez le fournisseur (verrou a)", carte=None)
            enregistrer(f)
            return f, texte_fiche(f), None
        art = {"titre": f["titre"], "type": f["type"], "coloris": f["couleur"], "photos": photos,
               "controle": "%s, %s, %s. %s" % (f["titre"], f["couleur"], f["matiere"], (f.get("details") or f["description"])[:600])}
        (dossier / "article.json").write_text(json.dumps(art, ensure_ascii=False, indent=1))
        resultat = reprendre_studio(dossier) or studio_mod.fabriquer(compte, dossier, refs, art)
    except (studio_mod.Ecarte, claude.ErreurClaude) as e:
        f["doutes"].append("photos non faites : %s" % e)
    doutes = list(f["doutes"])
    planche = None
    if resultat:
        if resultat.get("generees", 1):                  # une séance reprise n'a rien coûté : pas comptée
            boutique.noter_studio(len(resultat["livrees"]), resultat["cout"])
        noms = [p.stem for p in resultat["livrees"]]
        if "face" not in noms:
            pourquoi = next((j["controle"] for j in resultat["journal"] if j.get("vue") == "face"), "")
            doutes.append("pas de photo de face contrôlée%s" % (" (%s)" % pourquoi[:200] if pourquoi else ""))
        if any("n'a pas répondu" in j["controle"] for j in resultat["journal"]):
            doutes.append("une photo n'a pas pu être contrôlée")
        if resultat["livrees"]:
            planche, soucis = planche_et_controle(f, dossier, resultat["livrees"], studio_mod)
            doutes += soucis
    elif not any("photos non faites" in d for d in doutes):
        doutes.append("aucune photo")
    texte = texte_fiche(f, resultat)
    if doutes:
        f.update(statut="doute", doute=" ; ".join(doutes))
        f["carte"] = carte_doute(f, texte, photo=str(planche) if planche else None)
    else:
        f.update(statut="prete", doute=None, carte=None)
    enregistrer(f)
    return f, texte, planche


# --- la commande « cherche » ------------------------------------------------------------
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
            ecarte = noter_echec(compte, a["produit"], str(e))
            repondre("❌ %s : %s: %s\n%s" % (a["url"], type(e).__name__, str(e)[:300], "3e échec : article écarté." if ecarte
                                            else "Je réessaie à une prochaine recherche."))
            continue
        if a_faire <= 0:
            f.update(statut="redigee", doute=None, carte=None, dossier=None)
            enregistrer(f)
            mis_de_cote += 1                    # règle M1 : pas la fiche entière, une ligne à la fin
            continue
        try:
            f, texte, planche = photos_et_validation(f, compte)
        except Exception as e:
            if getattr(e, "arrete_les_photos", False):      # Codex en panne : ce n'est pas la faute de l'article
                a_faire, pourquoi = 0, str(e)
                mis_de_cote += 1
                continue
            ecarte = noter_echec(compte, f["id"], "%s: %s" % (type(e).__name__, e))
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
        ok, quand, raison = feu_vert(maintenant)
        if not ok:
            base.ecrire("shein_requete", json.dumps({"mots": mots, "compte": compte}))
            base.ecrire("shein_a_reprendre", str(quand))
            return repondre("⏰ %s : je lancerai « %s » %s à %s, tout seul." % (
                raison, mots, "demain" if boutique.jour(quand, "%d") != boutique.jour(maintenant, "%d") else "aujourd'hui",
                boutique.jour(quand, "%H:%M")))
        noter_recherche(maintenant)
        a_faire = seances_restantes()           # règle R2 : la rampe ne limite plus les photos
        repondre("🔎 Je cherche « %s » sur Shein pour %s (taille %s). Séances photo encore possibles aujourd'hui : %d."
                 % (mots, compte, config.TAILLE_COMPTE[compte], a_faire))
        for attente in fiches(compte, "redigee"):
            if a_faire <= 0:
                break
            repondre("📸 D'abord, je finis la fiche déjà rédigée : %s" % attente["titre"])
            articles = _lire_shein(attente["url"], compte, repondre, page)
            if articles is None:
                return
            if articles is False:                 # cette page-là a cassé : on n'arrête pas la recherche pour autant
                noter_echec(compte, attente["id"], "page Shein illisible")
                continue
            if not articles:
                with base.connexion() as c:
                    c.execute("UPDATE fiches SET statut='ecartee', doute=? WHERE id=? AND compte=?",
                              ("plus disponible en taille %s sur Shein" % config.TAILLE_COMPTE[compte],
                               attente["id"], compte))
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
            print(_ident, refaire_photo(sys.argv[2], _ident, vinted._telegram_vers_yacine()), flush=True)
    elif sys.argv[1] == "regles":
        for _f in fiches(sys.argv[2], "prete", "doute"):
            _p = redaction.mettre_aux_regles(dict(_f, doutes=[]))
            with base.connexion() as _c:
                _c.execute("UPDATE fiches SET titre=?,description=? WHERE id=? AND compte=?",
                           (_p["titre"], _p["description"], _f["id"], sys.argv[2]))
            print("==", _f["id"], _p["doutes"], "\n" + _p["titre"] + "\n" + _p["description"], flush=True)
