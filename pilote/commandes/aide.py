"""« aide » (et /start) : la liste des mots à taper."""
from . import Commande, registre


class Aide(Commande):
    nom, aide, rang, priorite = "aide", "cette liste", 90, 10

    def reconnait(self, m):
        return () if m.mot == self.nom or m.mots[:1] == ["/start"] else None

    def texte(self, m):
        liste = dict(registre().liste_aide(admin=False))
        if m.admin:
            liste.update(registre().liste_aide(admin=True))
        return ("Tape un de ces mots, tout seul :\n" + "\n".join("• %s : %s" % x for x in liste.items())
                + "\n\nPour tout le reste, écris-moi une phrase : c'est Claude qui te répond.")
