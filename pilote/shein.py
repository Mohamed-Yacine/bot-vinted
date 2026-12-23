"""La recherche sur Shein, faite par le serveur dans le profil AdsPower « Shein » (jamais un profil Vinted).

  python -m pilote.shein creer-profil     crée le profil (clé API + proxy rangés dans ~/.config), l'ouvre sur fr.shein.com
  python -m pilote.shein verifier         vérifie la connexion au compte Shein et la langue française

Règles (CLAUDE.md) : on lit la vraie page avant d'agir (boutons trouvés par leur texte, jamais devinés),
rythme humain (pauses, défilement, peu de pages), vérification « êtes-vous humain » JAMAIS résolue par le bot :
pause, alerte unique, Yacine la passe sur « Voir l'écran du serveur », reprise seule, abandon propre après 30 min.
"""
import contextlib
import json
import logging
import random
import re
import sys
import time
import urllib.parse

from . import adspower, alertes, base, boutique, comptes, config, entrepot, verifications, verrou

LIEN_PRODUIT = re.compile(r"-p-(\d+)\.html")
# Photos produit : anciens (images3_pi, images3_spmp) et nouveaux (v4/j) chemins de Shein.
IMAGE = re.compile(r"(?:https?:)?//img\.ltwebstatic\.com/((?:v4/j|images3_pi|images3_spmp)/[^\s\"'?]+?)_thumbnail_\d+x\d*\.\w+")
GRANDES_TAILLES = re.compile(r"plus-size|curve|grande-taille|grandes-tailles", re.I)
PRIX = re.compile(r"(\d{1,4}),(\d{2})\s*€")


ETAPE = ["-"]


def etape(texte):
    ETAPE[0] = texte


class Abandon(Exception):
    """La recherche s'arrête proprement (vérification non passée, profil absent…)."""


class ClicImpossible(Abandon):
    """Un seul article est illisible : on passe au suivant."""


class Verification(Abandon):
    pass


class Occupe(Abandon):
    """Un autre programme du bot est déjà sur Shein."""


# --- profil -----------------------------------------------------------------
def profil():
    return base.lire("profil_shein") or config.PROFIL_SHEIN


def creer_profil():
    if profil():
        return profil(), False
    existants = [p for p in adspower.profils() if p.get("name") == "Shein"]
    if existants:
        uid = existants[0]["user_id"]
    else:
        if not config.PROXY_SHEIN.is_file():
            raise Abandon("pas de proxy à part pour Shein : range-le d'abord (voir CLAUDE.md, section Shein)")
        uid = adspower.creer_profil("Shein", adspower.lire_proxy(config.PROXY_SHEIN))
    base.ecrire("profil_shein", uid)
    return uid, not existants


journal = logging.getLogger("pilote")
PAGES_OUVERTES = [0]   # pages chargées depuis le début de la séance (pour le journal des vérifications)


@contextlib.contextmanager
def session(garder_onglet=True):
    """Le profil Shein, pour un seul programme à la fois (recherche, contrôle du prix, script à la main)."""
    with contextlib.ExitStack() as pile:
        try:
            pile.enter_context(verrou.un_seul("shein"))
        except verrou.Occupe:
            raise Occupe("Shein est déjà ouvert par une autre tâche du bot, réessaie dans quelques minutes") from None
        yield pile.enter_context(_navigateur())


@contextlib.contextmanager
def _navigateur():
    """Se branche au profil Shein, TOUJOURS ouvert, et réutilise son onglet Shein (une seule visite continue).
    Le bot ne ferme jamais ni l'onglet ni le profil : il se débranche seulement."""
    uid = profil()
    if not uid:
        raise Abandon("le profil Shein n'existe pas encore")
    from playwright.sync_api import sync_playwright   # installé seulement sur le serveur
    etape("ouverture du profil AdsPower")
    ws = adspower.ouvrir(uid)          # profil déjà ouvert : AdsPower renvoie le même navigateur
    pw = sync_playwright().start()
    try:
        etape("branchement au navigateur du profil")
        navigateur = pw.chromium.connect_over_cdp(ws, timeout=60000)
        contexte = navigateur.contexts[0] if navigateur.contexts else navigateur.new_context()
        onglets = list(contexte.pages)
        page = next((o for o in onglets if "shein.com" in (o.url or "")), None) \
            or (onglets[0] if onglets else contexte.new_page())
        PAGES_OUVERTES[0] = 0
        yield page
    finally:
        pw.stop()      # se débranche, sans fermer le navigateur


