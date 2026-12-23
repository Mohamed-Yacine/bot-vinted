"""Petit client Telegram, sans dépendance. Le jeton n'apparaît jamais dans les erreurs."""
import json
import mimetypes
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


class ErreurTelegram(Exception):
    def __init__(self, code, message, attendre=0):
        super().__init__("Telegram %s : %s" % (code, message))
        self.code, self.message, self.attendre = code, message, attendre


class Telegram:
    def __init__(self, jeton):
        self._racine = "https://api.telegram.org/bot%s/" % jeton
        self._jeton = jeton

    def appel(self, methode, photo=None, delai=30, **params):
        for essai in (1, 2):
            try:
                return self._appel(methode, photo, delai, params)
            except ErreurTelegram as e:
                if e.code == 429 and essai == 1 and e.attendre <= 30:
                    time.sleep(e.attendre + 1)
                    continue
                raise

    def telecharger(self, fichier_id, destination, delai=60):
        """Une photo reçue. Son adresse contient le jeton : elle n'apparaît dans aucune erreur."""
        chemin = self.appel("getFile", file_id=fichier_id)["file_path"]
        try:
            with urllib.request.urlopen("https://api.telegram.org/file/bot%s/%s" % (self._jeton, chemin), timeout=delai) as r:
                Path(destination).write_bytes(r.read())
        except OSError as e:
            raise ErreurTelegram(getattr(e, "code", 0) or 0, "photo pas téléchargée (%s)" % type(e).__name__) from None

    def _appel(self, methode, photo, delai, params):
        if photo:
            limite = uuid.uuid4().hex
            corps = b""
            for cle, v in params.items():
                v = v if isinstance(v, str) else json.dumps(v)
                corps += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (limite, cle, v)).encode()
            genre = mimetypes.guess_type(photo)[0] or "application/octet-stream"
            corps += ('--%s\r\nContent-Disposition: form-data; name="photo"; filename="photo%s"\r\nContent-Type: %s\r\n\r\n'
                      % (limite, Path(photo).suffix, genre)).encode()
            corps += Path(photo).read_bytes() + ("\r\n--%s--\r\n" % limite).encode()
            entete = "multipart/form-data; boundary=" + limite
        else:
            corps, entete = json.dumps(params).encode(), "application/json"
        requete = urllib.request.Request(self._racine + methode, corps, {"Content-Type": entete})
        try:
            with urllib.request.urlopen(requete, timeout=delai) as r:
                return json.load(r)["result"]
        except urllib.error.HTTPError as e:
            try:
                d = json.load(e)
            except ValueError:
                d = {}
            raise ErreurTelegram(e.code, d.get("description", "erreur"),
                                 d.get("parameters", {}).get("retry_after", 0)) from None
        except (OSError, ValueError) as e:
            raise ErreurTelegram(0, "réseau : " + str(e).replace(self._jeton, "***")) from None
