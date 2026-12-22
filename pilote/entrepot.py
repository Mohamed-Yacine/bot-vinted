"""La taille vendue est-elle en entrepôt UE ? (règles UE1 à UE3, compte Eden, Yacine, 22/12/2026)

Deux sources, lues sur la vraie page : le drapeau que Shein range pour CHAQUE taille, et la phrase affichée après le clic
sur la taille (« est / n'est pas éligible pour Prévue 6-7 j. ouvrés »). Une seule qui dit non = non. Aucune = non.
La ligne « Expédié à partir de SHEIN Entrepôt UE » est nécessaire mais ne suffit pas : elle ne suit pas la taille.
"""
import re

PHRASE_JS = ("() => (document.body.innerText.match(/(La sélection actuelle|Le produit actuellement sélectionné)"
             "[^\\n]*éligible[^\\n]*/) || [''])[0]")
SKU = re.compile(r'"sku_code":"(\w+)","stock":"?\d+"?,"mall_stock":\[[^\]]*?"isSupportQuickShip":(true|false)')


def drapeau(html, taille):
    """Vrai / faux pour cette taille, ou None si la page ne le dit pas."""
    carte = re.search(r'"skuMap":\{(.*?)\}', html)
    if not carte:
        return None
    noms = dict(re.findall(r'"attr_value_id":"(\d+)","attr_value_name":"([^"]+)"', html))
    par_sku = dict(SKU.findall(html))
    for numero, sku in re.findall(r'"Taille__(\d+),":"(\w+)"', carte.group(1)):
        if noms.get(numero, "").strip() == taille and sku in par_sku:
            return par_sku[sku] == "true"
    return None


def expedie_d_europe(html):
    for m in re.finditer("Expédié à partir", html):
        suite = html[m.start():m.start() + 4000].split("Informations et obligations")[0]
        if "Entrepôt UE" in re.sub(r"<[^>]+>", " ", suite):
            return True
    return False


def phrase_dit(phrase):
    if re.search(r"n['’]est pas éligible", phrase or ""):
        return False
    return True if re.search(r"\best éligible", phrase or "") else None


def verdict(html, taille, phrase=""):
    """(True, "") si la taille vendue part d'un entrepôt UE, sinon (False, raison). Pas sûr = non."""
    avis = [a for a in (drapeau(html, taille), phrase_dit(phrase)) if a is not None]
    if False in avis or not expedie_d_europe(html):
        return False, "taille %s pas en entrepôt UE" % taille
    if not avis:
        return False, "impossible de savoir si la taille %s est en entrepôt UE" % taille
    return True, ""