# --- rythme humain ------------------------------------------------------------
def lenteur():
    return float(base.lire("shein_lenteur_" + boutique.jour(time.time(), "%Y-%m-%d"), "1"))


def pause(court=False, dormir=time.sleep):
    a, b = config.SHEIN["pause_courte"] if court else config.SHEIN["pause"]
    dormir(random.uniform(a, b) * lenteur())


def defiler(page, fois=None):
    for _ in range(fois or random.randint(2, 4)):
        page.mouse.wheel(0, random.randint(250, 800))
        pause(court=True)


# --- vérifications et fenêtres : tout est dans pilote/verifications.py ----------------------
def _horloge(dormir, maintenant):
    h = verifications.Horloge()
    h.dormir, h.maintenant = dormir, maintenant
    return h


def est_verification(page):
    return verifications.Detecteur(page).verification_visible()


def verification_en_attente():
    return verifications.Etat().en_attente()


def ok_de_yacine():
    return verifications.Etat().demander_reprise(time.time())


def verifications_du_jour(maintenant=None):
    return verifications.Journal().du_jour(maintenant)


def noter_verification(url, pages_avant, maintenant=None):
    t = maintenant or time.time()
    return verifications.Journal().noter(verifications.Episode("verification", url, pages_avant, t))


def lignes_recap():
    return verifications.Journal().lignes_recap()


def texte_alerte_verification():
    return verifications.Annonceur().texte(verifications.Episode("verification", "", 0, time.time()))


def fenetres(page):
    return verifications.Fenetres(page).lire()


def attendre_verification(page, dormir=time.sleep, maintenant=time.time, genre="verification", texte=""):
    """Le bot ne touche à rien : il prévient, relit la page, reprend quand elle est libre (voir verifications.py)."""
    try:
        verifications.Attente(page, horloge=_horloge(dormir, maintenant), pause=pause).attendre(
            genre=genre, pages_avant=PAGES_OUVERTES[0], texte=texte)
    except verifications.VerificationExpiree as e:
        base.ecrire("shein_a_reprendre", str(maintenant() + 2 * 3600))
        raise Verification("%s : recherche arrêtée, je réessaierai plus tard" % e) from None


def degager(page):
    """Une fenêtre bloque un clic. Vérification visible → on attend Yacine. Fenêtre CONNUE → on la ferme.
    Fenêtre INCONNUE → on n'y touche pas : pause et alerte, comme une vérification (règle V6)."""
    if est_verification(page):
        attendre_verification(page)
        return True
    f = verifications.Fenetres(page)
    inconnues = f.inconnues()
    if inconnues:
        attendre_verification(page, genre="fenetre", texte=inconnues[0]["texte"])
        return True
    return f.fermer_connues(lambda: pause(court=True))


def controler_connexion(page):
    """Règle 3 : pas connecté = UNE alerte, la recherche continue. Le bot ne tape jamais d'identifiant."""
    texte = page.evaluate("document.body ? document.body.innerText.slice(0, 6000) : ''") or ""
    if re.search(r"Se connecter|S'inscrire|Connexion / Inscription", texte):
        alertes.signaler("shein_connexion", "Le profil Shein du serveur n'est plus connecté à ton compte.\n"
                         "Reconnecte-toi quand le bot ne cherche pas (fenêtre « Shein » sur l'écran du serveur).\n"
                         "En attendant, les recherches continuent sans tes coupons.", cle="shein-connexion")
        return False
    alertes.regler("shein-connexion")
    return True


def aller(page, url):
    etape("chargement de %s" % url.split("?")[0][:90])
    PAGES_OUVERTES[0] += 1
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
    except Exception as e:
        if "Timeout" not in type(e).__name__:
            raise
        pause()          # page lente (proxy) : un 2e essai, pas plus
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
    pause()
    if est_verification(page):
        attendre_verification(page)


