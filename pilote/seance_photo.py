"""Les photos d'une fiche : lire celles du fournisseur, la séance au studio, le dernier contrôle, puis « prête » ou « doute »."""
import json
import sys

from . import boutique, carte_fiche, claude, config, depot_fiches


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
    f = dict(depot_fiches.lire(compte, ident))
    if f["statut"] not in ("prete", "doute"):                 # en ligne, à vérifier, refusée… : on n'y touche plus
        repondre("❌ « %s » : photo non refaite, la fiche est « %s »." % (f["titre"], f["statut"]))
        return f["statut"]
    dossier = depot_fiches.dossier_article(compte, ident)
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
        f["carte"] = carte_fiche.carte_doute(f, carte_fiche.texte_fiche(f), photo=str(planche) if planche else None)
    depot_fiches.changer(compte, ident, statut=f["statut"], doute=f["doute"], carte=f["carte"])
    if doutes:
        repondre("⚠️ Photo portée à revoir pour « %s » : carte n°%d envoyée." % (f["titre"], f["carte"]))
    else:
        repondre("✅ Photo portée refaite et contrôlée (rien n'est publié) :\n\n" + carte_fiche.texte_fiche(f), photo=str(planche))
    return f["statut"]


def photos_et_validation(f, compte, studio_mod=None):
    """Séance photo (4 verrous du studio) puis validation : acceptée seule, ou carte avec la raison du doute."""
    if studio_mod is None:
        sys.path.insert(0, str(config.DOSSIER))
        import studio as studio_mod
    dossier = depot_fiches.dossier_article(compte, f["id"])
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
            depot_fiches.enregistrer(f)
            return f, carte_fiche.texte_fiche(f), None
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
    texte = carte_fiche.texte_fiche(f, resultat)
    if doutes:
        f.update(statut="doute", doute=" ; ".join(doutes))
        f["carte"] = carte_fiche.carte_doute(f, texte, photo=str(planche) if planche else None)
    else:
        f.update(statut="prete", doute=None, carte=None)
    depot_fiches.enregistrer(f)
    return f, texte, planche
