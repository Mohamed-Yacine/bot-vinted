"""Studio photo : fabrique les photos portées d'un article par la modèle du compte.

Se lance sur le Mac (Codex et Claude y sont connectés) :
  .venv/bin/python studio.py <compte> articles/<article>

articles/<article>/article.json est écrit par Claude APRÈS avoir lu les photos du fournisseur :
  {"titre": "...", "type": "bas", "coupe": "...", "coloris": "...", "controle": "description précise du pantalon",
   "photos": [{"url": "...", "angle": "face|profil|dos|detail", "coloris_vendu": true}]}

LES 4 VERROUS (voir CLAUDE.md, ne jamais les assouplir) :
  a. Une vue n'est faite que si le fournisseur a VRAIMENT photographié cet angle.
  b. Chaque photo est contrôlée par Claude contre la photo du fournisseur ; 3 corrections au plus,
     sinon elle est écartée. Pas de réponse de Claude = photo non livrée.
  c. Pas de titre ou pas de type écrit = rien n'est fabriqué.
  d. Les photos de départ sont toutes dans le coloris vendu, sinon l'article est écarté.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import zlib
from pathlib import Path

import grain
import studio_homme

DOSSIER = Path(__file__).resolve().parent
COMPTES = Path(os.environ.get("STUDIO_COMPTES", DOSSIER / "comptes"))
SERVEUR = "bot@77.42.120.58"
DISTANT = "/opt/bot-vinted"
MODELE, EFFORT = "gpt-6-luna", "max"
COUT_PHOTO_CTS = 0          # Codex passe par l'abonnement ChatGPT : 0 € en plus par photo
CORRECTIONS_MAX = 3         # donc 4 images au plus par vue, refus du générateur compris
CODEX_DELAI = 20 * 60       # secondes pour une image ; au-delà, Codex est figé

# Vues d'un pantalon : (nom, angle fournisseur nécessaire, fond)
VUES = {
    "bas": [("face", "face", "chambre"), ("profil", "profil", "chambre"), ("dos", "dos", "chambre"),
            ("detail", "detail", "chambre"), ("plat", "face", "parquet"), ("plat_dos", "dos", "parquet")],
}
# Règle A1 (vérité terrain d'Adnene, 21/12/2026) : l'annonce = portée de face + à plat de face + à plat de dos.
# Règle A2 : les autres vues (dos, profil, détail portés) ne sont faites que sur demande (argument `vues`).
VUES_ANNONCE = ["plat", "plat_dos"]
MANNEQUIN = False           # règle NM1 (Yacine, 23/12/2026) : plus aucune photo portée fabriquée

AMATEUR = (
    "Photo prise au téléphone par la vendeuse elle-même dans sa chambre, pour une annonce Vinted. "
    "Un peu de travers, jamais pile au centre. "
    "Lumière ordinaire de la pièce ou flash du téléphone, JAMAIS de lumière de studio. Léger grain de téléphone. "
    "Pose naturelle, appui sur une jambe, les deux mains visibles font des choses différentes "
    "(une tient le téléphone, l'autre est dans une poche ou tient le tissu). Petits plis naturels sur le pantalon. "
    "Image 1 = la modèle du compte : même corps, même silhouette, mêmes cheveux ; seule sa tenue change. "
    "SILHOUETTE (règle PH3) : une jeune femme naturelle et féminine, à qui on peut s'identifier ; mince, jamais bodybuildée. "
    "Bras, avant-bras et épaules fins, doux et détendus, jamais musclés : ni veines, ni muscles dessinés. Épaules étroites, "
    "buste normal, jamais en V. "
    "Image 2 = sa chambre : même pièce, même miroir, même parquet, sans la modifier. "
    "SES YEUX NE SONT JAMAIS VISIBLES : visage caché par le téléphone dans le miroir, tourné, ou hors du cadre "
    "(en cadrage serré, seuls la bouche et le menton peuvent apparaître). "
    "Elle porte en haut : %s. Aux pieds : %s (jamais pieds nus). "
    "Ses chaussures sont UNIES : aucune bande décorative, aucun logo, aucune marque reconnaissable (règle B1). "
    "Le pantalon est EXACTEMENT celui de l'image 3 (photo du fournisseur) : %s. "
    "De l'image 3 on garde UNIQUEMENT le pantalon : jamais le visage, le corps, la tenue, les bijoux ni le décor "
    "de la personne qui le porte. On montre le VÊTEMENT, pas le corps : aucun gros plan sur les hanches ou les fesses. "
    "Les PETITS DÉTAILS du pantalon sont recopiés à l'identique de l'image 3 : embouts et couleur des cordons, boutons, "
    "pressions, fermetures éclair, coutures, rabats. Jamais de texte, de logo ni d'inscription ajoutés dessus. "
    "Aucun texte, aucun logo, aucune marque lisible. Format portrait 3:4."
)
# La vue détail est un gros plan : ni miroir, ni pose, ni téléphone visible.
AMATEUR_DETAIL = (
    "Photo prise au téléphone par la vendeuse elle-même dans sa chambre, pour une annonce Vinted, un peu de travers. "
    "Lumière ordinaire de la pièce, JAMAIS de lumière de studio. Léger grain de téléphone. "
    "Image 1 = la modèle du compte (sa peau, sa main). Image 2 = sa chambre, à l'arrière-plan. Aucun visage. "
    "Si son haut ou ses chaussures apparaissent : %s ; %s, UNIES, aucune bande décorative, aucun logo. "
    "Le pantalon est EXACTEMENT celui de l'image 3 (photo du fournisseur) : %s. De l'image 3 on garde UNIQUEMENT le "
    "pantalon. Les PETITS DÉTAILS sont recopiés à l'identique : embouts et couleur des cordons, boutons, pressions, "
    "fermetures éclair, coutures, rabats. Aucun texte, aucun logo, aucune marque lisible. Format portrait 3:4."
)
CONSIGNES_VUE = {
    "face": "Selfie dans le grand miroir en pied de sa chambre, de face : le téléphone tenu devant son visage le cache entièrement.",
    "profil": "Même scène que l'image 4 : elle s'est juste tournée de profil devant le même miroir. On voit bien les poches latérales. "
              "Visage caché par le téléphone ou hors du cadre.",
    "dos": "Même scène que l'image 4 (même miroir, même pièce) : elle s'est tournée aux TROIS QUARTS DOS, pas "
           "complètement de dos : une épaule vers le miroir, on voit surtout l'arrière et le côté du pantalon (poches "
           "arrière, ceinture, bas des jambes). Elle tient toujours son téléphone devant elle, TOURNÉ VERS LE MIROIR, "
           "comme pour la photo de face. Cadrage de la taille aux baskets, le haut de la tête hors du cadre ou caché "
           "par le téléphone. Jamais complètement de dos avec le téléphone tourné à l'opposé du miroir.",
    "detail": "Gros plan pris au téléphone : sa main tient le rabat d'une poche cargo du pantalon pour montrer le tissu, "
              "les coutures et le cordon. Rien d'autre du corps que la main et le haut de la cuisse couverte par le pantalon.",
}
# Règles A4 et A5 : à plat sur le parquet de la chambre, au téléphone, portrait 3:4.
PLAT = ("Photo prise au téléphone par une particulière, vue de dessus, lumière du jour douce : le pantalon de l'image 2 "
        "posé SEUL à plat sur le parquet de l'image 1, %s, jambes bien étalées, bien présenté sans gros plis mais pas "
        "parfait (authentique). Rien d'autre : pas de pied, pas de main, pas de chaussure, aucun objet. "
        "Le pantalon est EXACTEMENT celui de l'image 2 : %s. Aucun texte, aucun logo, aucun filigrane, "
        "pas de fond blanc de studio. Format portrait 3:4.")
COTE_FACE = "côté FACE (le devant visible)"
COTE_DOS = ("retourné, côté DOS (on voit l'arrière : poches arrière, ceinture arrière, empiècements) ; l'image 3 "
            "montre le même pantalon de face, pour la coupe, la couleur et les détails")

# Règle D1 : pour la vue détail, le générateur voit aussi le pantalon en entier.
COMPLET = ("Image 4 = le MÊME pantalon EN ENTIER (photo du fournisseur) : l'image 3 n'en montre qu'un détail. "
           "La coupe, le cordon et le bas des jambes sont EXACTEMENT ceux de l'image 4, sans rien inventer.")

ANGLE_DE_VUE = {vue: angle for vues in VUES.values() for vue, angle, _ in vues}


class VueImpossible(Exception):
    """Une vue qu'on ne fait pas : le texte dit pourquoi (il part tel quel dans « non faite »)."""


