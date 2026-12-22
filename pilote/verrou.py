"""Un seul programme à la fois, même entre deux programmes différents (fichier verrouillé dans data/).

Le verrou se libère tout seul, même si le programme est tué : il ne peut pas rester coincé."""
import contextlib
import fcntl

from . import config


class Occupe(Exception):
    pass


@contextlib.contextmanager
def un_seul(nom):
    config.DATA.mkdir(parents=True, exist_ok=True)
    with open(str(config.DATA / ("%s.verrou" % nom)), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Occupe("« %s » est déjà utilisé" % nom) from None
        yield
