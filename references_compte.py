"""Crée les références d'un compte Vinted : modèle, chambre, parquet, fiche, photo de profil.

Se lance sur le Mac (Codex y est connecté au compte ChatGPT) :
  .venv/bin/python references_compte.py vittoria_nike
  .venv/bin/python references_compte.py eden preparer     (fabrique les propositions, sans rien envoyer)

1. Fabrique 3 propositions (personne.png, chambre.png, parquet.png, fiche.txt) dans comptes/<nom>/propositions/.
2. Les envoie sur le serveur et crée une carte Telegram ✅ / ❌ par proposition.
3. Attend ta réponse. La proposition validée devient comptes/<nom>/references/, les autres sont effacées.
4. Fabrique la photo de profil du compte.

RÈGLE : si comptes/<nom>/references/ existe déjà, le script refuse de tourner (jamais de regénération
sans demande de Yacine). Un compte ne touche jamais au dossier d'un autre compte.
"""
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
SERVEUR = "bot@77.42.120.58"
DISTANT = "/opt/bot-vinted"
MODELE, EFFORT = "gpt-6-luna", "max"

COMMUN_PERSONNE = (
    "Photo simple prise au téléphone, en pied, de la tête aux pieds, debout dans une pièce ordinaire, lumière naturelle. "
    "Une jeune femme FICTIVE de 20 ans environ, taille S/M, sans aucun tatouage, visage naturel peu maquillé. "
    "INSPIRATION (photos jointes, si présentes) : reprends la silhouette galbée, les proportions et la longue crinière "
    "de cheveux ondulés châtain clair avec reflets blonds de la femme des photos. MAIS crée une personne DIFFÉRENTE : "
    "visage nettement différent, elle ne doit pas être reconnaissable comme la femme des photos. "
    "Ne reprends ni le décor, ni les vêtements, ni les objets des photos jointes. "
    "Elle porte un pantalon neutre et un haut basique uni, et des baskets aux pieds (jamais pieds nus). "
    "Aucun logo ni marque lisible. Pas une photo de studio, pas un mannequin de magazine. Format portrait 3:4."
)
COMMUN_CHAMBRE = (
    "Photo prise au téléphone d'une chambre d'étudiante ORDINAIRE en France, en couleur, un peu vécue mais rangée. "
    "Un grand miroir en pied contre le mur, un lit, un parquet en bois bien visible au sol. "
    "Pas un décor de film, aucune marque lisible, aucune affiche d'un vrai artiste, personne dans la pièce. "
    "Lumière ordinaire de la pièce. Format portrait 3:4."
)
STYLES = [
    {"nom": "streetwear",
     "personne": "Style streetwear décontracté, crop top blanc uni.",
     "chambre": "Objets du style : une casquette accrochée, un sac banane sur la chaise, une paire de baskets blanches au sol. Parquet chêne clair.",
     "fiche": "Basiques : crop top blanc, t-shirt ajusté noir, sweat court gris chiné.\n"
              "Chaussures : baskets blanches basses, baskets épaisses grises.\n"
              "Accessoires : casquette noire unie, sac banane noir, ceinture fine noire, petites créoles dorées."},
    {"nom": "sporty",
     "personne": "Style sportswear / gorpcore, débardeur côtelé gris.",
     "chambre": "Objets du style : une veste coupe-vent sur la porte, une gourde sur le bureau, des baskets de running au sol. Parquet chêne miel.",
     "fiche": "Basiques : débardeur côtelé gris, brassière noire couvrante, zip polaire crème.\n"
              "Chaussures : baskets de running grises, baskets rétro beige.\n"
              "Accessoires : sac bandoulière kaki, chouchou, montre simple noire."},
    {"nom": "grunge",
     "personne": "Style grunge vintage Y2K, t-shirt noir délavé uni.",
     "chambre": "Objets du style : une guirlande lumineuse, une veste en jean sur la chaise, des baskets montantes noires au sol. Parquet bois foncé.",
     "fiche": "Basiques : t-shirt noir délavé, débardeur blanc, chemise à carreaux ouverte.\n"
              "Chaussures : baskets montantes noires, baskets basses en toile noire.\n"
              "Accessoires : ceinture cloutée sobre, collier chaîne argent, sac porté épaule noir."},
]

PHOTO_PROFIL = (
    "Photo prise au téléphone par une jeune vendeuse, sans aucun visage ni personne : un pantalon cargo "
    "kaki plié posé sur le parquet de l'image jointe, avec une paire de baskets à côté. Cadrage un peu de "
    "travers, lumière ordinaire de la pièce, léger grain de téléphone. Aucune marque lisible. Format carré.")

