"""Le vrai clic, dans un vrai navigateur, sur une FAUSSE page Vinted servie par ce programme (jamais vinted.fr).

  python outils/essai_bouton.py [chemin de Chrome]
Vérifie : verrou fermé = zéro envoi ; ouvert = exactement UN envoi, jamais le brouillon ; et la lecture du résultat.
"""
import http.server
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from playwright.sync_api import sync_playwright  # noqa: E402
from pilote import publieur, vinted  # noqa: E402

RECUS, REPONSE = [], {}
PAGE = """<!doctype html><body style="height:3000px"><div style="height:1800px">Vends ton article</div>
<form id=f><input data-testid="title--input">
<button type=button data-testid="upload-form-save-draft-button" onclick="envoyer('drafts')">Sauvegarder le brouillon</button>
<button type=submit data-testid="upload-form-save-button"><span>Mettre en ligne</span></button></form>
<script>
async function envoyer(ou) { const r = await fetch('/api/v2/item_upload/' + ou, {method: 'POST', body: '{}'});
  if (r.ok && ou === 'items' && !location.search.includes('reste')) setTimeout(() => location.href = location.search.includes('membre') ? '/member/1' : '/items/42-cargo', 50); }
f.addEventListener('submit', e => { e.preventDefault(); envoyer('items'); });
</script>"""


class Faux(http.server.BaseHTTPRequestHandler):
    def _dire(self, code, corps, type_="text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.end_headers()
        self.wfile.write(corps.encode())

    def do_GET(self):
        self._dire(200, PAGE if "/items/new" in self.path else "<a href='/items/42-cargo' title='Cargo beige'>Cargo beige</a>")

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        RECUS.append(self.path)
        code, corps, attente = REPONSE["r"]
        time.sleep(attente)
        self._dire(code, json.dumps(corps), "application/json")

    def log_message(self, *a):
        pass


def main():
    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Faux)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    url, ok = "http://127.0.0.1:%d/items/new" % serveur.server_port, True

    def verifier(nom, vrai, vu=""):
        nonlocal ok
        ok = ok and bool(vrai)
        print("%s %s %s" % ("✅" if vrai else "❌", nom, vu))

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)

        def ouvrir(suite=""):
            page = nav.new_page(viewport={"width": 1040, "height": 749})
            page.goto(url + suite)
            page.evaluate(vinted.VERROU_BOUTONS, vinted.BOUTONS_INTERDITS)
            RECUS.clear()
            return page

        REPONSE["r"] = (200, {"code": 0, "item": {"id": 42}}, 0)
        page = ouvrir()
        for sel in ("upload-form-save-button", "upload-form-save-draft-button"):
            page.evaluate("s => { const b = document.querySelector(s); b.disabled = false; b.click(); }", '[data-testid="%s"]' % sel)
            page.locator('[data-testid="%s"]' % sel).click(force=True)
        page.focus('[data-testid="title--input"]'), page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        verifier("verrou fermé : clics, clics forcés et Entrée n'envoient rien", RECUS == [], RECUS)

        page = ouvrir()
        b = publieur.BoutonVendre(page)
        b.viser()
        page.wait_for_timeout(300)
        verifier("viser n'envoie rien", RECUS == [], RECUS)
        page.evaluate("document.querySelector('[data-testid=upload-form-save-draft-button]').disabled = false")
        page.locator('[data-testid="upload-form-save-draft-button"]').click(force=True)
        page.wait_for_timeout(300)
        verifier("même ouvert, le brouillon reste bloqué", RECUS == [], RECUS)
        centre = dict(b.centre)
        b.cliquer()
        page.mouse.click(centre["x"], centre["y"])             # un 2e clic, comme un double-clic
        r = b.resultat("Cargo beige", 10)
        verifier("un seul envoi, annonce 42 en ligne", RECUS == ["/api/v2/item_upload/items"] and r[:2] == ("en_ligne", "42"), (RECUS, r))

        for nom, suite, reponse, attendu in (
                ("page qui part vers le dressing", "?membre", (200, {"code": 0}, 0), None),
                ("reste sur la page mais numéro reçu", "?reste", (200, {"item": {"id": 77}}, 0), ("en_ligne", "77")),
                ("réponse lente", "", (200, {"item": {"id": 42}}, 4), ("en_ligne", "42")),
                ("refus clair", "", (422, {"errors": [{"field": "title", "value": "titre trop long"}]}, 0), ("refusee", None)),
                ("vérification (403)", "", (403, {}, 0), ("incertain", None)),
                ("panne Vinted (500)", "", (500, {}, 0), ("incertain", None)),
                ("aucune réponse", "", (200, {"item": {"id": 42}}, 30), ("incertain", None))):
            REPONSE["r"] = reponse
            page = ouvrir(suite)
            b = publieur.BoutonVendre(page)
            b.viser(), b.cliquer()
            r = b.resultat("Cargo beige", 10)
            verifier(nom, len(RECUS) == 1 and (r[:2] == attendu if attendu else r.etat in ("en_ligne", "incertain")), r)

        REPONSE["r"] = (200, {"code": 0, "item": {"id": 42}}, 0)
        page = ouvrir("?reste")
        b = publieur.BoutonVendre(page)
        b.viser()
        centre = dict(b.centre)
        for _ in range(4):
            page.mouse.click(centre["x"], centre["y"])
        page.wait_for_timeout(500)
        verifier("quatre clics de suite sur une page qui reste : un seul envoi", len(RECUS) == 1, RECUS)

        page = ouvrir()
        page.evaluate("document.body.insertAdjacentHTML('beforeend', document.querySelector('[data-testid=upload-form-save-button]').outerHTML)")
        try:
            publieur.BoutonVendre(page).viser()
            verifier("deux boutons d'envoi sur la page", False)
        except publieur.Ratee as e:
            verifier("deux boutons d'envoi sur la page : pas de clic", RECUS == [])

        REPONSE["r"] = (500, {}, 0)
        page = ouvrir("?reste")
        b = publieur.BoutonVendre(page)
        b.viser()
        page.evaluate("fetch('/api/v2/autre_chose/items_vus', {method: 'POST', body: '{}'})")
        page.wait_for_timeout(300)
        verifier("les autres envois de la page ne comptent pas comme l'annonce", b._reponses == [])
        page.evaluate(publieur.FERMER)
        page.locator('[data-testid="upload-form-save-button"]').click(force=True)
        page.wait_for_timeout(300)
        verifier("verrou refermé après une répétition : rien ne part", "/api/v2/item_upload/items" not in RECUS, RECUS)

        page = ouvrir()
        page.evaluate("document.body.insertAdjacentHTML('beforeend', '<div style=\"position:fixed;inset:0;background:#fff\">Fenêtre</div>')")
        try:
            publieur.BoutonVendre(page).viser()
            verifier("fenêtre par-dessus le bouton", False)
        except publieur.Ratee as e:
            verifier("fenêtre par-dessus le bouton : pas de clic", RECUS == [], e)
        nav.close()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