def photo_complete(par_angle):
    """La photo du fournisseur qui montre le pantalon EN ENTIER : sa photo de face (règles D1 à D3)."""
    return par_angle.get("face")


def chaussures_aux_pieds(fiche):
    """Règle B3 : la ligne « Aux pieds : » de la fiche du compte, sinon la 1re paire de « Chaussures : »."""
    m = re.search(r"^Aux pieds : (.+)$", fiche, re.M)
    if m:
        return m.group(1).strip()
    return re.search(r"Chaussures : ([^,\n]+)", fiche).group(1).strip()


def haut_porte(fiche, cle, coloris=""):
    """Règle H1 : un haut de la ligne « Hauts portés : a | b | c », choisi selon l'article (stable), sinon le 1er
    « Basiques ». Règle EH5 (Eden) : la ligne « Avec un pantalon noir : … » de la fiche passe avant, si le coloris est noir."""
    m = re.search(r"^Avec un pantalon noir : (.+)$", fiche, re.M)
    if m and re.search(r"\bnoire?s?\b", coloris or "", re.I):
        return m.group(1).strip()
    m = re.search(r"^Hauts portés : (.+)$", fiche, re.M)
    if m:
        hauts = [h.strip() for h in m.group(1).split("|") if h.strip()]
        if hauts:
            return hauts[zlib.crc32(str(cle).encode()) % len(hauts)]
    return re.search(r"Basiques : ([^,\n]+)", fiche).group(1).strip()