# --- Eden (demande de Yacine, 22/12/2026) : homme, visage jamais visible, style japonais / coréen, toujours classe,
# montre au poignet GAUCHE, manches relevées. ---
EDEN_PERSONNE = (
    "Selfie simple pris au téléphone dans un grand miroir en pied, de la tête aux pieds, dans une pièce ordinaire, lumière "
    "naturelle, léger grain de téléphone. Un jeune homme FICTIF de 25 ans environ, environ 1,78 m, mince et élancé, taille M, "
    "sans aucun tatouage, posture droite et détendue, allure soignée et élégante sans effort. "
    "SON VISAGE N'EST JAMAIS VISIBLE : il tient son téléphone de la main DROITE devant son visage, qui est entièrement caché. "
    "Cheveux noirs mi-longs, coiffés avec soin, qui dépassent un peu autour du téléphone. "
    "Ses MANCHES SONT RELEVÉES au milieu des avant-bras. Il porte une MONTRE classique, fine et sobre, au poignet GAUCHE "
    "(comme il se regarde dans le miroir, son bras gauche est du côté GAUCHE de l'image) ; rien au poignet droit. "
    "La main gauche est détendue le long du corps, pouce dans la poche, montre bien visible. "
    "Style vestimentaire japonais / coréen, coupes amples et bien tombées, couleurs sobres. "
    "Le téléphone est un smartphone ordinaire de taille réelle, tenu tout près du visage, plus petit que sa tête et pas plus "
    "grand que sa main (jamais tendu vers le miroir, jamais géant) ; mains normales. Chaussures aux pieds (jamais pieds nus). "
    "Aucun logo ni marque lisible. Pas une photo de studio, pas un mannequin de magazine. Format portrait 3:4."
)
EDEN_CHAMBRE = (
    "Photo prise au téléphone de la chambre ORDINAIRE d'un jeune homme soigné en France, en couleur, vécue mais bien rangée. "
    "Un grand miroir en pied contre le mur, un lit bas, un parquet en bois bien visible au sol. "
    "Pas un décor de film, aucune marque lisible, aucune affiche d'un vrai artiste, personne dans la pièce, personne dans le "
    "miroir. Lumière ordinaire de la pièce. Format portrait 3:4."
)
EDEN_COMMUN = ("Genre : homme\n"
               "Cheveux : noirs mi-longs, soignés, naturels\n"
               "Montre : fine et sobre, toujours au poignet gauche\n"
               "Manches : toujours relevées au milieu des avant-bras\n")
EDEN_STYLES = [
    {"nom": "tokyo minimal",
     "personne": "Tenue : chemise noire ample à col ouvert, pantalon large noir à pinces, derbies noires unies.",
     "chambre": "Objets du style : une chemise noire sur un cintre en bois, une petite lampe en papier, une plante. Murs blancs. "
                "Parquet chêne clair.",
     "fiche": "Basiques : chemise noire ample, t-shirt épais blanc, maille fine anthracite.\n"
              "Chaussures : derbies noires unies, mocassins noirs unis.\n"
              "Aux pieds : derbies noires unies\n"
              "Hauts portés : chemise noire ample, manches relevées | t-shirt blanc épais sous une chemise écrue ouverte, manches "
              "relevées | maille fine anthracite, manches relevées\n"
              "Avec un pantalon noir : t-shirt blanc épais sous une chemise écrue ouverte, manches relevées\n"
              "Accessoires : montre fine à bracelet cuir noir.\n"},
    {"nom": "séoul city boy",
     "personne": "Tenue : chemise oxford bleu clair ample portée ouverte sur un t-shirt blanc épais, pantalon large gris, "
                 "baskets rétro blanc cassé unies.",
     "chambre": "Objets du style : une chaise en bois clair, des livres empilés, une veste beige accrochée. Murs crème. "
                "Parquet chêne miel.",
     "fiche": "Basiques : t-shirt blanc épais, chemise oxford bleu clair, sweat gris chiné.\n"
              "Chaussures : baskets rétro blanc cassé unies, mocassins marron unis.\n"
              "Aux pieds : baskets rétro blanc cassé unies\n"
              "Hauts portés : chemise oxford bleu clair ouverte sur un t-shirt blanc, manches relevées | sweat gris chiné uni, "
              "manches relevées | chemise blanche ample, manches relevées\n"
              "Accessoires : montre ronde en acier.\n"},
    {"nom": "workwear japonais",
     "personne": "Tenue : chemise en chambray indigo ample, pantalon large écru, chaussures en cuir marron unies.",
     "chambre": "Objets du style : une veste indigo sur la porte, un tabouret en bois, une tasse en céramique. Murs blanc cassé. "
                "Parquet bois foncé.",
     "fiche": "Basiques : chemise chambray indigo, t-shirt écru épais, maille marine.\n"
              "Chaussures : chaussures en cuir marron unies, baskets en toile écrues unies.\n"
              "Aux pieds : chaussures en cuir marron unies\n"
              "Hauts portés : chemise chambray indigo, manches relevées | t-shirt écru épais sous une chemise marine ouverte, "
              "manches relevées | maille marine, manches relevées\n"
              "Accessoires : montre à bracelet cuir marron.\n"},
]
EDEN_PROFIL = (
    "Photo prise au téléphone par un jeune homme, sans aucun visage ni personne : un pantalon large noir en velours côtelé "
    "plié posé sur le parquet de l'image jointe, avec une paire de chaussures noires unies et une montre sobre à côté. "
    "Cadrage un peu de travers, lumière ordinaire de la pièce, léger grain de téléphone. Aucune marque lisible. Format carré.")