# --- lecture d'une page article ---------------------------------------------------
LIRE_ARTICLE = """() => {
  const q = s => [...document.querySelectorAll(s)];
  // galerie de l'article seulement (pas le mini-panier, ni les pastilles des autres coloris)
  const gal = q('.thumbs-picture img, .one-picture img, .normal-picture__content-list img, .product-intro__thumbs img')
    .map(i => i.currentSrc || i.getAttribute('src') || i.dataset.src || '');
  const tailles = q('[data-attr_value_name], [class*="size-radio"], [class*="sizeRadio"]').map(e => ({
    t: (e.getAttribute('data-attr_value_name') || e.innerText || '').trim(),
    off: /sold|disabled|out-of|soldout/i.test(e.className) || e.getAttribute('aria-disabled') === 'true'}));
  const prix = (document.querySelector('[class*="productPrice__main"], .productPrice, .product-intro__head-price,'
    + ' [class*="head-price"], [class*="HeadPrice"]') || {}).innerText || '';
  return {titre: (document.querySelector('h1') || {}).innerText || '', gal, tailles, prix,
          lang: document.documentElement.lang || '', url: location.href,
          texte: document.body.innerText.slice(0, 15000)};
}"""


def galerie(sources):
    vues, photos = set(), []
    for s in sources:
        m = IMAGE.search(s or "")
        if m and m.group(1) not in vues:
            vues.add(m.group(1))
            photos.append("https://img.ltwebstatic.com/%s_thumbnail_900x.jpg" % m.group(1))
    return photos


def galerie_complete(html, produit):
    """Toutes les photos du coloris vendu, telles que Shein les range dans la page
    (« allColorDetailImages » → n° de l'article → liste). Vide si introuvable."""
    cle = '"allColorDetailImages":'
    i = html.find(cle)
    if i < 0:
        return []
    try:
        tout, _ = json.JSONDecoder().raw_decode(html, i + len(cle))
    except ValueError:
        return []
    liste = tout.get(str(produit)) if isinstance(tout, dict) else None
    return galerie([x.get("origin_image", "") for x in (liste or []) if isinstance(x, dict)])


def _objet(html, cle, depuis=0):
    """Lit l'objet JSON qui suit `cle` dans la page (ou None)."""
    i = html.find(cle, depuis)
    if i < 0:
        return None, -1
    try:
        return json.JSONDecoder().raw_decode(html, i + len(cle))[0], i
    except ValueError:
        return None, i


def donnees_structurees(html, taille):
    """Tableau des tailles (pour la taille vendue), composition et détails, tels que Shein les range dans la page."""
    lignes = []
    i = html.find('"sizeInfo":{"dimensionAttrInfo"')
    tableau, _ = _objet(html, '"sizeInfo":', i) if i >= 0 else (None, -1)
    if isinstance(tableau, dict):
        colonnes = ", ".join("%s (%s)" % (c.get("attr_name", "").strip(), c.get("attr_name_en", ""))
                             for c in tableau.get("dimensionAttrInfo") or [])
        for ligne in tableau.get("sizeInfo") or []:
            if str(ligne.get("attr_value_name", "")).strip() == taille:
                mesures = ", ".join("%s : %s" % (k.strip(), str(v).strip()) for k, v in ligne.items()
                                    if not k.startswith("attr_"))
                lignes.append("TABLEAU DES TAILLES SHEIN, taille %s : %s" % (taille, mesures))
                lignes.append("(colonnes du tableau : %s — une colonne « tour de taille » peut être la mesure ÉTIRÉE "
                              "d'une taille élastique ; en cas de doute, ne donne pas le tour de taille)" % colonnes)
    matieres, _ = _objet(html, '"materialInfoList":')
    if isinstance(matieres, list):
        lignes.append("MATIÈRE : " + " ; ".join("%s : %s" % (m.get("attrName"), m.get("attrValue"))
                                                for m in matieres if isinstance(m, dict)))
    details, _ = _objet(html, '"productDetails":')
    if isinstance(details, list):
        lignes.append("DÉTAILS DU PRODUIT : " + " ; ".join("%s : %s" % (d.get("attr_name"), d.get("attr_value"))
                                                         for d in details if isinstance(d, dict))[:1500])
    return "\n".join(lignes)


