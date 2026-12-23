"""La carte Telegram d'une fiche en doute : l'écrire, la relire, et reporter la réponse dans la fiche.

La carte de contrôle avec les 10 champs Vinted, elle, est dans carte_envoi.py.
"""
import re

from . import cartes, comptes, config, depot_fiches, depot_prix, prix, redaction


def texte_fiche(f, resultat=None):
    lignes = [comptes.etiquette(f), ""] if f.get("id") and f.get("compte") else []
    lignes += [f["titre"], "", f["description"], "",
              "Taille : %s · Couleur : %s · Matière : %s · Marque : %s"
              % (f["taille"], f["couleur"], f["matiere"] or "?", f.get("marque") or config.MARQUE_ANNONCE)]
    try:
        lignes.append(depot_prix.ligne_carte(f["id"], f.get("compte")))
    except prix.PrixInterdit as e:
        lignes.append("💶 " + str(e))
    if resultat:
        lignes.append("📸 %d photo(s) contrôlée(s)%s" % (len(resultat["livrees"]), "".join(
            "\n• non faite : " + n[:200] for n in resultat["non_faites"])))
    if (f.get("mesures") or "").strip():
        lignes.append("📏 Mesures (pour répondre en message, pas dans l'annonce) : " + f["mesures"].strip()[:300])
    if f.get("remarques"):
        lignes.append("ℹ️ " + " · ".join(f["remarques"])[:600])
    return "\n".join(lignes)


def carte_doute(f, texte, photo=None):
    """La carte d'une fiche en doute. Le DOUTE est raccourci s'il est long, jamais l'annonce ; sur une seule ligne."""
    entete = "⚠️ Doute : %s\n\n" % " ".join((f["doute"] or "?").split())[:1000]
    return cartes.creer("fiche", (entete + texte)[:cartes.TEXTE_MAX], photo=photo)


CARTE = re.compile(r"(?:⚠️ Doute : [^\n]*\n\n)?(?:🔖 [^\n]*\n\n)?(?P<titre>[^\n]+)\n\n(?P<description>.*?)\n\nTaille : (?P<taille>[^·\n]+?) · "
                   r"Couleur : (?P<couleur>[^·\n]+?) · Matière : (?P<matiere>[^·\n]+?) · Marque", re.S)


def reporter_correction(f, carte):
    """✏️ validée : le texte corrigé de la carte devient celui de la fiche, prix compris.
    Si quelque chose ne passe pas (illisible, prix sous le plancher, mot interdit), une nouvelle carte dit pourquoi."""
    f, souci = dict(f), None
    m = CARTE.match(carte["texte"])
    if not m:
        souci = "je n'ai pas pu relire ta correction, l'annonce n'a pas changé"
    else:
        f.update({k: v.strip() for k, v in m.groupdict().items()})
        interdits = redaction.phrases_interdites(f["titre"] + "\n" + f["description"])
        if interdits:
            souci = "mots interdits dans ta correction : %s" % ", ".join(sorted(set(interdits)))
        a, p = depot_prix.article(f["id"], f["compte"]), re.search(r"Prix affiché (\d+)(?:[.,](\d{2}))?", carte["texte"])
        voulu = int(p.group(1)) * 100 + int(p.group(2) or 0) if p else None
        if a and voulu and voulu != a["prix"]:
            try:
                depot_prix.fixer_a_la_main(f["id"], voulu, f["compte"])
            except prix.PrixInterdit as e:
                souci = "prix non changé : %s" % e
    f.update(statut="doute" if souci else "prete", doute=souci, carte=None if not souci else f["carte"])
    if souci:
        f["carte"] = carte_doute(f, texte_fiche(f), photo=carte["photo"])
    depot_fiches.changer(f["compte"], f["id"], **{k: f[k] for k in ("titre", "description", "taille", "couleur", "matiere",
                                                                    "statut", "doute", "carte")})


def suivre_cartes(nom):
    """Une fiche « doute » suit la réponse à sa carte : ✅ → prête, ❌ → refusée (elle libère sa place),
    ✏️ → on suit la version corrigée, dont le texte est reporté dans la fiche une fois validée."""
    for f in depot_fiches.fiches(nom, "doute"):
        carte = cartes.lire(f["carte"]) if f["carte"] else None
        while carte and carte["statut"] == "corrige":
            carte = cartes.suivante(carte["id"])
        if not carte:
            continue
        if carte["statut"] == "valide" and carte["id"] != f["carte"]:
            reporter_correction(f, carte)
            continue
        statut = {"valide": "prete", "refuse": "refusee"}.get(carte["statut"])
        if statut:
            depot_fiches.changer(nom, f["id"], statut=statut)
