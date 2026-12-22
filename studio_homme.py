"""Les consignes du studio pour un modèle HOMME (compte Eden, demandes de Yacine du 22/12/2026).

  EH1. Son visage n'est JAMAIS visible, même en partie (plus strict que pour Vittoria : ni bouche, ni menton).
  EH3. Photos portées : du TORSE AUX CHAUSSURES. Le téléphone est tenu à hauteur du visage, donc hors du cadre : jamais visible.
  EH4. LE PLUS IMPORTANT : rien de lisse, rien qui fasse « IA ». Consigne RENDU, vrai grain de capteur (grain.py), 3e contrôle.
  EH2. Toujours classe : style japonais / coréen, manches relevées au milieu des avant-bras, montre au poignet GAUCHE.
       Dans un miroir, son bras gauche est du côté GAUCHE de l'image.
Un compte est « homme » quand sa fiche.txt contient la ligne « Genre : homme ». studio.py choisit alors ces textes.
"""
import re


def est_homme(fiche):
    return re.search(r"^Genre : homme\s*$", fiche, re.M) is not None


ALLURE = (
    "ALLURE (règle EH2) : toujours classe, soigné et décontracté, style japonais / coréen. Ses MANCHES SONT RELEVÉES au milieu "
    "des avant-bras. Il porte une montre fine et sobre au poignet GAUCHE ; dans le miroir, son bras gauche est du côté GAUCHE "
    "de l'image. Rien au poignet droit, aucun bijou, aucun tatouage. "
)
RENDU = (
    "RENDU (règle EH4, LE PLUS IMPORTANT) : ça doit être une vraie photo banale de téléphone de milieu de gamme, prise vite, en "
    "intérieur, sans retouche ni filtre. Grain de capteur visible sur le mur et dans les ombres, piqué moyen, bords un peu mous, "
    "balance des blancs imparfaite, exposition un peu ratée, lumière plate et inégale d'une fenêtre sur le côté. "
    "Matières vraies et irrégulières : peau avec pores, poils et petites veines ; tissu avec faux plis, peluches et poussières ; "
    "bois avec rayures, joints et veines tous différents. "
    "INTERDIT : rendu lisse ou plastique, peau parfaite, HDR, lumière de catalogue ou dorée, contraste de cinéma, flou "
    "artistique, motif répété sur le bois ou le tissu, symétrie parfaite, décor de magazine. "
)
CADRAGE_TORSE = (
    "CADRAGE (règle EH3) : photo prise dans un miroir, SERRÉE, du TORSE AUX CHAUSSURES. Le bord HAUT de l'image coupe son "
    "corps au milieu de la poitrine : on ne voit NI tête, NI cou, NI épaules, NI TÉLÉPHONE. Il tient son téléphone à hauteur du "
    "visage, donc au-dessus du cadre : son bras droit monte et sort de l'image par le haut. Le pantalon remplit au moins les "
    "trois quarts de la hauteur ; les pieds et un peu de sol sont dans le cadre, en bas. Le miroir remplit l'image : on "
    "voit au plus un bout de son cadre. "
)
AMATEUR = (
    "Photo prise au téléphone par le vendeur lui-même dans sa chambre, pour une annonce Vinted. Un peu de travers, pas centrée. "
    + RENDU +
    "Pose naturelle, appui sur une jambe ; la main gauche est dans la poche ou le long du corps, montre visible. "
    "Image 1 = le modèle du compte : même corps, même silhouette, même peau ; seule sa tenue change. "
    "SILHOUETTE : un jeune homme naturel, mince et élancé, environ 1,78 m, taille M, jamais bodybuildé. "
    + ALLURE +
    "Image 2 = sa chambre : même pièce, même parquet, vue de plus près et moins bien rangée, sans son éclairage doré. "
    "SON VISAGE N'EST JAMAIS VISIBLE, même en partie (règle EH1), et son TÉLÉPHONE NON PLUS. "
    "Il porte en haut : %s. Aux pieds : %s (jamais pieds nus). "
    "Ses chaussures sont UNIES : aucune bande décorative, aucun logo, aucune marque reconnaissable. "
    "Le haut ne cache jamais la ceinture du pantalon : il est rentré dedans, ou assez court. "
    "Le pantalon est EXACTEMENT celui de l'image 3 (photo du fournisseur) : %s. "
    "VOLUME ET LONGUEUR (souvent ratés) : mêmes largeurs de jambe que sur l'image 3, à la cuisse, au genou et en bas, sans jamais "
    "les affiner ; le bas tombe aussi bas que sur l'image 3 : si le tissu y casse sur les pieds et couvre les chaussures, il "
    "les couvre ici aussi et on ne voit que leur bout. "
    "De l'image 3 on garde UNIQUEMENT le pantalon : jamais le corps, la tenue, les bijoux, les tatouages, la lumière de studio ni "
    "le décor. Les PETITS DÉTAILS du pantalon sont recopiés à l'identique de l'image 3 : boutons, anneaux, passants, pinces, "
    "coutures, fermetures éclair, cordons, rabats. Jamais de texte, de logo ni d'inscription ajoutés dessus. "
    "Aucun texte, aucun logo, aucune marque lisible. Format portrait 3:4."
)
AMATEUR_DETAIL = (
    "Photo prise au téléphone par le vendeur lui-même dans sa chambre, pour une annonce Vinted, un peu de travers. "
    + RENDU +
    "Image 1 = le modèle du compte (sa peau, sa main). Image 2 = sa chambre, à l'arrière-plan. Aucun visage, aucun téléphone. "
    "Si son haut ou ses chaussures apparaissent : %s ; %s, UNIES, aucune bande décorative, aucun logo. "
    "Le pantalon est EXACTEMENT celui de l'image 3 (photo du fournisseur) : %s. De l'image 3 on garde UNIQUEMENT le "
    "pantalon. Les PETITS DÉTAILS sont recopiés à l'identique : boutons, anneaux, passants, pinces, coutures, fermetures "
    "éclair, cordons, rabats. Aucun texte, aucun logo, aucune marque lisible. Format portrait 3:4."
)
CONSIGNES_VUE = {
    "face": CADRAGE_TORSE + "Il est de face, un peu tourné.",
    "profil": CADRAGE_TORSE + "Même scène que l'image 4 : il s'est juste tourné de profil. On voit bien le côté du pantalon.",
    "dos": CADRAGE_TORSE + "Même scène que l'image 4 : il s'est tourné aux TROIS QUARTS DOS, une épaule vers le miroir ; on voit "
           "surtout l'arrière et le côté du pantalon. Jamais complètement de dos.",
    "detail": "Gros plan pris au téléphone : sa main GAUCHE, montre au poignet, tient le tissu près de la poche ou de la ceinture "
              "pour montrer la matière et les coutures. Rien d'autre du corps que la main et le haut de la cuisse couverte.",
}
PLAT = (
    "Photo prise au téléphone, debout, vue presque de dessus et un peu de biais, par un particulier pressé : le pantalon de "
    "l'image 2 posé SEUL à plat sur le parquet de l'image 1, %s. Il est étalé à la main, PAS symétrique : une jambe un peu plus "
    "ouverte, la ceinture légèrement de travers, des faux plis de tissu plié. Le pantalon entier est dans le cadre, qui est penché. "
    + RENDU +
    "Le parquet garde la couleur et la pose de l'image 1, mais comme un vrai vieux parquet : veines toutes différentes, rayures, "
    "un peu de poussière, un reflet mat de la fenêtre d'un seul côté ; ombre douce sous le tissu. "
    "Rien d'autre : pas de pied, pas de main, pas de chaussure, aucun objet. "
    "Le pantalon est EXACTEMENT celui de l'image 2 : %s. Aucun texte, aucun logo, aucun filigrane. Format portrait 3:4."
)
# Le cadrage est le même pour toutes les photos portées : pas de tirage au sort comme chez Vittoria (règle PH2).
CADRAGE_SERRE, CADRAGE, TELEPHONE = CONSIGNES_VUE["face"] + " ", " ", ""
CHEVEUX = "%.0s"    # rien : la tête n'est jamais dans le cadre