# Règle PH1, côté générateur : un téléphone de taille réelle.
TELEPHONE = ("Son téléphone est un smartphone ordinaire de taille réelle, nettement plus petit que son visage, "
             "tenu normalement dans une main aux doigts normaux. ")
# Règle PH2 : une photo portée sur deux, cadrage serré coupé au niveau du nez.
CADRAGE_SERRE = ("Selfie dans le grand miroir en pied de sa chambre, de face. CADRAGE SERRÉ : la photo est coupée au niveau du nez, le haut du visage est hors du cadre (on voit "
                 "au plus la bouche et le menton, jamais les yeux). Elle tient son téléphone à hauteur de poitrine, "
                 "incliné vers le bas vers le miroir. Le pantalon est bien visible jusqu'aux baskets. ")
CADRAGE = " Cadrage de la taille jusqu'aux baskets. "
CHEVEUX = " SES CHEVEUX (cette description passe avant les images jointes, dont les cheveux font artificiels) : %s."
VUES_PORTEES = ("face", "profil", "dos", "detail")


def cadrage_serre(cle):
    """Règle PH2 : une photo portée sur deux, choix stable par article."""
    return zlib.crc32(("cadrage:" + str(cle)).encode()) % 2 == 0


def reference_modele(refs):
    """Règle PH4 : le contrôle compare à la silhouette validée par Yacine, sinon à la photo de la modèle."""
    return refs / "silhouette.png" if (refs / "silhouette.png").is_file() else refs / "personne.png"


def cheveux_de(fiche):
    """Règle CH1 : la ligne « Cheveux : … » de la fiche du compte, sinon rien."""
    m = re.search(r"^Cheveux : (.+)$", fiche, re.M)
    return m.group(1).strip() if m else ""


