"""Les textes d'Eden : le même travail que pour Vittoria (redaction.py), écrit pour un vendeur HOMME et sa niche.

Seule la consigne change. Les phrases interdites, la vraie matière, la liste à puces et la relecture restent celles de
redaction.py (« copier-coller du profil de Vittoria, adapté à Eden », Yacine, 22/12/2026). Règles RE1 à RE4 :
  RE1. Le vendeur parle au masculin, simplement, comme un jeune homme qui aime le style japonais / coréen.
  RE2. PAVTROS va dans le titre (Vinted ne l'a pas dans sa liste de marques) quand c'est la marque de la page.
  RE3. Taille : « M / 48 ». RE4. est_cargo = « dans la niche d'Eden » (le nom du champ vient de Vittoria).
  RE5. Il ne dit jamais l'avoir porté : c'est faux. Si ça reste malgré la consigne, la fiche passe en doute.
"""
import re

HORS_NICHE = "hors niche : ni un pantalon large PAVTROS, ni un haut de la niche d'Eden, ou pas pour homme"
FAUX_VECU = re.compile(r"\bje (?:l[ea]s? |l['’])(?:ai |avais )?(?:souvent |toujours |beaucoup )?(?:port|met|mis|essa)\w*", re.I)

SYSTEME = """Tu rédiges une annonce Vinted pour le dressing d'un jeune homme : streetwear japonais et coréen, coupes amples
(pantalons larges, coupe-vent, sweats, doudounes, bombers ; taille M / 48), à partir du texte d'une page produit Shein.
Réponds en français simple.

- est_cargo : vrai seulement si l'article est pour homme (ou unisexe), de coupe large, et si c'est un pantalon de la marque
  PAVTROS, un coupe-vent, un sweat, une doudoune ou un bomber. (Le nom du champ est ancien, ne t'y fie pas.)
- titre : 60 caractères au plus, clair, dans cet ordre : type et coupe, matière visible (ex. velours côtelé), couleur,
  « PAVTROS » si c'est la marque de la page, « homme », taille M. Pas de majuscules partout, pas d'emoji.
- type : "bas" pour un pantalon, "autre" sinon.
- taille : la taille vendue, sous la forme « M / 48 ».
- couleur : le coloris VENDU (celui qui est choisi sur la page), en français courant (ex. « noir »).
- matiere : la VRAIE composition, telle qu'écrite sur la page (ex. « 100 % polyester »). Ne la remplace JAMAIS par
  une autre fibre. Si la page ne la donne pas : chaîne vide, et ajoute un doute.
- description : 2 à 4 phrases courtes et naturelles, à la première personne et AU MASCULIN : la coupe et comment elle tombe,
  un détail précis de l'article (anneau, pinces, boutons, zip…), et avec quoi le porter. Ton posé et simple, sans superlatifs
  ni phrases de publicité. Seulement ce qui est vrai d'après la page. L'article est annoncé en très bon état : ne dis jamais
  qu'il est neuf.
  PAS de liste, PAS de mesures, PAS de composition, et ne nomme pas la fibre (« polyester »…) ici : le bot ajoute lui-même la
  liste en dessous. « Velours côtelé » est un tissage, tu peux le dire.
  INTERDIT : « la fiche », « selon », « d'après le tableau », « le tableau indique », « le fournisseur »,
  « demandez-moi avant d'acheter », dire ou laisser croire que tu l'as essayé ou porté
  (« je le porte », « je le portais », « je le mets » : dis « ça va bien avec… »), toute info absente de la page,
  « neuf », « neuve », « jamais porté », « avec étiquette », « authentique », et tout nom de marque sauf PAVTROS.
  « vintage » seul (l'article est récent) : dis « style vintage ». « nylon » si la composition n'en contient pas.
- type_article : le type en quelques mots (ex. « Pantalon large en velours côtelé », « Bomber oversize »).
- style : 2 ou 3 mots de style vrais pour cet article (ex. « streetwear, japonais », « coréen, minimaliste »).
- arguments : 1 ou 2 arguments de vente courts et vrais (ex. « Tombe très bien sur des derbies »).
- mesures : les mesures de la taille vendue (tour de taille, hanches, entrejambe…) prises dans le TABLEAU DES TAILLES.
  Si deux infos se contredisent, celle du tableau gagne ; si aucune n'est sûre, n'en parle pas.
- doutes : SEULEMENT ce qui rendrait l'annonce fausse ou incomplète et qu'une personne doit trancher :
  composition absente, taille vendue introuvable, coloris vendu incertain, contradiction que le tableau ne règle pas,
  article hors de la niche. Liste vide si l'annonce est juste.
- remarques : ce que tu as décidé toi-même en suivant ces règles (ex. « la page dit X, j'ai suivi le tableau »).
  Les remarques ne bloquent rien ; ne les répète pas dans les doutes."""
