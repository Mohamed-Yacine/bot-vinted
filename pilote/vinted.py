"""Vinted, dans le profil AdsPower du compte (jamais le profil Shein).

Étape 1 (21/12/2026) : CARTOGRAPHIE de la page « Vendre un article », en lecture seule.
Le bot ouvre un nouvel onglet, lit la page, fait une capture, et referme son onglet. Il ne remplit rien,
ne clique sur rien, ne ferme jamais le profil. Rien n'est publié.

  python -m pilote.vinted carte vittoria_nike     → data/vinted_carte/<compte>.json et .png
"""
import contextlib
import json
import re
import sys
import time

from . import adspower, config, verifications

URL_VENDRE = "https://www.vinted.fr/items/new"

LIRE_FORMULAIRE = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const etiquette = e => {
    if (e.id) { const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]'); if (l) return l.innerText.trim(); }
    const l = e.closest('label'); if (l) return l.innerText.trim().slice(0, 80);
    return (e.getAttribute('aria-label') || '').trim(); };
  const champs = [...document.querySelectorAll('input, textarea, select, [role=button], button, [role=combobox]')]
    .filter(vis).map(e => ({
      balise: e.tagName.toLowerCase(), type: e.type || '', nom: e.name || '', id: e.id || '',
      testid: e.getAttribute('data-testid') || '', etiquette: etiquette(e),
      indice: e.placeholder || '', texte: (e.innerText || e.value || '').trim().slice(0, 80),
      y: Math.round(e.getBoundingClientRect().top + window.scrollY) }));
  const titres = [...document.querySelectorAll('h1,h2,h3,label,[data-testid*=title]')].filter(vis)
    .map(e => e.innerText.trim()).filter(t => t && t.length < 80);
  return { url: location.href, titre: document.title, champs: champs.sort((a, b) => a.y - b.y),
           titres: [...new Set(titres)] };
}"""


# Verrou de sécurité : tant que la publication est coupée, les deux boutons d'envoi sont neutralisés DANS la page.
BOUTONS_INTERDITS = '[data-testid="upload-form-save-button"],[data-testid="upload-form-save-draft-button"]'
VERROU_BOUTONS = r"""(sel) => {
  window.__clics_bloques = 0;
  /* __bot_ouvert : ouvert par pilote/publieur.py seulement, pour UN bouton et UN clic. */
  const permis = b => window.__bot_ouvert && b.matches(window.__bot_ouvert);
  const bloquer = ev => { const b = ev.target.closest && ev.target.closest(sel); if (b) {
    if (permis(b) && !window.__bot_clics) { if (ev.type === 'click') window.__bot_clics = 1; return; }
    ev.preventDefault(); ev.stopImmediatePropagation(); window.__clics_bloques++; } };
  ['click','mousedown','mouseup','pointerdown','pointerup','touchstart','keydown'].forEach(t =>
    document.addEventListener(t, ev => { if (t !== 'keydown' || ev.key === 'Enter') bloquer(ev); }, true));
  document.addEventListener('submit', ev => { if (window.__bot_ouvert && window.__bot_clics === 1) return;
    ev.preventDefault(); ev.stopImmediatePropagation(); }, true);
  const neutraliser = () => document.querySelectorAll(sel).forEach(b => { if (permis(b)) return;
    b.disabled = true; b.style.outline = '4px solid red'; });
  neutraliser(); new MutationObserver(neutraliser).observe(document.body, {childList: true, subtree: true});
  return document.querySelectorAll(sel).length; }"""

LIRE_OPTIONS = r"""(apres) => [...document.querySelectorAll('li, [role=option], [role=button], button, label, [role=radio]')]
  .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.top + scrollY > apres; })
  .map(e => (e.innerText || '').trim().split('\n')[0]).filter(t => t && t.length < 60)"""

CLIQUER_TEXTE = r"""([texte, apres]) => { const c = [...document.querySelectorAll('li, [role=option], [role=button], button, label, span, div')]
  .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.top + scrollY > apres
      && (e.innerText || '').trim().split('\n')[0] === texte; });
  if (!c.length) return false; const e = c[c.length - 1]; e.scrollIntoView({block: 'center'}); e.click(); return true; }"""


class Abandon(Exception):
    pass


def profil_du_compte(compte):
    """Le profil AdsPower qui porte ce compte Vinted (même nom, sans tenir compte des majuscules)."""
    if compte.lower() == "shein":
        raise Abandon("le profil Shein ne sert jamais à Vinted")
    trouves = [p for p in adspower.profils() if (p.get("name") or "").lower() == compte.lower()]
    if len(trouves) != 1:
        raise Abandon("profil AdsPower « %s » : %d trouvé(s), il en faut exactement 1" % (compte, len(trouves)))
    if trouves[0].get("user_id") == config.PROFIL_SHEIN:
        raise Abandon("ce profil est celui de Shein")
    return trouves[0]["user_id"]


@contextlib.contextmanager
def onglet(compte):
    """Un onglet NEUF dans le profil du compte ; refermé à la fin. Le profil, lui, reste ouvert."""
    from playwright.sync_api import sync_playwright   # installé seulement sur le serveur
    ws = adspower.ouvrir(profil_du_compte(compte))
    pw = sync_playwright().start()
    page, garder = None, False
    try:
        nav = pw.chromium.connect_over_cdp(ws, timeout=60000)
        ctx = nav.contexts[0] if nav.contexts else nav.new_context()
        page = ctx.new_page()
        yield page
    except Abandon as e:
        garder = getattr(e, "garder_onglet", False)      # règle P6 : la page à débloquer reste ouverte
        raise
    finally:
        try:
            if page and not garder:
                page.close()
        finally:
            pw.stop()


FORMULAIRE_LA = """() => !!document.querySelector('[data-testid="title--input"]')"""


def etat_page(page, texte):
    """'verification' | 'deconnecte' | 'ok'."""
    if verifications.Detecteur(page).verification_visible():
        return "verification"
    if "/signup" in page.url or "/login" in page.url or "member/signup" in page.url \
            or ("S'inscrire" in texte and "Se connecter" in texte and "Vendre" not in texte[:2000]):
        return "deconnecte"
    return "ok"


def cartographier(compte):
    sortie = config.DATA / "vinted_carte"
    sortie.mkdir(parents=True, exist_ok=True)
    with onglet(compte) as page:
        page.goto(URL_VENDRE, wait_until="domcontentloaded", timeout=60000)
        time.sleep(6)
        texte = page.evaluate("() => document.body ? document.body.innerText : ''")
        etat = etat_page(page, texte)
        page.screenshot(path=str(sortie / ("%s.png" % compte)), full_page=True)
        carte = page.evaluate(LIRE_FORMULAIRE) if etat == "ok" else {"url": page.url, "titre": page.title()}
        carte.update(etat=etat, compte=compte, le=time.strftime("%Y-%m-%d %H:%M"), texte=texte[:6000])
    (sortie / ("%s.json" % compte)).write_text(json.dumps(carte, ensure_ascii=False, indent=1))
    return carte


CHEMIN_CATEGORIE = ["Femmes", "Vêtements", "Pantalons et leggings"]
FEUILLE_PAR_DEFAUT = "Pantalons à jambes larges"     # Vinted n'a pas de catégorie « cargo » (carte du 21/12/2026)
# Les menus qui apparaissent après la catégorie (carte du 21/12/2026). L'envoi est déjà sur « Petit » par défaut.
MENUS = {"Marque": "brand-select-dropdown-input", "Taille": "category-size-single-grid_chips-input",
         "État": "category-condition-single-list-input", "Couleur": "color-select-dropdown-input",
         "Matériau": "category-material-multi-list-input"}
LIRE_PANNEAU = r"""(sel) => { const b = document.querySelector('[data-testid="' + sel + '"]'); if (!b) return null;
  const y = b.getBoundingClientRect().bottom + scrollY;
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const items = [...document.querySelectorAll('li, [role=option], [role=menuitem], [data-testid*=item], label')]
    .filter(e => vis(e) && e.getBoundingClientRect().top + scrollY >= y - 2 && e.getBoundingClientRect().top + scrollY < y + 900)
    .map(e => (e.innerText || '').trim().replace(/\n+/g, ' / ')).filter(t => t && t.length < 90);
  const saisies = [...document.querySelectorAll('input')].filter(e => vis(e) && e.getBoundingClientRect().top + scrollY >= y - 2
      && e.getBoundingClientRect().top + scrollY < y + 200)
    .map(e => ({testid: e.getAttribute('data-testid'), indice: e.placeholder, type: e.type}));
  return {items: [...new Set(items)].slice(0, 60), saisies: saisies}; }"""


def cartographier_details(compte):
    """Carte, partie 2 (lecture, rien d'enregistré) : on descend dans les catégories jusqu'au cargo, puis on ouvre
    chaque champ qui apparaît (marque, taille, état…) pour le lire, et on le referme. Captures à chaque étape."""
    sortie = config.DATA / "vinted_carte"
    sortie.mkdir(parents=True, exist_ok=True)
    journal, n = [], [0]

    def capture(page, nom):
        n[0] += 1
        f = "%s_%02d_%s.png" % (compte, n[0], nom)
        page.screenshot(path=str(sortie / f), full_page=True)
        return f

    with onglet(compte) as page:
        page.goto(URL_VENDRE, wait_until="domcontentloaded", timeout=60000)
        time.sleep(6)
        texte = page.evaluate("() => document.body.innerText")
        etat = etat_page(page, texte)
        if etat != "ok":
            return {"etat": etat, "url": page.url}
        verrous = page.evaluate(VERROU_BOUTONS, BOUTONS_INTERDITS)
        journal.append({"etape": "verrou des boutons d'envoi", "boutons_neutralises": verrous})
        y_cat = page.evaluate("() => { const e = document.querySelector('[data-testid=catalog-select-dropdown-input]');"
                              " return e ? e.getBoundingClientRect().top + scrollY : 0 }")
        page.click('[data-testid="catalog-select-dropdown-input"]')
        time.sleep(2)
        journal.append({"etape": "catégories, niveau 1", "options": page.evaluate(LIRE_OPTIONS, y_cat),
                        "capture": capture(page, "categories")})
        for texte_option in CHEMIN_CATEGORIE:
            ok = page.evaluate(CLIQUER_TEXTE, [texte_option, y_cat])
            time.sleep(2)
            journal.append({"etape": "clic « %s »" % texte_option, "trouve": ok,
                            "options": page.evaluate(LIRE_OPTIONS, y_cat), "capture": capture(page, "cat")})
            if not ok:
                break
        else:
            options = journal[-1]["options"]
            feuille = next((o for o in options if "cargo" in o.lower()), None) or \
                next((o for o in options if o == FEUILLE_PAR_DEFAUT), None)
            journal.append({"etape": "choix de la catégorie cargo", "choix": feuille})
            if feuille:
                page.evaluate(CLIQUER_TEXTE, [feuille, y_cat])
                time.sleep(3)
                carte = page.evaluate(LIRE_FORMULAIRE)
                journal.append({"etape": "champs après la catégorie", "champs": carte["champs"],
                                "titres": carte["titres"], "capture": capture(page, "details")})
                for nom, testid in MENUS.items():
                    try:
                        page.locator('[data-testid="%s"]' % testid).scroll_into_view_if_needed()
                        page.click('[data-testid="%s"]' % testid)
                        time.sleep(2)
                        journal.append({"etape": "menu « %s »" % nom, "panneau": page.evaluate(LIRE_PANNEAU, testid),
                                        "capture": capture(page, nom.lower())})
                        page.keyboard.press("Escape")
                        time.sleep(1)
                    except Exception as e:      # un menu raté n'arrête pas la lecture des autres
                        journal.append({"etape": "menu « %s »" % nom, "erreur": "%s: %s" % (type(e).__name__, str(e)[:120])})
        journal.append({"etape": "fin", "url": page.url,
                        "clics_bloques_sur_les_boutons_d_envoi": page.evaluate("() => window.__clics_bloques")})
    resultat = {"etat": "ok", "compte": compte, "le": time.strftime("%Y-%m-%d %H:%M"), "journal": journal}
    (sortie / ("%s_details.json" % compte)).write_text(json.dumps(resultat, ensure_ascii=False, indent=1))
    return resultat


# --- L'ESSAI SANS PUBLIER (règle 7) ---------------------------------------------------------------
# Le bot remplit TOUT le formulaire, relit chaque champ, fait des captures, et ne clique JAMAIS sur
# « Mettre en ligne » ni « Sauvegarder le brouillon » (verrou dans la page + aucun appel dans le code).
LIRE_CHAMPS = r"""() => { const t = s => { const e = document.querySelector('[data-testid="' + s + '"]');
    return e ? (e.innerText || e.value || '').trim().replace(/\s+/g, ' ') : null; };
  const v = n => { const e = document.querySelector('[data-testid="' + n + '--input"]'); return e ? e.value : null; };
  const colis = document.querySelector('[data-testid="package_type_selector_1--input"]');   /* 1 = « Petit » */
  return { titre: v('title'), description: v('description'), prix: v('price-input'),
    categorie: t('catalog-select-dropdown-input'), marque: t('brand-select-dropdown-input'),
    taille: t('category-size-single-grid_chips-input'), etat: t('category-condition-single-list-input'),
    couleur: t('color-select-dropdown-input'), materiau: t('category-material-multi-list-input'),
    colis_petit: colis ? colis.checked : null,
    colis: ['Petit', 'Moyen', 'Grand'].find((nom, i) => { const e = document.querySelector(
      '[data-testid="package_type_selector_' + (i + 1) + '--input"]'); return e && e.checked; }) || null,
    photos: document.querySelectorAll('[data-testid*="photo"] img, [class*="photo"] img, [class*="Photo"] img').length }; }"""


# Trouve l'élément visible dont la 1re ligne de texte est exactement `texte`, sous la hauteur `apres`, remonte à
# l'élément cliquable qui le contient (label, option, bouton…) et renvoie son centre : le clic est un VRAI clic souris.
CENTRE_TEXTE = r"""([texte, apres, interdits]) => { const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const c = [...document.querySelectorAll('span, div, p, label, li, button, [role=option]')]
    .filter(e => vis(e) && e.getBoundingClientRect().top + scrollY > apres && (e.innerText || '').trim().split('\n')[0] === texte
      && ![...e.children].some(k => (k.innerText || '').trim().split('\n')[0] === texte));
  if (!c.length) return null;
  let e = c[c.length - 1]; const cible = e.closest('label, li, [role=option], [role=button], button, [role=radio], [role=checkbox]') || e;
  if (cible.closest(interdits)) return null;     /* jamais un clic sur un bouton d'envoi */
  cible.scrollIntoView({block: 'center'}); const r = cible.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2, la = document.elementFromPoint(x, y);
  return {x, y, dessous: !!la && cible.contains(la)}; }"""      # dessous : le mot est vraiment sous la souris

# Remonte le champ en haut de l'écran : son menu (440 px) s'ouvre en dessous et doit rester visible.
REMONTER = r"""(testid) => { const e = document.querySelector('[data-testid="' + testid + '"]');
  if (e) window.scrollBy({top: e.getBoundingClientRect().top - 160, behavior: 'instant'}); }"""


# « Petit » est coché si la case de la ligne qui contient le mot « Petit » est cochée.
PETIT_COCHE = r"""() => { const e = document.querySelector('[data-testid="package_type_selector_1--input"]');
  return e ? e.checked : false; }"""


CHAMPS_TEXTE = {"title": '[data-testid="title--input"]', "description": '[data-testid="description--input"]',
                "price": '[data-testid="price-input--input"]'}


class Formulaire:
    """Remplit « Vendre un article » champ par champ. Chaque méthode renvoie (ok, détail)."""

    def __init__(self, page, dormir=time.sleep):
        self.page, self.dormir = page, dormir

    def _y(self, testid):
        return self.page.evaluate("(s) => { const e = document.querySelector('[data-testid=\"' + s + '\"]');"
                                  " return e ? e.getBoundingClientRect().top + scrollY : 0 }", testid)

    def _ouvrir(self, testid):
        self.page.locator('[data-testid="%s"]' % testid).scroll_into_view_if_needed()
        self.page.evaluate(REMONTER, testid)
        self.dormir(0.3)
        self.page.click('[data-testid="%s"]' % testid)
        self.dormir(1.5)
        return self._y(testid)

    def _choisir(self, texte, apres):
        """Clique le mot s'il est vraiment sous la souris, une fois que la page a fini de bouger. Jamais à l'aveugle."""
        avant = None
        for _ in range(6):
            centre = self.page.evaluate(CENTRE_TEXTE, [texte, apres, BOUTONS_INTERDITS])
            if not centre or centre == avant:
                break
            avant = centre
            self.dormir(0.4)
        if not centre or centre != avant or not centre.get("dessous", True):
            return False
        self.page.mouse.click(centre["x"], centre["y"])
        self.dormir(1.2)
        return True

    def verrouiller(self):
        n = self.page.evaluate(VERROU_BOUTONS, BOUTONS_INTERDITS)
        return n == 2, "%d bouton(s) d'envoi neutralisé(s)" % n

    def photos(self, fichiers):
        self.page.set_input_files('input[type="file"]', [str(f) for f in fichiers])
        self.dormir(4 + 2 * len(fichiers))
        return True, "%d photo(s) envoyée(s) au formulaire" % len(fichiers)

    def texte(self, nom, valeur):
        """Remplit, puis RELIT : si la page n'a pas gardé le texte, on le retape au clavier, une fois."""
        sel = CHAMPS_TEXTE[nom]
        self.page.locator(sel).scroll_into_view_if_needed()
        self.page.fill(sel, valeur)
        self.dormir(0.8)
        if " ".join(self.page.input_value(sel).split()) != " ".join(valeur.split()):
            self.page.click(sel)
            self.page.keyboard.press("Control+A")
            self.page.keyboard.press("Delete")
            self.page.keyboard.insert_text(valeur)
            self.dormir(0.8)
        ok = " ".join(self.page.input_value(sel).split()) == " ".join(valeur.split())
        return ok, "" if ok else "la page n'a pas gardé le texte"

    def categorie(self, chemin, preferences_jeans=()):
        y = self._ouvrir("catalog-select-dropdown-input")
        for etape in chemin:
            if not self._choisir(etape, y):
                return False, "catégorie « %s » introuvable" % etape
        if chemin[-1] == "Jeans":                       # C3 : la sous-catégorie est lue sur la page
            options = self.page.evaluate(LIRE_OPTIONS, y)
            feuille = next((p for p in preferences_jeans if p in options), None)
            if not feuille:
                return False, "aucune sous-catégorie de Jeans connue parmi : %s" % ", ".join(options[-20:])
            if not self._choisir(feuille, y):
                return False, "sous-catégorie « %s » pas cliquable" % feuille
        self.dormir(2)
        return True, ""

    def marque(self, nom):
        y = self._ouvrir("brand-select-dropdown-input")
        self.page.fill('[data-testid="brand-search--input"]', nom)     # le champ de recherche DU PANNEAU
        self.dormir(2)
        if not self._choisir(nom, y):
            self.page.keyboard.press("Escape")
            return False, "marque « %s » absente du catalogue Vinted" % nom
        return True, ""

    def menu(self, testid, choix, fermer="Escape"):
        y = self._ouvrir(testid)
        for c in ([choix] if isinstance(choix, str) else choix):
            if not self._choisir(c, -10 ** 6 if testid.startswith("category-condition") else y):
                self.page.keyboard.press("Escape")
                return False, "« %s » introuvable" % c
        if fermer == "Fait":
            self._choisir("Fait", -10 ** 6)
        elif fermer:
            self.page.keyboard.press(fermer)
        self.dormir(1)
        return True, ""

    def cocher(self, testid, champ, nom):
        """Un champ à cases (couleur, matériau) où Vinted a parfois déjà coché son idée d'après la photo :
        on décoche tout le reste, et on ne reclique pas sur ce qui est déjà bon."""
        y = self._ouvrir(testid)
        lu = self.relire().get(champ) or ""
        deja = [] if lu.startswith("Sélectionne") else [c.strip() for c in lu.split(",") if c.strip()]
        for c in [c for c in deja if c != nom] + ([] if nom in deja or not nom else [nom]):       # nom = None : tout décocher
            if not self._choisir(c, y):
                self.page.keyboard.press("Escape")
                return False, "« %s » introuvable" % c
        self.page.keyboard.press("Escape")
        self.dormir(1)
        return True, ""

    def colis_petit(self):
        """Toujours « Petit », même si Vinted en recommande un autre (il met « Grand » pour les jeans)."""
        y = self.page.evaluate("() => { const h = [...document.querySelectorAll('h2,h3,span,div')]"
                               ".find(e => (e.innerText || '').trim() === 'Envoi'); "
                               "return h ? h.getBoundingClientRect().top + scrollY : 0 }")
        if not self._choisir("Petit", y):
            return False, "« Petit » introuvable dans l'envoi"
        ok = self.page.evaluate(PETIT_COCHE)
        return ok, "" if ok else "« Petit » pas coché après le clic"

    def colis(self, nom):
        """Le colis validé par Yacine (règle P9) : Petit, Moyen ou Grand."""
        if nom == "Petit":
            return self.colis_petit()
        self.colis_petit()                               # d'abord la ligne « Petit » : on est dans la bonne partie
        if not self._choisir(nom, 0):
            return False, "« %s » introuvable dans l'envoi" % nom
        ok = self.relire().get("colis") == nom
        return ok, "" if ok else "« %s » pas coché après le clic" % nom

    def prix(self, valeur):
        """Vinted reformate le prix (« 58.90 ») : on compare les chiffres, pas l'écriture."""
        self.page.fill(CHAMPS_TEXTE["price"], valeur)
        self.dormir(1)
        lu = self.page.input_value(CHAMPS_TEXTE["price"])
        ok = centimes(lu) is not None and centimes(lu) == centimes(valeur)
        return ok, "" if ok else "prix affiché : %s" % lu

    def relire(self):
        return self.page.evaluate(LIRE_CHAMPS)


def conseil_prix(texte):
    """La recommandation de Vinted, écrite en clair. Information seulement."""
    p = re.findall(r"\d+(?:[.,]\d{2})?\s*€", texte or "")
    if len(p) < 3:
        return ""
    return ("Vinted conseille entre %s et %s pour cet article (idéal : %s). C'est son avis, notre prix ne change pas."
            % (p[0], p[2], p[1]))


def centimes(texte):
    """« 58,90 € », « 58.9 » → 5890. None si ce n'est pas un prix."""
    m = re.fullmatch(r"(\d+)(?:[.,](\d{1,2}))?", re.sub(r"[\s€]", "", texte or ""))
    return int(m.group(1)) * 100 + int((m.group(2) or "0").ljust(2, "0")) if m else None


def ecarts(voulu, lu):
    """Compare, À L'IDENTIQUE, ce qu'on voulait écrire à ce que la page affiche. Liste vide = tout a pris."""
    from . import annonce

    def norm(t):
        return " ".join((t or "").replace("\xa0", " ").split()).lower()
    e = []
    for champ in ("titre", "description"):
        if norm(lu.get(champ)) != norm(getattr(voulu, champ)):
            e.append("%s : la page affiche autre chose" % champ)
    if centimes(lu.get("prix")) is None or centimes(lu.get("prix")) != centimes(voulu.prix):
        e.append("prix : %s voulu, %s affiché" % (voulu.prix, lu.get("prix")))
    feuilles = annonce.PREFERENCES_JEANS if voulu.categorie[-1] == "Jeans" else [voulu.categorie[-1]]
    attendus = {"categorie": feuilles, "marque": [voulu.marque], "taille": [voulu.taille], "etat": [voulu.etat],
                "couleur": [voulu.couleur]}
    if voulu.materiau:
        attendus["materiau"] = [voulu.materiau]
    for champ, valeurs in attendus.items():
        if norm(lu.get(champ)) not in [norm(v) for v in valeurs]:
            e.append("%s : « %s » voulu, « %s » affiché" % (champ, " / ".join(valeurs), lu.get(champ)))
    if not voulu.materiau and lu.get("materiau") and not lu["materiau"].startswith("Sélectionne"):
        e.append("matériau : vide voulu, « %s » affiché" % lu["materiau"])
    if not (lu.get("colis_petit") if voulu.colis == "Petit" else lu.get("colis") == voulu.colis):
        e.append("colis : « %s » n'est pas coché" % voulu.colis)
    if lu.get("photos") != len(voulu.photos):
        e.append("photos : %d voulue(s), %s sur la page" % (len(voulu.photos), lu.get("photos")))
    return e


def trouver_fiche(compte, ref):
    """La fiche du compte dont le titre contient tous les mots de `ref` (ou son identifiant exact)."""
    from . import base
    mots = ref.casefold().split()
    with base.connexion() as c:
        lignes = c.execute("SELECT * FROM fiches WHERE compte=? ORDER BY cree_le DESC", (compte,)).fetchall()
    trouves = [dict(l) for l in lignes if l["statut"] not in ("refusee", "ecartee")] if lignes else []
    trouves = [l for l in trouves if l["id"] == ref or all(m in (l["titre"] or "").casefold() for m in mots)]
    if not trouves:
        raise Abandon("aucune fiche ne correspond à « %s »" % ref)
    return next((f for f in trouves if f["statut"] == "prete"), trouves[0])


def photos_de(fiche):
    """Les photos de l'annonce, dans l'ordre A1 : portée de face, à plat de face, à plat de dos."""
    from pathlib import Path
    d = Path(fiche.get("dossier") or "") / "photos"
    return [d / n for n in ("face.png", "plat.png", "plat_dos.png") if (d / n).is_file()]


def remplir(page, a, garde):
    """Verrouille les boutons d'envoi, remplit TOUT, relit TOUT. N'envoie rien. Sert à l'essai et à la vraie publication."""
    from . import annonce
    fo, journal = Formulaire(page), []
    etapes = [("verrou des boutons d'envoi", fo.verrouiller),
              ("photos", lambda: fo.photos(a.photos)),
              ("titre", lambda: fo.texte("title", a.titre)),
              ("catégorie", lambda: fo.categorie(a.categorie, annonce.PREFERENCES_JEANS)),
              ("marque", lambda: fo.marque(a.marque)),
              ("taille", lambda: fo.menu("category-size-single-grid_chips-input", a.taille)),
              ("état", lambda: fo.menu("category-condition-single-list-input", a.etat, fermer="Fait")),
              ("couleur", lambda: fo.cocher("color-select-dropdown-input", "couleur", a.couleur)),
              ("matériau", lambda: fo.cocher("category-material-multi-list-input", "materiau", a.materiau)),
              ("prix", lambda: fo.prix(a.prix)),
              ("colis", lambda: fo.colis(a.colis)),
              ("description", lambda: fo.texte("description", a.description)),
              ("titre (relu)", lambda: fo.texte("title", a.titre))]
    for nom, faire in etapes:
        try:
            ok, detail = faire()
        except Exception as e:
            ok, detail = False, "%s: %s" % (type(e).__name__, str(e)[:150])
        journal.append((nom, ok, detail))
        garde.controler(page)                                  # règle P6 : une vérification arrête tout, tout de suite
        if not ok and nom == "verrou des boutons d'envoi":
            break                                              # sans verrou, on ne touche à rien
    time.sleep(2)
    garde.controler(page)
    lu = fo.relire()
    return {"journal": journal, "lu": lu, "ecarts": ecarts(a, lu),
            "rates": ["%s (%s)" % (n, d) for n, ok, d in journal if not ok]}


def essai(compte, ref, envoyer=None):
    """Règle 7 : remplit tout, relit tout, capture tout, N'ENVOIE RIEN. Renvoie le compte rendu."""
    from . import annonce, base, carte_envoi, chaine, comptes, gardien, prix, redaction
    sortie = config.DATA / "vinted_essai"
    sortie.mkdir(parents=True, exist_ok=True)
    envoyer = envoyer or (lambda texte, photo=None: print(texte, photo or ""))
    chaine.suivre_cartes(compte)                              # une ✏️ validée est d'abord reportée dans la fiche
    f = trouver_fiche(compte, ref)
    validee = carte_envoi.validee(compte, f["id"])            # ce que Yacine a validé ne se réécrit pas
    propre = f if validee else redaction.mettre_aux_regles(f)      # E1/E2 sur une fiche écrite avant ces règles
    if propre["description"] != f["description"] or propre["titre"] != f["titre"]:
        with base.connexion() as c:
            c.execute("UPDATE fiches SET titre=?, description=? WHERE id=? AND compte=?",
                      (propre["titre"], propre["description"], f["id"], compte))
    a_prix = prix.article(f["id"], f["compte"])
    a = annonce.depuis_fiche(propre, a_prix["prix"] if a_prix else None, photos_de(f))
    a = validee or a             # une carte validée passe avant la fiche (règle P9)
    problemes = a.problemes() + ["fiche : " + d for d in propre.get("doutes", [])]
    if problemes:
        envoyer(comptes.etiquette(f) + "\n🧪 Essai Vinted ARRÊTÉ avant d'ouvrir le formulaire (rien n'est envoyé) :\n• " + "\n• ".join(problemes))
        return {"ok": False, "problemes": problemes}
    garde = gardien.Gardien(compte)
    with garde.page_de_vente() as page:                       # règle P6 : arrêt immédiat si la page n'est pas normale
        r = remplir(page, a, garde)
        journal, lu, ecarts_, rates = r["journal"], r["lu"], r["ecarts"], r["rates"]
        lu["conseil_vinted"] = page.evaluate("() => { const t = document.body.innerText; const i = t.indexOf('Recommandation de prix');"
                                             " return i < 0 ? '' : t.slice(i, i + 160).replace(/\\s+/g, ' '); }")
        bloques = page.evaluate("() => window.__clics_bloques || 0")
        toujours_la = "/items/new" in page.url
        page.evaluate("() => window.scrollTo(0, 0)")
        haut = sortie / ("%s_haut.png" % compte)
        page.screenshot(path=str(haut))
        tout = sortie / ("%s_formulaire.png" % compte)
        page.screenshot(path=str(tout), full_page=True)
    bon = not rates and not ecarts_ and toujours_la and bloques == 0
    lignes = [comptes.etiquette(f), "🧪 Essai Vinted SANS PUBLIER — %s" % a.titre,
              "Pour la modifier : écris « annonce %s »." % f["id"][-4:], "",
              "Rien n'a été envoyé : « Mettre en ligne » et « Sauvegarder le brouillon » étaient bloqués.", ""]
    lignes += ["%s %s%s" % ("✅" if ok else "❌", n, (" : " + d) if d else "") for n, ok, d in journal]
    lignes += ["", "Relu sur la page : catégorie « %s », marque « %s », taille « %s », état « %s », couleur « %s », "
               "matériau « %s », prix « %s », colis : %s, photos vues : %s" % (
                   lu.get("categorie"), lu.get("marque"), lu.get("taille"), lu.get("etat"), lu.get("couleur"),
                   lu.get("materiau"), lu.get("prix"), lu.get("colis") or ("Petit" if lu.get("colis_petit") else "AUCUN"), lu.get("photos"))]
    if conseil_prix(lu.get("conseil_vinted")):
        lignes += ["", "ℹ️ " + conseil_prix(lu["conseil_vinted"])]
    if ecarts_:
        lignes += ["", "⚠️ Champs qui n'ont pas pris :"] + ["• " + e for e in ecarts_]
    lignes += ["", "👍 Tout a pris : le formulaire serait prêt à partir." if bon else
               "👎 Pas prêt : en vrai, cette annonce ne serait PAS envoyée."]
    envoyer("\n".join(lignes), photo=str(haut))
    envoyer(comptes.etiquette(f) + "\n🧪 Le formulaire en entier (essai, rien n'est publié).", photo=str(tout))
    return {"ok": bon, "journal": journal, "lu": lu, "ecarts": ecarts_}


def _telegram_vers_yacine():
    from . import base, envoi
    from .telegram import Telegram
    tg = Telegram(config.JETON_TELEGRAM.read_text().strip())
    chat = base.membre(config.ADMIN)["chat_id"]
    return lambda texte, photo=None: envoi.envoyer(tg, chat, texte, "reponse", photo=photo)


def _principal():
    if len(sys.argv) >= 4 and sys.argv[1] == "essai":
        try:
            r = essai(sys.argv[2], " ".join(sys.argv[3:]), envoyer=_telegram_vers_yacine())
        except Abandon as e:
            sys.exit("❌ %s" % e)
        for n, ok, d in r.get("journal", []):
            print("  %s %s %s" % ("ok " if ok else "RATÉ", n, d))
        print("Essai :", "tout a pris" if r["ok"] else "pas prêt", r.get("ecarts") or r.get("problemes") or "")
        return
    if len(sys.argv) != 3 or sys.argv[1] not in ("carte", "details"):
        sys.exit("Usage : python -m pilote.vinted carte|details <compte>  ·  essai <compte> <mots du titre>")
    if sys.argv[1] == "carte":
        c = cartographier(sys.argv[2])
        print("État :", c["etat"], "·", c["url"])
        print("%d champs lus" % len(c.get("champs", [])))
    else:
        c = cartographier_details(sys.argv[2])
        for e in c.get("journal", []):
            print(e["etape"], "·", {k: v for k, v in e.items() if k in ("trouve", "choix", "erreur", "boutons_neutralises",
                                                                       "clics_bloques_sur_les_boutons_d_envoi")})


if __name__ == "__main__":
    _principal()