def images_de_vue(vue, refs, par_angle, desc, haut, baskets, face_faite, cle="", cheveux="", homme=False):
    """Consigne et images données au générateur pour une vue. VueImpossible si la vue ne doit pas être faite."""
    angle = ANGLE_DE_VUE[vue]
    if angle not in par_angle:                                   # verrou a
        raise VueImpossible("le fournisseur n'a pas de photo %s" % angle)
    source = par_angle[angle]
    t = studio_homme if homme else sys.modules[__name__]         # les consignes au féminin (ici) ou au masculin
    if vue == "plat":
        return t.PLAT % (COTE_FACE, desc), [refs / "parquet.png", source]
    if vue == "plat_dos":
        complete = photo_complete(par_angle)
        if not complete:
            raise VueImpossible("pas de photo complète du pantalon chez le fournisseur, la coupe ne peut pas "
                                "être vérifiée (règle D3)")
        return t.PLAT % (COTE_DOS, desc), [refs / "parquet.png", source, complete]
    if vue == "detail":
        complete = photo_complete(par_angle)
        if not complete:                                         # règle D3
            raise VueImpossible("pas de photo complète du pantalon chez le fournisseur, la coupe ne peut pas "
                                "être vérifiée (règle D3)")
        return (t.CONSIGNES_VUE[vue] + " " + t.AMATEUR_DETAIL % (haut, baskets, desc) + " " + COMPLET,      # règle D1
                [refs / "personne.png", refs / "chambre.png", source, complete])
    serre = vue == "face" and cadrage_serre(cle)
    cadrage = t.CADRAGE_SERRE if serre else (t.CONSIGNES_VUE[vue] + t.CADRAGE)
    consigne = (cadrage + t.TELEPHONE
                + t.AMATEUR % (haut, baskets, desc))
    images = [refs / "personne.png", refs / "chambre.png", source]
    if vue in ("profil", "dos"):
        if not face_faite:
            raise VueImpossible("la photo de face n'a pas été validée, la scène ne peut pas être reprise")
        images.append(face_faite)
    if (refs / "silhouette.png").is_file():                      # règle PH4 : la silhouette validée par Yacine
        images.append(refs / "silhouette.png")
        consigne += (" La DERNIÈRE image jointe = sa SILHOUETTE VALIDÉE : reprends exactement ce corps-là, la finesse de ses "
                     "bras, de ses avant-bras, de ses épaules et de sa taille. N'en reprends ni son pantalon, ni son haut, "
                     "ni sa pose.")
    if cheveux:
        consigne += t.CHEVEUX % cheveux.rstrip(".")
    return consigne, images


def references_controle(vue, angle, par_angle):
    """Règle D2 : la photo du même angle, plus la photo complète si c'en est une autre."""
    refs = [par_angle[angle]]
    complete = photo_complete(par_angle)
    if complete and complete not in refs:
        refs.append(complete)
    return refs


SCHEMA_CONTROLE = {"type": "object", "additionalProperties": False, "required": ["conforme", "ecarts"],
                   "properties": {"conforme": {"type": "boolean"}, "ecarts": {"type": "string"}}}


def dire(t):
    print("\n▶ " + t, flush=True)