class Profil:
    """Ce qui change d'un compte à l'autre : la personne, la chambre, les 3 styles, la photo de profil."""
    def __init__(self, personne, chambre, styles, photo_profil, commun=""):
        self.personne, self.chambre, self.styles = personne, chambre, styles
        self.photo_profil, self.commun = photo_profil, commun

    def fiche(self, nom, style):
        return "Compte : %s — style %s\n%s\n%sJamais pieds nus.\n" % (nom, style["nom"], style["fiche"].rstrip("\n"), self.commun)


PROFILS = {"eden": Profil(EDEN_PERSONNE, EDEN_CHAMBRE, EDEN_STYLES, EDEN_PROFIL, EDEN_COMMUN)}


def profil_de(nom):
    return PROFILS.get(nom) or Profil(COMMUN_PERSONNE, COMMUN_CHAMBRE, STYLES, PHOTO_PROFIL)


def dire(texte):
    print("\n▶ " + texte, flush=True)


def codex_image(description, fichier, photo=None, photos=()):
    """Fait une image avec Codex (compte ChatGPT). 2 essais maximum."""
    rel = fichier.relative_to(DOSSIER)
    for essai in (1, 2):
        cmd = ["codex", "exec", "-m", MODELE, "-c", 'model_reasoning_effort="%s"' % EFFORT, "-C", str(DOSSIER),
               "-s", "workspace-write", "--skip-git-repo-check", "--color", "never"]
        for ph in ([photo] if photo else []) + list(photos):
            cmd += ["-i", str(ph)]
        consigne = ("Génère une image : %s\nEnregistre-la en PNG exactement ici : %s\n"
                    "Ne modifie aucun autre fichier. Réponds seulement OK quand c'est fait." % (description, rel))
        # La consigne passe par l'entrée standard : avec -i, Codex prendrait sinon la consigne pour une image.
        subprocess.run(cmd, cwd=DOSSIER, input=consigne, text=True, stdout=subprocess.DEVNULL)
        if fichier.is_file():
            return
        print("  (essai %d raté, je réessaie)" % essai)
    sys.exit("Codex n'a pas réussi à faire %s. Rien n'a été envoyé." % rel)


def ssh(commande):
    r = subprocess.run(["ssh", SERVEUR, commande], capture_output=True, text=True, timeout=120)
    if r.returncode:
        sys.exit("Le serveur a refusé : %s" % r.stderr.strip()[-300:])
    return r.stdout.strip()


def planche(dossier):
    """Assemble personne + chambre + parquet en une seule image pour la carte."""
    from PIL import Image
    imgs = [Image.open(dossier / n).convert("RGB") for n in ("personne.png", "chambre.png", "parquet.png")]
    h = 900
    imgs = [i.resize((int(i.width * h / i.height), h)) for i in imgs]
    out = Image.new("RGB", (sum(i.width for i in imgs) + 20 * (len(imgs) - 1), h), "white")
    x = 0
    for i in imgs:
        out.paste(i, (x, 0))
        x += i.width + 20
    out.save(dossier / "planche.jpg", quality=88)