def garder_copie(produit, html, garder=30):
    """Copie de la vraie page lue (pour les tests sur pages réelles, voir Recuperer_pages_shein.command)."""
    try:
        d = config.DATA / "shein_pages"
        d.mkdir(parents=True, exist_ok=True)
        (d / ("%s.html" % produit)).write_text(html)
        for vieux in sorted(d.glob("*.html"), key=lambda f: f.stat().st_mtime)[:-garder]:
            vieux.unlink()
    except OSError as e:                  # la copie ne sert qu'aux tests : la recherche continue
        journal.warning("page Shein %s pas gardée : %s", produit, e)


def lire_prix(texte):
    m = PRIX.search(texte or "")
    return int(m.group(1)) * 100 + int(m.group(2)) if m else None


def taille_dispo(tailles, taille):
    """La taille du compte (M → « 38 (M) » ou « M ») : (texte du bouton, disponible) ou (None, False).

    Shein répète chaque taille dans plusieurs éléments : elle est en rupture si UN d'eux le dit."""
    trouves = [t for t in tailles if t["t"].replace(" ", "") == taille or t["t"].replace(" ", "").endswith("(%s)" % taille)]
    if not trouves:
        return None, False
    bouton = max((t["t"] for t in trouves), key=len)      # « 38 (M) » plutôt que « M »
    return bouton, not any(t["off"] for t in trouves)


def cliquer_texte(page, texte, exact=True):
    """Clique un élément VISIBLE dont on a lu le texte sur la page. Renvoie False s'il n'existe pas."""
    loc = page.get_by_text(texte, exact=exact)
    if loc.count() == 0 or not loc.first.is_visible():
        return False
    for essai in range(3):
        try:
            loc.first.scroll_into_view_if_needed(timeout=15000)
            pause(court=True)
            loc.first.click(timeout=8000)
            pause(court=True)
            return True
        except Exception as e:
            if "Timeout" not in type(e).__name__ or essai == 2:
                f = fenetres(page)
                raise ClicImpossible("clic impossible sur « %s »%s" % (texte, " : une fenêtre Shein reste par-dessus (%s)"
                                                                % f[0]["texte"][:200] if f else "")) from None
            if not degager(page):
                pause()


def lire_article(page, url, taille):
    aller(page, url)
    defiler(page)
    etape("lecture de l'article %s" % url.split("?")[0][-40:])
    d = page.evaluate(LIRE_ARTICLE)
    bouton, dispo = taille_dispo(d["tailles"], taille)
    produit = LIEN_PRODUIT.search(url).group(1)
    html = page.content()
    garder_copie(produit, html)
    photos = galerie_complete(html, produit) or galerie(d["gal"])
    article = {"produit": produit, "url": url.split("?")[0], "titre_page": d["titre"].strip(),
               "photos": photos, "tailles": [t["t"] for t in d["tailles"] if not t["off"]],
               "taille": taille, "bouton_taille": bouton, "dispo": dispo, "lang": d["lang"]}
    if not dispo:
        return article
    etape("clic sur la taille %s" % bouton)
    if not cliquer_texte(page, bouton):
        article["dispo"] = False
        return article
    article["en_europe"] = entrepot.verdict(html, taille, page.evaluate(entrepot.PHRASE_JS))      # noté ; décidé dans chercher
    article["prix"] = lire_prix(page.evaluate(LIRE_ARTICLE)["prix"])
    # Description et guide des tailles : on ouvre seulement ce qu'on voit écrit sur la page.
    for libelle in ("Description", "Détails"):
        if cliquer_texte(page, libelle):
            break
    textes = [page.evaluate("document.body.innerText.slice(0, 15000)")]
    if cliquer_texte(page, "Guide des tailles", exact=False):
        textes.append(page.evaluate("document.body.innerText.slice(0, 8000)"))
        page.keyboard.press("Escape")
        pause(court=True)
    structure = donnees_structurees(html, taille)
    article["texte"] = "\n\n".join(([structure] if structure else []) + textes)
    return article


