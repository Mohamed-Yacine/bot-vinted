"""Tableau de bord web, joignable seulement par Tailscale, avec mot de passe.

  python -m pilote.tableau               lance le site
  python -m pilote.tableau motdepasse    enregistre le mot de passe lu sur l'entrée standard (empreinte seulement)
"""
import hashlib
import hmac
import ipaddress
import logging
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit
from zoneinfo import ZoneInfo

from . import base, boutique, config
from .boutique import euros, jour, marge, net, total

journal = logging.getLogger("tableau")
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
DUREE_SESSION = 30 * 24 * 3600
PAGES = (("/", "Expéditions"), ("/ventes", "Ventes"), ("/analyse", "Analyse"))

STYLE = """
:root{--fond:#f9f9f9;--carte:#fff;--encre:#191919;--doux:#666;--trait:#e7e7e7;--bleu:#257de0;--alerte:#b3261e}
@media(prefers-color-scheme:dark){:root{--fond:#0b0b0b;--carte:#191919;--encre:#efefef;--doux:#9c9c9c;--trait:#303030;--bleu:#338ced;--alerte:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--fond);color:var(--encre);font:16px/1.45 system-ui,sans-serif}
main{max-width:860px;margin:0 auto;padding:16px 16px 48px}h1{font-size:22px;margin:8px 0 14px}h2{font-size:17px;margin:28px 0 10px}
nav{position:sticky;top:0;z-index:2;background:var(--carte);border-bottom:1px solid var(--trait);display:flex;justify-content:center}
nav a{flex:1;max-width:200px;text-align:center;padding:14px 4px;color:var(--doux);text-decoration:none;border-bottom:3px solid transparent}
nav a.ici{color:var(--encre);font-weight:600;border-color:var(--bleu)}a{color:var(--bleu)}
.carte{background:var(--carte);border:1px solid var(--trait);border-radius:12px;padding:14px;margin-bottom:12px}
.envoi{display:flex;gap:14px}.envoi img,.vide-photo{width:96px;height:120px;object-fit:cover;border-radius:8px;background:var(--trait);flex:none}
.envoi b{font-size:17px}.envoi div{min-width:0;overflow-wrap:anywhere}dl{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;margin:6px 0 0}dt{color:var(--doux)}dd{margin:0}
.urgent{color:var(--alerte);font-weight:600}.doux{color:var(--doux)}.essai{background:var(--trait);border-radius:8px;padding:10px 12px;margin-bottom:14px}
.chiffres{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.chiffres .carte{margin:0;padding:12px}.chiffres strong{display:block;font-size:20px;white-space:nowrap}
.large{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:15px}th,td{padding:8px 10px 8px 0;text-align:left;border-bottom:1px solid var(--trait)}
th{color:var(--doux);font-weight:500}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}th.n{white-space:normal}
@media(max-width:480px){table{font-size:14px}th,td{padding-right:6px}td:first-child{overflow-wrap:anywhere}th:last-child,td:last-child{padding-right:0}}
.barres{display:flex;align-items:flex-end;gap:2px;height:150px;border-bottom:1px solid var(--trait)}
.barres i{flex:1;height:100%;display:flex;align-items:flex-end;justify-content:center;position:relative;outline:0}
.barres i::before{content:"";width:100%;max-width:24px;height:var(--h);background:var(--bleu);border-radius:4px 4px 0 0}
.barres i:hover::after,.barres i:focus::after{content:attr(data-info);position:absolute;bottom:100%;left:50%;transform:translateX(-50%);background:var(--encre);color:var(--carte);font:13px system-ui;padding:5px 8px;border-radius:6px;white-space:nowrap;z-index:1}
.barres i:nth-child(-n+3)::after{left:0!important;transform:none!important}.barres i:nth-last-child(-n+3)::after{left:auto!important;right:0;transform:none!important}
.dates{display:flex;justify-content:space-between;color:var(--doux);font-size:13px;margin-top:4px}
form{max-width:340px;margin:18vh auto 0}input,button{width:100%;font:inherit;padding:12px;border-radius:10px;border:1px solid var(--trait);background:var(--carte);color:var(--encre);margin-top:10px}
button{background:#1b64be;color:#fff;border:0;font-weight:600}pre{white-space:pre-wrap;font:inherit;margin:4px 0 0}
"""