def main():
    seulement_preparer = sys.argv[2:] == ["preparer"]
    if len(sys.argv) != 2 + seulement_preparer or not re.fullmatch(r"[a-z0-9_]+", sys.argv[1]):
        sys.exit("Usage : .venv/bin/python references_compte.py <nom_du_compte> [preparer]  (minuscules, chiffres, _)")
    nom = sys.argv[1]
    profil = profil_de(nom)
    compte = DOSSIER / "comptes" / nom
    refs = compte / "references"
    if refs.exists():
        sys.exit("Les références de %s existent déjà. On ne les regénère JAMAIS sans demande de Yacine." % nom)
    if not shutil.which("codex"):
        sys.exit("Codex introuvable sur ce Mac.")
    try:
        import PIL  # noqa
    except ImportError:
        dire("J'installe l'outil qui assemble les images (Pillow) dans .venv.")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
        with open(DOSSIER / "requirements.txt", "w") as f:
            subprocess.run([sys.executable, "-m", "pip", "freeze"], stdout=f, check=True)

    dire("Je vérifie que le serveur répond.")
    ssh("test -d %s && echo ok" % DISTANT)

    debut = time.time()
    props = compte / "propositions"

    def proposer(n, s):
        d = props / str(n)
        d.mkdir(parents=True, exist_ok=True)
        dire("Proposition %d/3 (%s) : la modèle." % (n, s["nom"]))
        if not (d / "personne.png").exists():
            insp = sorted((compte / "inspiration").glob("*.jpg"))
            codex_image(profil.personne + " " + s["personne"], d / "personne.png", photos=insp)
        dire("Proposition %d/3 : sa chambre." % n)
        if not (d / "chambre.png").exists():
            codex_image(profil.chambre + " " + s["chambre"], d / "chambre.png")
        dire("Proposition %d/3 : son parquet (même bois que la chambre)." % n)
        if not (d / "parquet.png").exists():
            codex_image("Photo prise au téléphone, vue de dessus, du parquet VIDE de la chambre de l'image jointe : "
                        "exactement le même bois, la même couleur, la même lumière. Rien posé dessus, aucun objet, "
                        "aucun pied. Format portrait 3:4.", d / "parquet.png", photo=d / "chambre.png")
        (d / "fiche.txt").write_text(profil.fiche(nom, s))
        planche(d)

    with ThreadPoolExecutor(3) as ouvriers:               # les 3 propositions en même temps
        for travail in [ouvriers.submit(proposer, n, s) for n, s in enumerate(profil.styles, 1)]:
            travail.result()
    if seulement_preparer:
        return dire("Propositions prêtes dans %s. Rien n'est envoyé." % props)

    dire("J'envoie les 3 propositions sur le serveur et je crée les cartes Telegram.")
    distant = "%s/data/comptes/%s/propositions" % (DISTANT, nom)
    ssh("mkdir -p %s" % distant)
    subprocess.run(["scp", "-q", "-r"] + [str(props / str(n)) for n in (1, 2, 3)] + ["%s:%s/" % (SERVEUR, distant)], check=True)
    # Les anciennes cartes de choix de ce compte encore ouvertes sont refermées.
    ssh("cd %s && .venv/bin/python -c \"from pilote import cartes; [cartes.changer(c['id'],'en_attente','refuse') "
        "for c in cartes.par_statut('en_attente') if c['type']=='modele' and 'compte %s ' in c['texte']]\"" % (DISTANT, nom))
    numeros = {}
    for n, s in enumerate(profil.styles, 1):
        texte = ("Modèle %d/3 pour le compte %s (style %s)\nModèle, chambre, parquet.\n\n%s\n\n"
                 "✅ = je garde celle-ci (les 2 autres seront effacées)  ❌ = non") % (n, nom, s["nom"], s["fiche"])
        out = ssh("cd %s && .venv/bin/python -m pilote.cartes modele %s --photo %s/%d/planche.jpg"
                  % (DISTANT, _q(texte), distant, n))
        numeros[n] = int(re.search(r"(\d+)", out).group(1))

    dire("Cartes envoyées sur Telegram. J'attends ton ✅ (je regarde toutes les 30 secondes).")
    choix = None
    while choix is None:
        time.sleep(30)
        for n, num in numeros.items():
            try:
                st = ssh("cd %s && .venv/bin/python -c \"from pilote import cartes;print(cartes.lire(%d)['statut'])\"" % (DISTANT, num))
            except (SystemExit, subprocess.TimeoutExpired):     # réseau coupé, Mac en veille : on réessaie
                continue
            if st == "valide":
                choix = n
                break

    dire("Tu as choisi la modèle %d. Je la range et j'efface les 2 autres." % choix)
    shutil.copytree(props / str(choix), refs)
    shutil.rmtree(props)
    ssh("cd %s/data/comptes/%s && cp -r propositions/%d references && rm -rf propositions" % (DISTANT, nom, choix))
    for n, num in numeros.items():   # les autres cartes encore ouvertes sont refermées
        if n != choix:
            ssh("cd %s && .venv/bin/python -c \"from pilote import cartes;cartes.changer(%d,'en_attente','refuse')\"" % (DISTANT, num))

    dire("Photo de profil du compte.")
    codex_image(profil.photo_profil, refs / "profil.png", photo=refs / "parquet.png")
    subprocess.run(["scp", "-q", str(refs / "profil.png"), "%s:%s/data/comptes/%s/references/" % (SERVEUR, DISTANT, nom)], check=True)

    minutes = int((time.time() - debut) // 60)
    dire("Terminé en %d min. Coût : 0 € en plus (Codex sur ton abonnement ChatGPT, ça consomme seulement ton quota)."
         % minutes)
    print("Références : %s" % refs)


def _q(texte):
    return "'" + texte.replace("'", "'\\''") + "'"


if __name__ == "__main__":
    main()
