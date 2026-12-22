"""Utilisé par le raccourci du Bureau pour brancher Telegram, sans jamais afficher le jeton.

  python -m pilote.brancher jeton            (jeton lu sur l'entrée standard)
  python -m pilote.brancher lien yacine      (lien secret à usage unique)
  python -m pilote.brancher attendre yacine  (attend que la personne ait ouvert le lien)
"""
import os
import re
import sys
import time

from . import base, config
from .telegram import ErreurTelegram, Telegram


def enregistrer(jeton):
    if not re.fullmatch(r"\d{6,}:[A-Za-z0-9_-]{30,}", jeton):
        sys.exit("Ce n'est pas un jeton Telegram complet. Rien n'a été enregistré.")
    try:
        robot = Telegram(jeton).appel("getMe")["username"]
    except ErreurTelegram as e:
        sys.exit("Telegram refuse ce jeton (%s). Rien n'a été enregistré." % e)
    config.SECRETS.mkdir(parents=True, exist_ok=True)
    temporaire = config.JETON_TELEGRAM.with_suffix(".tmp")
    if temporaire.exists():
        temporaire.unlink()
    with os.fdopen(os.open(str(temporaire), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(jeton)
    temporaire.replace(config.JETON_TELEGRAM)
    base.ecrire("robot", robot)
    print("Jeton accepté et rangé : @%s" % robot)


def main():
    os.umask(0o077)
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "jeton":
        enregistrer(sys.stdin.read().strip())
    elif action == "lien":
        print("https://t.me/%s?start=%s" % (base.lire("robot"), base.inviter(sys.argv[2], 15)))
    elif action == "attendre":
        for _ in range(300):
            if not base.invitation_en_cours(sys.argv[2]):
                break
            time.sleep(1)
        sys.exit(0 if base.membre(sys.argv[2]) and not base.invitation_en_cours(sys.argv[2]) else 1)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