def ssh(cmd):
    r = subprocess.run(["ssh", SERVEUR, cmd], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError("serveur : %s" % r.stderr.strip()[-300:])
    return r.stdout.strip()


def q(t):
    return "'" + t.replace("'", "'\\''") + "'"


class Panne(Exception):
    """Codex est figé ou en panne : inutile d'essayer d'autres photos maintenant, l'article sera repris."""
    arrete_les_photos = True


def codex_image(consigne, fichier, images):
    """Vrai si l'image est faite, faux si le générateur l'a refusée. Panne si Codex est figé ou tombe en erreur."""
    cmd = ["codex", "exec", "-m", MODELE, "-c", 'model_reasoning_effort="%s"' % EFFORT, "-C", str(DOSSIER),
           "-s", "workspace-write", "--skip-git-repo-check", "--color", "never"]
    for im in images:
        cmd += ["-i", str(im)]
    texte = ("Génère une image : %s\nEnregistre-la en PNG exactement ici : %s\n"
             "Ne modifie aucun autre fichier. Réponds seulement OK quand c'est fait."
             % (consigne, fichier.relative_to(DOSSIER)))
    p = subprocess.Popen(cmd, cwd=DOSSIER, stdin=subprocess.PIPE, text=True, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        p.communicate(texte, timeout=CODEX_DELAI)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)                 # Codex ET ce qu'il a lancé
        p.wait()
        if fichier.exists():
            fichier.unlink()                             # peut-être à moitié écrite
        raise Panne("Codex ne répond plus depuis %d min" % (CODEX_DELAI // 60)) from None
    if fichier.is_file():
        return True
    if p.returncode:
        raise Panne("Codex est en panne (code %d ; quota atteint ou déconnecté ?)" % p.returncode)
    return False


def trouver_claude():
    for c in (shutil.which("claude"), Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"),
              Path("/usr/local/bin/claude"), Path.home() / ".claude/local/claude"):
        if c and Path(c).is_file():
            return str(c)
    return None


def env_claude():
    """Sur le serveur, Claude a besoin de son jeton (rangé dans ~/.config, jamais affiché)."""
    env = dict(os.environ)
    jeton = Path(os.environ.get("STUDIO_JETON_CLAUDE", str(Path.home() / ".config" / "claude-oauth-token")))
    if jeton.is_file():
        env["CLAUDE_CODE_OAUTH_TOKEN"] = jeton.read_text().strip()
    return env


# Règle B2 : les chaussures de la modèle ne portent aucune marque.
CONTROLE_CHAUSSURES = ("Regarde aussi ses chaussures : une bande décorative, un logo ou un motif de marque reconnaissable "
                       "(même sans texte) = pas conforme. ")


def consigne_controle(fournisseurs, photo, vue, description, homme=False):
    """Le texte du contrôle (verrou b). Avec une 2e photo du fournisseur, la coupe entière est vérifiée (règle D2)."""
    a = "A (photo du fournisseur) : %s\n" % fournisseurs[0]
    complet = ""
    if len(fournisseurs) > 1:
        a += "C (photo du fournisseur, le pantalon complet) : %s\n" % fournisseurs[1]
        complet = ("A peut ne montrer qu'un détail : la coupe, le cordon et le bas des jambes de B doivent être "
                   "ceux du pantalon complet de C. ")
    if vue.startswith("plat"):
        scene = ("Vérifie aussi que B est une vue à plat : le pantalon seul au sol, aucun pied, aucune main, aucune "
                 "chaussure, aucun autre objet, aucun texte ni logo lisible. ")
    elif homme:
        scene = studio_homme.SCENE_PORTEE + CONTROLE_CHAUSSURES + (
            "C'est un gros plan sur le tissu : seule sa main et le haut de sa cuisse couverte apparaissent. " if vue == "detail"
            else studio_homme.SCENE_POSSIBLE)
    else:
        scene = ("Vérifie aussi dans B : ses yeux ne sont jamais visibles (la bouche et le menton peuvent apparaître quand la "
                 "photo est coupée au nez), pas pieds nus, aucune autre personne, aucun texte ni logo lisible. "
                 + CONTROLE_CHAUSSURES)
        if vue == "detail":
            scene += "C'est un gros plan sur une poche et le tissu : seule sa main et le haut de sa cuisse couverte apparaissent. "
        else:
            scene += ("Pas de gros plan sur hanches ou fesses. Vérifie enfin que la scène est PHYSIQUEMENT POSSIBLE pour une "
                      "femme seule qui se photographie dans un miroir : son téléphone est tourné vers le miroir, même quand "
                      "elle est de trois quarts dos, jamais à l'opposé. ")
    return (
        "Lis ces images avec l'outil Read.\n%sB (photo fabriquée, vue « %s ») : %s\n"
        "Le pantalon vendu : %s\n"
        "Compare le PANTALON de B à celui du fournisseur : coupe et forme, couleur, nombre et place des poches, rabats, "
        "cordons, taille élastique, bas des jambes, nombre de pièces, motifs. %s%s"
        "conforme = true seulement si TOUT est bon. ecarts = liste courte et précise de ce qui ne va pas (vide si conforme)."
        % (a, vue, photo, description, complet, scene))


def consigne_modele(personne, photo, vue):
    """Règle PH1 : ce contrôle-ci ne regarde QUE la modèle, jamais le pantalon."""
    return (
        "Lis ces deux images avec l'outil Read.\nA (la modèle du compte, référence) : %s\n"
        "B (photo fabriquée, vue « %s ») : %s\n"
        "Ne regarde PAS le pantalon. Regarde uniquement la personne de B et vérifie :\n"
        "1. si un téléphone est visible, c'est un smartphone de taille réelle : nettement plus petit que son visage et pas plus grand "
        "que sa main (un téléphone géant ou une tablette = pas conforme) ;\n"
        "2. ses mains et ses doigts sont normaux (nombre, forme, position) ;\n"
        "3. sa silhouette et ses proportions sont celles de A : même corps, même gabarit, hanches et fesses ni "
        "grossies ni exagérées, jambes et bras normaux. Elle doit rester naturelle et féminine : si ses bras, biceps, triceps, "
        "avant-bras ou épaules sont musclés, secs, veinés ou plus épais que sur A, si ses épaules sont larges ou si elle a "
        "un buste en V, c'est non conforme ;\n"
        "4. ses yeux ne sont jamais visibles (cachés par le téléphone ou hors du cadre ; en cadrage serré, la bouche "
        "et le menton peuvent apparaître) ;\n"
        "5. la pose est possible pour une femme seule qui se photographie elle-même (dans un miroir, sauf gros plan de "
        "détail).\n"
        "conforme = true seulement si les 5 points sont bons. ecarts = liste courte et précise de ce qui ne va pas."
        % (personne, vue, photo))


def controler_modele(claude, personne, photo, vue, homme=False):
    """Règle PH1. None = pas de réponse (la photo n'est alors pas livrée)."""
    try:
        r = subprocess.run([claude, "-p", "--model", "sonnet", "--allowedTools", "Read", "--output-format", "json",
                            "--json-schema", json.dumps(SCHEMA_CONTROLE), "--no-session-persistence"],
                           input=(studio_homme if homme else sys.modules[__name__]).consigne_modele(personne, photo, vue), capture_output=True, text=True, timeout=300,
                           cwd=str(photo.parent.parent), env=env_claude())
        d = json.loads(r.stdout)
        s = d.get("structured_output")
        if r.returncode or d.get("is_error") or not isinstance(s, dict) or not isinstance(s.get("conforme"), bool):
            return None
        return s
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def controler_rendu(claude, photo):
    """Règle EH4 : la photo fait-elle vraie ? None = pas de réponse (la photo n'est alors pas livrée)."""
    try:
        r = subprocess.run([claude, "-p", "--model", "sonnet", "--allowedTools", "Read", "--output-format", "json",
                            "--json-schema", json.dumps(SCHEMA_CONTROLE), "--no-session-persistence"],
                           input=studio_homme.consigne_rendu(photo), capture_output=True, text=True, timeout=300,
                           cwd=str(photo.parent.parent), env=env_claude())
        d = json.loads(r.stdout)
        s = d.get("structured_output")
        if r.returncode or d.get("is_error") or not isinstance(s, dict) or not isinstance(s.get("conforme"), bool):
            return None
        return s
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def controler(claude, fournisseurs, photo, vue, description, homme=False):
    """Verrou b (+ règle D2) : Claude compare la photo fabriquée aux photos du fournisseur. None = pas de réponse."""
    consigne = consigne_controle(fournisseurs, photo, vue, description, homme=homme)
    try:
        r = subprocess.run([claude, "-p", "--model", "sonnet", "--allowedTools", "Read", "--output-format", "json",
                            "--json-schema", json.dumps(SCHEMA_CONTROLE), "--no-session-persistence"],
                           input=consigne, capture_output=True, text=True, timeout=300, cwd=str(photo.parent.parent),
                           env=env_claude())
        d = json.loads(r.stdout)
        s = d.get("structured_output")
        if r.returncode or d.get("is_error") or not isinstance(s, dict) or not isinstance(s.get("conforme"), bool):
            return None
        return s
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def planche(photos, sortie):
    from PIL import Image
    imgs = [Image.open(p).convert("RGB") for p in photos]
    h = 800
    imgs = [i.resize((int(i.width * h / i.height), h)) for i in imgs]
    out = Image.new("RGB", (sum(i.width for i in imgs) + 16 * (len(imgs) - 1), h), "white")
    x = 0
    for i in imgs:
        out.paste(i, (x, 0))
        x += i.width + 16
    out.save(sortie, quality=85)


RECADRAGE = {"portee": " RECADRAGE : cadrage plus large, le vêtement seulement, aucun gros plan sur le corps.",
             "plat": " RECADRAGE : photo prise de plus haut, le pantalon entier, seul au sol."}


class Ecarte(Exception):
    """L'article n'entre pas au studio (un verrou l'en empêche)."""


def verifier_entree(nom, refs, art):
    for f in ("personne.png", "chambre.png", "parquet.png", "fiche.txt"):
        if not (refs / f).is_file():
            raise Ecarte("Références du compte %s incomplètes (%s manque)." % (nom, f))
    # Verrou c : pas de texte écrit, pas de séance photo.
    if not str(art.get("titre", "")).strip() or art.get("type") not in VUES:
        raise Ecarte("Titre ou type de l'article manquant : rien n'est fabriqué, 0 € dépensé (verrou c).")
    # Verrou d : toutes les photos de départ dans le coloris vendu.
    if not art.get("photos") or not all(p.get("coloris_vendu") is True for p in art["photos"]):
        raise Ecarte("Une photo de départ n'est pas dans le coloris vendu : article écarté (verrou d).")


def fabriquer(nom, dossier, refs, art, vues=None):
    """La séance photo. `vues` : les vues à faire (par défaut celles de l'annonce, règle A1 ; d'autres sur demande,
    règle A2). Renvoie {livrees, journal, non_faites, generees, cout, minutes, texte}."""
    verifier_entree(nom, refs, art)
    vues = list(vues or VUES_ANNONCE)
    inconnues = [v for v in vues if v not in ANGLE_DE_VUE]
    if inconnues:
        raise Ecarte("Vue inconnue : %s (vues possibles : %s)." % (", ".join(inconnues), ", ".join(ANGLE_DE_VUE)))
    if not MANNEQUIN and set(vues) & set(VUES_PORTEES):
        raise Ecarte("Pas de mannequin : les photos portées ne sont plus fabriquées (règle NM1).")
    claude = trouver_claude()
    if not claude:
        raise Ecarte("Claude introuvable : aucune photo ne peut être contrôlée, donc rien n'est fabriqué (verrou b).")
    fiche = (refs / "fiche.txt").read_text()
    haut = haut_porte(fiche, dossier.name, art.get("coloris"))
    baskets = chaussures_aux_pieds(fiche)
    genre = {"homme": True} if studio_homme.est_homme(fiche) else {}      # rien de changé pour une modèle femme
    desc = art.get("controle") or art["titre"]

    dire("Je télécharge les photos du fournisseur.")
    src = dossier / "fournisseur"
    src.mkdir(exist_ok=True)
    par_angle = {}
    for i, p in enumerate(art["photos"], 1):
        f = src / ("%d_%s.jpg" % (i, p["angle"]))
        if not f.exists():
            req = urllib.request.Request(p["url"], headers={"User-Agent": "Mozilla/5.0"})
            f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
        par_angle.setdefault(p["angle"], f)

    sortie = dossier / "photos"
    sortie.mkdir(exist_ok=True)
    debut, generees = time.time(), 0
    livrees, non_faites, journal = [], [], []
    # Règle A2 : une vue demandée plus tard reprend la scène de la photo de face déjà faite.
    face = sortie / "face.png" if (sortie / "face.png").is_file() and "face" not in vues else None
    for vue, angle, fond in [v for v in VUES[art["type"]] if v[0] in vues]:
        try:
            base_consigne, images = images_de_vue(vue, refs, par_angle, desc, haut, baskets, face, cle=dossier.name,
                                                   cheveux=cheveux_de(fiche), **genre)
        except VueImpossible as e:
            non_faites.append("%s : %s" % (vue, e))
            continue
        fournisseurs = references_controle(vue, angle, par_angle)
        f = sortie / ("%s.png" % vue)
        refus, defauts, ok, controle_txt = 0, [], False, ""
        for essai in range(1, CORRECTIONS_MAX + 2):              # 4 images au plus, quoi qu'il arrive
            dire("Vue %s — essai %d." % (vue, essai))
            if f.exists():
                f.unlink()
            consigne = base_consigne
            if refus:                                            # filtre de contenu : on recule le cadrage
                consigne += RECADRAGE["plat" if vue.startswith("plat") else "portee"]
            if defauts:
                consigne += " CORRECTION OBLIGATOIRE (défauts des versions précédentes) : " + " ; ".join(defauts[-2:])
            generees += 1
            if not codex_image(consigne, f, images):
                refus += 1
                controle_txt = "refusée %d fois par le générateur" % refus
                if refus == 2:
                    break
                continue
            if genre:                                            # règle EH4 : le grain d'un vrai téléphone, AVANT les contrôles
                grain.appliquer(f)
            c = controler(claude, fournisseurs, f, vue, desc, **genre)
            if c is not None and c["conforme"] and vue in VUES_PORTEES:     # règle PH1 : 2e contrôle, la modèle
                c = controler_modele(claude, reference_modele(refs), f, vue, **genre)
                if c is not None and not c["conforme"]:
                    c = {"conforme": False, "ecarts": "MODÈLE : " + c["ecarts"]}
            if genre and c is not None and c["conforme"]:        # règle EH4 : 3e contrôle, la photo fait-elle vraie ?
                c = controler_rendu(claude, f)
                if c is not None and not c["conforme"]:
                    c = {"conforme": False, "ecarts": "RENDU TROP IA : " + c["ecarts"]}
            if c is None:
                controle_txt = "Claude n'a pas répondu : photo non livrée"
                break
            if c["conforme"]:
                ok, controle_txt = True, ("conforme au fournisseur et modèle contrôlée" if vue in VUES_PORTEES
                                          else "conforme au fournisseur")
                break
            controle_txt = c["ecarts"]
            defauts.append(c["ecarts"][:600])
            print("  écart : " + c["ecarts"])
        journal.append({"vue": vue, "livree": ok, "essais": essai, "controle": controle_txt})
        if ok:
            livrees.append(f)
            if vue == "face":
                face = f
        else:
            if f.exists():
                f.rename(f.with_name(vue + "_ecartee.png"))
            non_faites.append("%s : écartée (%s)" % (vue, controle_txt))

    cout = generees * COUT_PHOTO_CTS
    minutes = int((time.time() - debut) // 60)
    # Une vue demandée plus tard s'AJOUTE à la séance de l'annonce, elle ne la remplace pas.
    try:
        avant = json.loads((dossier / "studio.json").read_text())
    except (OSError, ValueError):
        avant = {}
    toutes = [j for j in avant.get("vues", []) if j["vue"] not in vues] + journal
    ordre = [v[0] for v in VUES[art["type"]]]
    toutes.sort(key=lambda j: ordre.index(j["vue"]) if j["vue"] in ordre else len(ordre))
    pas_faites = [n for n in avant.get("non_faites", []) if n.split(" :")[0] not in vues] + non_faites
    (dossier / "studio.json").write_text(json.dumps(
        {"compte": nom, "vues": toutes, "non_faites": pas_faites,
         "images_fabriquees": avant.get("images_fabriquees", 0) + generees,
         "cout_centimes": cout, "minutes": minutes}, ensure_ascii=False, indent=1))

    lignes = ["📸 %s" % art["titre"][:150], "Compte : %s" % nom, ""]
    lignes += ["✅ %s — %s (%d essai%s)" % (j["vue"], j["controle"], j["essais"], "s" if j["essais"] > 1 else "")
               for j in journal if j["livree"]]
    if non_faites:
        lignes += ["", "Vues non faites :"] + ["• " + n for n in non_faites]
    lignes += ["", "Images fabriquées : %d — coût : %.2f € (abonnement ChatGPT) — %d min" % (generees, cout / 100, minutes)]
    texte = "\n".join(lignes)
    print("\n" + texte)
    return {"livrees": livrees, "journal": journal, "non_faites": non_faites, "generees": generees,
            "cout": cout, "minutes": minutes, "texte": texte}


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage : .venv/bin/python studio.py <compte> articles/<article>")
    nom, dossier = sys.argv[1], (DOSSIER / sys.argv[2]).resolve()
    refs = COMPTES / nom / "references"
    try:
        art = json.loads((dossier / "article.json").read_text())
    except (OSError, ValueError):
        art = {}
    try:
        if not art:
            verifier_entree(nom, refs, {})
        r = fabriquer(nom, dossier, refs, art)
    except Ecarte as e:
        sys.exit(str(e))
    livrees, texte, cout = r["livrees"], r["texte"], r["cout"]

    if not livrees:
        sys.exit("\nAucune photo livrée : pas de carte envoyée.")
    planche(livrees, dossier / "planche.jpg")
    dire("J'envoie la carte sur Telegram.")
    distant = "%s/data/comptes/%s/articles/%s" % (DISTANT, nom, dossier.name)
    ssh("mkdir -p %s" % distant)
    subprocess.run(["scp", "-q", str(dossier / "planche.jpg"), str(dossier / "studio.json")] + [str(p) for p in livrees]
                   + ["%s:%s/" % (SERVEUR, distant)], check=True)
    ssh("cd %s && .venv/bin/python -m pilote.cartes studio %s --photo %s/planche.jpg" % (DISTANT, q(texte), distant))
    ssh("cd %s && .venv/bin/python -c \"from pilote import boutique; boutique.noter_studio(%d, %d)\""
        % (DISTANT, len(livrees), cout))
    print("Carte envoyée.")


if __name__ == "__main__":
    main()
