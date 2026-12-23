"""Petit client de l'API locale d'AdsPower (sur le serveur). Sans dépendance. La clé n'apparaît jamais.

Doc : https://localapi-doc-en.adspower.com — clé en en-tête « Authorization: Bearer … »,
2 requêtes par seconde au plus : on attend 0,6 s entre deux appels.
"""
import json
import logging
import threading
import time
import urllib.parse
import urllib.request

from . import config


journal = logging.getLogger("pilote")


class ErreurAdsPower(Exception):
    pass


_verrou = threading.Lock()
_dernier = [0.0]


def _cle():
    try:
        return config.CLE_ADSPOWER.read_text().strip()
    except OSError:
        raise ErreurAdsPower("clé API AdsPower absente (%s)" % config.CLE_ADSPOWER.name) from None


def appel(chemin, params=None, corps=None, delai=60):
    with _verrou:
        attente = 0.6 - (time.time() - _dernier[0])
        if attente > 0:
            time.sleep(attente)
        url = config.ADSPOWER_API + chemin + ("?" + urllib.parse.urlencode(params) if params else "")
        entetes = {"Authorization": "Bearer " + _cle()}
        data = None
        if corps is not None:
            data, entetes["Content-Type"] = json.dumps(corps).encode(), "application/json"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, entetes), timeout=delai) as r:
                d = json.loads(r.read().decode())
        except (OSError, ValueError) as e:
            raise ErreurAdsPower("AdsPower ne répond pas (%s)" % type(e).__name__) from None
        finally:
            _dernier[0] = time.time()
    if d.get("code") != 0:
        raise ErreurAdsPower("AdsPower refuse : %s" % str(d.get("msg"))[:200])
    return d.get("data") or {}


def profils():
    return appel("/api/v1/user/list", {"page": 1, "page_size": 100}).get("list", [])


def creer_profil(nom, proxy):
    """proxy : dict(type, hote, port, utilisateur, mot_de_passe). Langue et fuseau français."""
    return appel("/api/v1/user/create", corps={
        "name": nom, "group_id": "0",
        "user_proxy_config": {"proxy_soft": "other", "proxy_type": proxy["type"], "proxy_host": proxy["hote"],
                              "proxy_port": str(proxy["port"]), "proxy_user": proxy["utilisateur"],
                              "proxy_password": proxy["mot_de_passe"]},
        "fingerprint_config": {"automatic_timezone": "0", "timezone": "Europe/Paris",
                               "language_switch": "0", "language": ["fr-FR", "fr"], "webrtc": "disabled"},
    })["id"]


def ouvrir(user_id):
    """Ouvre le profil (visible sur l'écran du serveur) et renvoie l'adresse CDP pour s'y brancher."""
    d = appel("/api/v1/browser/start", {"user_id": user_id, "open_tabs": "1", "ip_tab": "0"}, delai=120)
    return d["ws"]["puppeteer"]


def fermer(user_id):
    """Pour une réparation à la main seulement : le bot ne ferme jamais un profil (tests/test_verifications.py)."""
    try:
        appel("/api/v1/browser/stop", {"user_id": user_id})
    except ErreurAdsPower as e:
        journal.warning("profil %s pas fermé : %s", user_id, e)


def lire_proxy(fichier):
    """Une ligne : type://utilisateur:motdepasse@hote:port (type = http ou socks5)."""
    ligne = fichier.read_text().strip()
    u = urllib.parse.urlparse(ligne)
    if u.scheme not in ("http", "https", "socks5") or not u.hostname or not u.port:
        raise ErreurAdsPower("le fichier proxy n'a pas la forme type://utilisateur:motdepasse@hote:port")
    return {"type": u.scheme, "hote": u.hostname, "port": u.port,
            "utilisateur": urllib.parse.unquote(u.username or ""), "mot_de_passe": urllib.parse.unquote(u.password or "")}