# --- doublons ----------------------------------------------------------------------
def deja_vu(compte, produit, photo):
    """Même produit, ou même PHOTO (seulement si on en a une : « pas de photo » ne veut rien dire)."""
    with base.connexion() as c:
        if c.execute("SELECT 1 FROM shein_vus WHERE compte=? AND produit=?", (compte, produit)).fetchone():
            return True
        return bool(photo) and c.execute("SELECT 1 FROM shein_vus WHERE compte=? AND photo=? AND photo != '-'",
                                         (compte, photo)).fetchone() is not None


def fiche_finie(compte, produit):
    """Vrai si l'article a déjà une fiche terminée sur ce compte (une fiche « redigee » attend encore ses photos)."""
    with base.connexion() as c:
        return c.execute("SELECT 1 FROM fiches WHERE compte=? AND id=? AND statut != 'redigee'",
                         (compte, produit)).fetchone() is not None


def marquer_vu(compte, produit, photo):
    with base.connexion() as c:
        c.execute("INSERT OR IGNORE INTO shein_vus(compte,produit,photo,le) VALUES(?,?,?,?)",
                  (compte, produit, photo or "-", time.time()))


def en_rupture(compte, produit):
    """Vrai si l'article était en rupture (ou illisible) il y a moins de config.RUPTURE_JOURS jours."""
    with base.connexion() as c:
        return c.execute("SELECT 1 FROM shein_ruptures WHERE compte=? AND produit=? AND le>?",
                         (compte, produit, time.time() - config.RUPTURE_JOURS * 86400)).fetchone() is not None


def noter_rupture(compte, produit):
    with base.connexion() as c:
        c.execute("INSERT OR REPLACE INTO shein_ruptures(compte,produit,le) VALUES(?,?,?)", (compte, produit, time.time()))


# --- la recherche ----------------------------------------------------------------------
PANNES_DE_SUITE = 3      # autant d'articles illisibles d'affilée : c'est Shein ou le réseau, on arrête


def liens_resultats(p, mots, numero_page):
    """Les liens produit d'une page de résultats (défilée jusqu'en bas pour tout charger)."""
    url = "https://fr.shein.com/pdsearch/%s/" % urllib.parse.quote(mots)
    aller(p, url + ("?page=%d" % numero_page if numero_page > 1 else ""))
    defiler(p, 8)
    hrefs = p.evaluate("[...document.querySelectorAll('a[href]')].map(a => a.href)")
    liens, vus, grandes = [], set(), 0
    for h in hrefs:
        m = LIEN_PRODUIT.search(h)
        if not m or "shein.com" not in h or m.group(1) in vus:
            continue
        vus.add(m.group(1))
        if GRANDES_TAILLES.search(h):
            grandes += 1          # grandes tailles : jamais de S ni de M, inutile d'ouvrir la page
            continue
        liens.append(h)
    return liens, grandes