# --- mot de passe et sessions ------------------------------------------------
def _deriver(mot, sel):
    return hashlib.pbkdf2_hmac("sha256", mot.encode(), sel, 600000).hex()


def choisir_mot_de_passe(mot):
    if len(mot) < 10:
        sys.exit("Mot de passe trop court : 10 caractères minimum. Rien n'a été changé.")
    sel = secrets.token_bytes(16)
    config.SECRETS.mkdir(parents=True, exist_ok=True)
    temporaire = config.MOT_DE_PASSE_TABLEAU.with_suffix(".tmp")
    if temporaire.exists():
        temporaire.unlink()
    with os.fdopen(os.open(str(temporaire), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(sel.hex() + ":" + _deriver(mot, sel))
    temporaire.replace(config.MOT_DE_PASSE_TABLEAU)
    with base.connexion() as c:
        c.execute("DELETE FROM reglages WHERE cle LIKE 'session_%'")   # tout le monde doit se reconnecter


def mot_de_passe_juste(mot):
    try:
        sel, attendu = config.MOT_DE_PASSE_TABLEAU.read_text().strip().split(":")
    except (OSError, ValueError):
        return False
    return hmac.compare_digest(_deriver(mot, bytes.fromhex(sel)), attendu)


def _cle_session(jeton):
    return "session_" + hashlib.sha256(jeton.encode()).hexdigest()


def ouvrir_session():
    jeton = secrets.token_urlsafe(32)
    base.ecrire(_cle_session(jeton), str(time.time() + DUREE_SESSION))
    return jeton


def session_valide(jeton):
    return bool(jeton) and float(base.lire(_cle_session(jeton), "0")) > time.time()


class Essais:
    """5 erreurs par appareil en 5 minutes, puis on attend."""
    def __init__(self):
        self._erreurs, self._verrou = defaultdict(list), threading.Lock()

    def bloque(self, ip):
        with self._verrou:
            self._erreurs[ip] = [t for t in self._erreurs[ip] if t > time.time() - 300]
            return len(self._erreurs[ip]) >= 5

    def rate(self, ip):
        with self._verrou:
            self._erreurs[ip].append(time.time())


ESSAIS = Essais()


# --- pages ---------------------------------------------------------------------
def e(x):
    return escape(str(x if x not in (None, "") else "?"))


def cadre(titre, corps, chemin=None, essai=False):
    suite = "?exemple=1" if essai else ""
    nav = "" if chemin is None else "<nav>%s</nav>" % "".join(
        '<a href="%s%s"%s>%s</a>' % (c, suite, ' class="ici" aria-current="page"' if c == chemin else "", n) for c, n in PAGES)
    bandeau = ""
    if chemin is not None:
        bandeau = ('<p class="essai">🧪 Exemples inventés. <a href="%s">Voir les vraies données</a></p>' % chemin if essai else "")
    pied = "" if chemin is None or essai else '<p class="doux"><a href="%s?exemple=1">Voir avec des exemples</a></p>' % chemin
    return ('<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s · Bot Vinted</title><style>%s</style>%s<main><h1>%s</h1>%s%s%s</main></html>'
            % (e(titre), STYLE, nav, e(titre), bandeau, corps, pied))


def page_expeditions(essai):
    blocs = []
    for v in boutique.expeditions(essai):
        reste = (v["date_limite"] or 0) - time.time()
        urgent = v["date_limite"] and reste < boutique.DANGER
        photo = ('<img src="/photo/%s" alt="" loading="lazy">' % quote(v["id"], safe="") if v["photo"] else '<div class="vide-photo"></div>')
        bord = '<a href="/bordereau/%s">Ouvrir le bordereau</a>' % quote(v["id"], safe="") if v["bordereau"] else "pas encore prêt"
        limite = e(jour(v["date_limite"])) + (" ⏰ dépassée" if v["date_limite"] and reste < 0 else " ⏰ moins de 24 h" if urgent else "")
        blocs.append('<article class="carte envoi">%s<div><b>%s</b><dl><dt>Taille</dt><dd>%s</dd><dt>Acheteuse</dt><dd>%s</dd>'
                     '<dt>Dépôt</dt><dd>%s</dd><dt>Avant le</dt><dd%s>%s</dd><dt>Colis</dt><dd>%s</dd><dt>Bordereau</dt><dd>%s</dd>'
                     '<dt>Compte</dt><dd>%s</dd></dl></div></article>' % (
                         photo, e(v["titre"]), e(v["taille"]), e(v["acheteuse"]), e(v["point_depot"]), ' class="urgent"' if urgent else "",
                         limite, "arrivé" if v["colis_le"] else "en attente", bord, e(v["compte"])))
    return "".join(blocs) or '<p class="carte">Rien à envoyer. 🎉</p>'


def _lignes(groupes):
    return "".join('<tr><td>%s</td><td class="n">%d</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (
        e(nom), t["nombre"], euros(t["ca"]), euros(t["net"]), euros(t["marge"]) + ("*" if t["sans_cout"] else "")) for nom, t in groupes)


def _tableau(titre, groupes):
    return ('<div class="large"><table><thead><tr><th>%s<th class="n">Ventes<th class="n">CA<th class="n">Net<th class="n">Marge</tr></thead>'
            '<tbody>%s</tbody></table></div>' % (titre, _lignes(groupes)))


def page_ventes(essai):
    liste = boutique.ventes(boutique.minuit() - timedelta(days=29).total_seconds(), essai)
    t = total(liste)
    corps = '<p class="doux">30 derniers jours. Net = prix payé moins les frais. Marge = net moins le prix d\'achat.</p>'
    corps += '<div class="chiffres">%s</div>' % "".join('<div class="carte"><span class="doux">%s</span><strong>%s</strong></div>' % x for x in (
        ("Chiffre d'affaires", euros(t["ca"])), ("Net", euros(t["net"])), ("Marge", euros(t["marge"]) + ("*" if t["sans_cout"] else ""))))
    if t["sans_cout"]:
        corps += '<p class="doux">* %d vente(s) sans prix d\'achat, non comptées dans la marge.</p>' % t["sans_cout"]
    if not liste:
        return corps + '<p class="carte" style="margin-top:12px">Aucune vente enregistrée pour l\'instant.</p>'
    fuseau = ZoneInfo(config.FUSEAU)
    par_jour, par_compte = defaultdict(list), defaultdict(list)
    for v in liste:
        par_jour[datetime.fromtimestamp(v["vendu_le"], fuseau).date()].append(v)
        par_compte[v["compte"]].append(v)
    aujourdhui = datetime.now(fuseau).date()
    jours = [aujourdhui - timedelta(days=i) for i in range(13, -1, -1)]
    valeurs = [total(par_jour.get(j, []))["ca"] for j in jours]
    haut = max(valeurs) or 1
    corps += '<h2>Chiffre d\'affaires par jour (14 jours)</h2><div class="carte"><p class="doux" style="margin:0 0 34px">Meilleur jour : %s</p><div class="barres" role="img" aria-label="Chiffre d\'affaires par jour, détail dans le tableau">' % euros(max(valeurs))
    corps += "".join('<i tabindex="0" style="--h:%.1f%%" data-info="%s : %s"></i>' % (100 * x / haut, j.strftime("%d/%m"), euros(x)) for j, x in zip(jours, valeurs))
    corps += '</div><div class="dates"><span>%s</span><span>%s</span></div></div>' % (jours[0].strftime("%d/%m"), jours[-1].strftime("%d/%m"))
    corps += "<h2>Par jour</h2>" + _tableau("Jour", [(j.strftime("%d/%m"), total(l)) for j, l in sorted(par_jour.items(), reverse=True)])
    corps += "<h2>Par compte</h2>" + _tableau("Compte", [(c, total(l)) for c, l in sorted(par_compte.items())])
    corps += '<h2>Chaque vente</h2><div class="large"><table><thead><tr><th>Article<th>Date<th class="n">Prix<th class="n">Net<th class="n">Marge</tr></thead><tbody>'
    corps += "".join('<tr><td>%s<br><span class="doux">%s</span></td><td>%s</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (
        e(v["titre"]), e(v["compte"]), e(jour(v["vendu_le"], "%d/%m")), euros(v["prix"]), euros(net(v)), euros(marge(v))) for v in liste)
    return corps + "</tbody></table></div>"