SCENE_PORTEE = ("Vérifie aussi dans B : ni tête, ni visage, ni téléphone visibles ; la photo va du torse aux chaussures ; pas "
                "pieds nus, aucune autre personne, aucun texte ni logo lisible. ")
SCENE_POSSIBLE = ""


def consigne_modele(personne, photo, vue):
    """Le 2e contrôle (règle PH1), au masculin : il ne regarde QUE le modèle et le cadrage, jamais le pantalon."""
    return (
        "Lis ces deux images avec l'outil Read.\nA (le modèle du compte, référence) : %s\n"
        "B (photo fabriquée, vue « %s ») : %s\n"
        "Ne regarde PAS le pantalon. Regarde uniquement la personne de B et vérifie :\n"
        "1. cadrage : la photo commence au torse et va jusqu'aux chaussures ; aucune tête, aucun visage, aucun menton, aucun "
        "TÉLÉPHONE dans l'image (sauf vue « detail » : juste une main et le tissu) ;\n"
        "2. ses mains et ses doigts visibles sont normaux (nombre, forme, position) ;\n"
        "3. sa silhouette est celle de A : jeune homme mince, même gabarit, proportions normales, jamais bodybuildé ;\n"
        "4. ses manches sont relevées et il porte une montre au poignet gauche (dans un miroir, le bras du côté GAUCHE de "
        "l'image) ; rien au poignet droit, aucun tatouage. Si un poignet est caché ou hors du cadre, ce n'est pas un défaut ;\n"
        "5. la pose est naturelle et possible : le bras qui tient le téléphone sort par le haut de l'image.\n"
        "conforme = true seulement si les 5 points sont bons. ecarts = liste courte et précise de ce qui ne va pas."
        % (personne, vue, photo))


def consigne_rendu(photo):
    """Le 3e contrôle (règle EH4) : la photo fait-elle vraie ? Il ne regarde ni la coupe du vêtement ni la personne."""
    return (
        "Lis cette image avec l'outil Read : %s\n"
        "Elle doit ressembler à une photo banale, prise vite au téléphone dans une chambre. Tu es très exigeant. Cherche :\n"
        "1. une peau, un mur ou un tissu lisses comme du plastique ; 2. un motif répété à l'identique sur le bois ou le tissu ; "
        "3. une lumière de catalogue, dorée ou de cinéma ; 4. une mise en scène ou une symétrie trop parfaites ; "
        "5. un objet déformé, qui flotte, ou une ombre impossible.\n"
        "conforme = false seulement si un de ces défauts saute aux yeux sans zoomer. ecarts = le défaut et comment le corriger, "
        "en une ou deux phrases." % photo)