def chercher(mots, compte, garder=None, page=None):
    """Renvoie au plus `garder` articles lus en entier, dans la taille du compte, jamais déjà vus sur ce compte.
    Parcourt jusqu'à SHEIN["pages_max"] pages de résultats tant qu'il n'a pas assez d'articles neufs."""
    garder = garder or config.SHEIN["garder"]
    reglages = comptes.de(compte)
    taille = reglages.taille
    if not taille:
        raise Abandon("taille de la modèle inconnue pour le compte %s" % compte)
    gardes, ouverts, pannes = [], 0, 0
    bilan = {"liens": 0, "deja_vus": 0, "grandes": 0}
    force = bool(LIEN_PRODUIT.search(mots))
    with (contextlib.nullcontext(page) if page else session()) as p:
        for numero_page in ([1] if force else range(1, config.SHEIN["pages_max"] + 1)):
            if len(gardes) >= garder or ouverts >= config.SHEIN["ouvrir_max"]:
                break
            if force:
                liens = [mots.strip()]
            else:
                liens, grandes = liens_resultats(p, mots, numero_page)
                if numero_page == 1:
                    controler_connexion(p)
                bilan["liens"] += len(liens)
                bilan["grandes"] += grandes
                if not liens:
                    break
            for lien in liens:
                if len(gardes) >= garder or ouverts >= config.SHEIN["ouvrir_max"]:
                    break
                produit = LIEN_PRODUIT.search(lien).group(1)
                # Un lien envoyé seul repasse si sa fiche n'est pas finie (arrêt en route, ou rédigée sans photos).
                if deja_vu(compte, produit, None) and not (force and not fiche_finie(compte, produit)):
                    bilan["deja_vus"] += 1
                    continue
                if not force and en_rupture(compte, produit):
                    bilan["deja_vus"] += 1
                    continue
                ouverts += 1
                try:
                    a = lire_article(p, lien, taille)
                except Exception as e:
                    # Une vérification ou un vrai abandon arrête tout ; un article illisible est seulement sauté.
                    pannes += 1
                    if force or pannes >= PANNES_DE_SUITE or (isinstance(e, Abandon) and not isinstance(e, ClicImpossible)):
                        raise
                    alertes.noter("Shein %s sauté, page illisible : %s" % (produit, str(e).split("\n")[0][:200]), "recherche")
                    continue
                pannes = 0
                garder_style, raison = reglages.style.verdict(a["titre_page"], lien)
                if not force and not garder_style:          # règles S1, S2 et ED3
                    alertes.noter("Shein %s sauté : %s (%s)" % (produit, raison, a["titre_page"][:60]), "recherche")
                    marquer_vu(compte, produit, None)
                    continue
                if not reglages.bonne_taille(a.get("bouton_taille")):           # règle ED2 : 38 (M) est un M femme
                    a.update(dispo=False, raison="taille « %s », pas un %s homme" % (a["bouton_taille"], reglages.taille_fr))
                if a["dispo"] and reglages.entrepot_ue:                          # règles UE1 à UE3, même un lien seul
                    en_europe, raison = a.get("en_europe") or (False, "entrepôt UE non vérifié")
                    if not en_europe:
                        a.update(dispo=False, raison=raison)
                if not a["dispo"] or not a["photos"] or not a.get("prix"):
                    alertes.noter("Shein %s sauté : %s" % (produit, a.get("raison") or "taille %s absente ou en rupture" % taille
                                                           if not a["dispo"] else "photos ou prix illisibles"), "recherche")
                    noter_rupture(compte, produit)
                    continue
                if deja_vu(compte, produit, a["photos"][0]) and not (force and not fiche_finie(compte, produit)):
                    bilan["deja_vus"] += 1
                    continue
                gardes.append(a)
    if not force:
        alertes.noter("Recherche « %s » : %d liens lus, %d déjà vus, %d grandes tailles ignorées, %d pages ouvertes, "
                      "%d gardés" % (mots, bilan["liens"], bilan["deja_vus"], bilan["grandes"], ouverts, len(gardes)),
                      "recherche")
    return gardes


def verifier():
    """Connecté au compte Shein, en français ?"""
    with session() as p:
        aller(p, "https://fr.shein.com/")
        texte = p.evaluate("document.body.innerText.slice(0, 6000)")
        langues = p.evaluate("[navigator.language].concat(navigator.languages || []).join(',')")
    connecte = not re.search(r"Se connecter|S'inscrire / Se connecter|Connexion / Inscription", texte)
    # Français = le navigateur est réglé en français ET la page s'affiche en français.
    francais = langues.lower().startswith("fr") and bool(re.search(r"Vêtements pour femmes|Nouveautés|Catégories", texte))
    return connecte, francais


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if action == "creer-profil":
            uid, nouveau = creer_profil()
            print("Profil Shein %s : n° %s" % ("créé" if nouveau else "déjà là", uid))
            with session(garder_onglet=True) as p:
                aller(p, "https://fr.shein.com/")
                print("Ouvert sur fr.shein.com. Connecte-toi avec ton compte Shein via « Voir l'écran du serveur ».")
                time.sleep(3)
        elif action == "verifier":
            connecte, fr = verifier()
            print("Connecté à Shein : %s · Français : %s" % ("oui" if connecte else "NON", "oui" if fr else "NON"))
            sys.exit(0 if connecte and fr else 1)
        else:
            sys.exit(__doc__)
    except (Abandon, adspower.ErreurAdsPower) as e:
        sys.exit("❌ %s" % e)


if __name__ == "__main__":
    main()