def page_analyse(essai):
    annonces, ventes = boutique.annonces(0, essai), {v["annonce"]: v for v in boutique.ventes(0, essai) if v["annonce"]}
    groupes = defaultdict(list)
    for a in annonces:
        groupes[a["categorie"] or "Sans catégorie"].append(a)
    rangs = []
    for nom, liste in groupes.items():
        vendues = [(a, ventes[a["id"]]) for a in liste if a["id"] in ventes]
        if vendues:
            delai = sum(v["vendu_le"] - a["publiee_le"] for a, v in vendues) / len(vendues) / 86400
            rangs.append((len(vendues), len(liste), nom, delai, total([v for _, v in vendues])))
    corps = "<h2>Ce qui vend</h2>"
    if rangs:
        corps += '<div class="large"><table><thead><tr><th>Catégorie<th class="n">Vendus / publiés<th class="n">Délai moyen<th class="n">Marge</tr></thead><tbody>%s</tbody></table></div>' % "".join(
            '<tr><td>%s</td><td class="n">%d / %d</td><td class="n">%.0f j</td><td class="n">%s</td></tr>' % (e(n), v, p, d, euros(t["marge"]) + ("*" if t["sans_cout"] else ""))
            for v, p, n, d, t in sorted(rangs, key=lambda r: (-r[0], r[2])))
    else:
        corps += '<p class="carte">Pas encore assez de ventes pour le dire.</p>'
    vieilles = [a for a in annonces if a["id"] not in ventes and not a["retiree_le"] and time.time() - a["publiee_le"] > 14 * 86400]
    corps += "<h2>Ce qui ne vend pas (en ligne depuis plus de 14 jours)</h2>"
    if vieilles:
        corps += '<div class="large"><table><thead><tr><th>Article<th class="n">Prix<th class="n">En ligne</tr></thead><tbody>%s</tbody></table></div>' % "".join(
            '<tr><td>%s<br><span class="doux">%s</span></td><td class="n">%s</td><td class="n">%d j</td></tr>' % (
                e(a["titre"]), e(a["compte"]), euros(a["prix"]), (time.time() - a["publiee_le"]) // 86400) for a in vieilles[:50])
    else:
        corps += '<p class="carte">Rien à signaler.</p>'
    corps += "<h2>Consignes par compte</h2>"
    comptes = boutique.comptes(essai)
    return corps + ("".join('<div class="carte"><b>%s</b>%s<pre>%s</pre></div>' % (
        e(c["nom"]), ' <span class="urgent">🔑 arrêté : %s</span>' % e(c["arrete"]) if c["arrete"] else "", e(c["consignes"] or "Aucune consigne.")) for c in comptes)
        or '<p class="carte">Aucun compte enregistré.</p>')


def fichier_autorise(chemin):
    """Seuls les fichiers rangés dans data/ ou images/ peuvent être servis, et seulement images et PDF."""
    if not chemin:
        return None
    p = Path(chemin).resolve()
    racines = [config.DATA.resolve(), (config.DOSSIER / "images").resolve()]
    if p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".pdf") or not p.is_file() or not any(r in p.parents for r in racines):
        return None
    return p


# --- serveur ---------------------------------------------------------------------
class Site(BaseHTTPRequestHandler):
    timeout = 20
    server_version, sys_version = "Bot", ""

    def log_message(self, *a):
        pass

    def _repondre(self, code, corps, genre="text/html; charset=utf-8", **entetes):
        corps = corps.encode() if isinstance(corps, str) else corps
        self.send_response(code)
        for k, v in {"Content-Type": genre, "Content-Length": str(len(corps)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                     "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
                     "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'"}.items():
            self.send_header(k, v)
        for k, v in entetes.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(corps)

    def _autorise(self):
        ip = ipaddress.ip_address(self.client_address[0])
        if ip in TAILSCALE or ip.is_loopback:
            return True
        journal.warning("refusé : %s", ip)
        self._repondre(403, "Interdit.")
        return False

    def _connecte(self):
        c = SimpleCookie(self.headers.get("Cookie", "")).get("session")
        return session_valide(c.value if c else "")

    def _connexion(self, message="", code=200):
        if not config.MOT_DE_PASSE_TABLEAU.exists():
            return self._repondre(503, cadre("Bientôt prêt", "<p>Le mot de passe n'est pas encore choisi. Double-clique sur « Choisir le mot de passe du tableau » sur le Mac.</p>"))
        self._repondre(code, cadre("Bot Vinted", '<form method="post" action="/connexion"><label for="m">Mot de passe</label>'
                                   '<input id="m" name="mot" type="password" autocomplete="current-password" autofocus required>'
                                   '<button>Entrer</button><p class="urgent" role="alert">%s</p></form>' % escape(message)))

    def do_GET(self):
        if not self._autorise():
            return
        if not self._connecte():
            return self._connexion()
        url = urlsplit(self.path)
        essai = "exemple" in parse_qs(url.query)
        pages = {"/": ("Expéditions", page_expeditions), "/ventes": ("Ventes", page_ventes), "/analyse": ("Analyse", page_analyse)}
        if url.path in pages:
            titre, page = pages[url.path]
            return self._repondre(200, cadre(titre, page(essai), url.path, essai))
        morceaux = url.path.split("/")
        if len(morceaux) == 3 and morceaux[1] in ("photo", "bordereau"):
            v = boutique.vente(unquote(morceaux[2]))
            p = fichier_autorise(v[morceaux[1]]) if v else None
            if p:
                return self._repondre(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self._repondre(404, cadre("Introuvable", '<p><a href="/">Retour</a></p>'))

    def do_POST(self):
        if not self._autorise():
            return
        ip = self.client_address[0]
        try:
            taille = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            taille = -1
        if self.path != "/connexion" or not 0 <= taille <= 2000:
            self.close_connection = True
            return self._repondre(400, "Demande refusée.")
        mot = parse_qs(self.rfile.read(taille).decode(errors="replace")).get("mot", [""])[0]
        if ESSAIS.bloque(ip):
            return self._connexion("Trop d'essais. Attends 5 minutes.", 429)
        if not mot_de_passe_juste(mot):
            ESSAIS.rate(ip)
            journal.warning("mot de passe refusé pour %s", ip)
            return self._connexion("Mot de passe incorrect.", 401)
        self._repondre(303, "", Location="/", Set_Cookie="session=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (ouvrir_session(), DUREE_SESSION))


def adresse_tailscale():
    try:
        r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        return r.stdout.split()[0] if r.returncode == 0 and r.stdout.strip() else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    def version():
        return max(f.stat().st_mtime for f in (config.DOSSIER / "pilote").rglob("*.py"))
    depart, ip = version(), adresse_tailscale()
    while not ip:
        time.sleep(5)
        ip = adresse_tailscale()
    site = ThreadingHTTPServer((ip, config.PORT_TABLEAU), Site)
    site.daemon_threads = True
    threading.Thread(target=site.serve_forever, daemon=True).start()
    journal.info("tableau de bord : http://%s:%d", ip, config.PORT_TABLEAU)
    while adresse_tailscale() in (ip, None) and (version() == depart or time.time() - version() < 5):
        time.sleep(10)


if __name__ == "__main__":
    if sys.argv[1:] == ["motdepasse"]:
        choisir_mot_de_passe(sys.stdin.read().strip("\r\n"))
        print("Mot de passe enregistré.")
    else:
        main()
