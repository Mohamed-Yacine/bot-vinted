# Bot Vinted

## Le projet
Bot  — repérage de best-sellers (usage perso) via Pinterest Trends filtrés sur France et UK/US pour anticiper de 2 à 4 semaines.
Claude construit le bot avec Yacine, étape par étape.

## Règles du dossier
- Tous les outils Python s'installent dans `.venv`, jamais ailleurs.
- Après chaque installation, `requirements.txt` est mis à jour
  (`.venv/bin/pip freeze > requirements.txt`).
- Les clés et mots de passe vont uniquement dans `.env`.
  Ce fichier ne se partage jamais et n'est jamais envoyé sur Git.
- `.gitignore` exclut `.env` et `.venv`.

## Où on en est
- Base prête (dossier, .env, .gitignore, requirements.txt vide).
- `.venv` créé avec Python 3.9.6 (Python fourni par macOS).
- Génération d'images : d'abord Kie.ai, abandonné pour Codex CLI (`test_kie.py` supprimé le 21/12/2026).
- Choix retenu : images générées via une discussion Codex CLI (compte ChatGPT, sans API),
  modèle texte `gpt-6-luna`, effort `max` (réglé dans `.codex/config.toml`).
  Script : `generer_image.py` (lance `codex exec`, images dans `images/`).

## Serveur (VPS Hetzner)
- Adresse `77.42.120.58`, utilisateur du bot : `bot` (connexion par clé SSH), code dans `/opt/bot-vinted`.
- Le code part tout seul du Mac vers le serveur. Ne jamais modifier le code sur le serveur.
- Sur le serveur, les données vont dans `data/`, `logs/` ou `images/` (jamais touchés par la synchronisation).
- Les secrets du serveur sont dans `/home/bot/.config/`. Ne jamais les lire ni les afficher.
- Écran du serveur : `http://100.113.36.93:6080/vnc.html`, par Tailscale seulement, mot de passe obligatoire
  (`/home/bot/.config/ecran-mot-de-passe`, choisi par Yacine, jamais affiché).
- L'API AdsPower (port 50325) et le VNC brut (5900) ne répondent qu'au serveur lui-même (service `bot-pare-feu`).

## Pilote Telegram (`pilote/`)
- Bot : @TheAYDVintedBot. Service : `vinted-telegram` (redémarre seul, recharge le code modifié).
- Yacine : technique et finances, administrateur. Adnene : expert produits.
- Qui reçoit quelle carte : `TYPES` dans `pilote/config.py`.
- Yacine reçoit AUSSI les cartes adressées à Adnene, avec les boutons (`COPIE_ADMIN`) : le premier qui répond
  décide, puis la carte se met à jour chez les deux.
- Demander un accord : `pilote.cartes.creer("fiche", texte, photo=...)`, puis lire le statut de la carte.
- Rien n'est envoyé sans carte validée. Une fiche est publiable si elle est validée par carte,
  OU acceptée seule par la chaîne parce qu'elle n'a AUCUN doute (voir section Shein et fiches).

## Alertes : l'essentiel seulement, jamais de spam
- Tout message passe par `pilote/envoi.py` (fonction `envoyer`). Jamais d'appel direct à Telegram ailleurs.
- Ne sonnent que les types de `ALERTES` dans `pilote/config.py` : vente, bordereau, colis, envoi en danger,
  compte arrêté, fabrique à sec, panne. Plus un récap à 21 h (Paris). Le reste : `alertes.noter(...)`, visible avec `tus`.
- Problème : `alertes.signaler(type, texte, cle=...)`, puis toujours `alertes.regler(cle)` quand c'est résolu.
- Une alerte par problème. Un message identique (chiffres mis à part) ne repart pas avant 30 minutes.
- Corriger à la source. Interdit de « corriger » en faisant taire un message, ou en modifiant un test existant.
- Captcha ou compte déconnecté : `boutique.arreter_compte(...)`. On s'arrête sur ce compte, on ne contourne jamais.
  Vérifier `boutique.compte_autorise(nom)` avant toute action sur un compte.
- Bouton « 🔧 Corriger » : `pilote/correcteur.py`. Le Mac reprend ensuite la correction tout seul.

## Tableau de bord
- `http://100.113.36.93:8090`, par Tailscale et avec mot de passe. Service `vinted-tableau`, code `pilote/tableau.py`.
- Ventes, annonces et expéditions passent par `pilote/boutique.py`. Montants en centimes. `essai=1` : exemple, jamais compté.
- Tests : `outils/tests.sh` (`outils/tests.sh frais` va d'abord chercher les dernières vraies pages Shein). Il ÉCHOUE si un seul
  test est sauté : le test des vraies pages l'a été longtemps sans que personne ne le voie (22/12/2026).
- MÉTHODE (décidée par Yacine le 21/12/2026) : pour chaque nouvelle règle, Claude écrit d'abord la liste des
  règles à tester en français simple, Yacine la valide, PUIS Claude écrit les tests, puis le code jusqu'à ce
  qu'ils passent (TDD). Un test existant ne change que si Yacine change la règle (noter pourquoi et la date).
- Pages Shein réelles : le bot garde une copie des pages lues (`data/shein_pages/`, 30 dernières).
  `Recuperer_pages_shein.command` les copie dans `tests/pages/`, testées par `tests/test_pages_reelles.py`.

## Façon de coder (DEV1–DEV8, 23/12/2026 : méthode d'un développeur senior, ami de Yacine, adaptée à ce bot)
L'idée : séparer CE QUE fait le bot (ses règles) de COMMENT il le fait (Vinted, Shein, Telegram, base, Claude, Codex, heure).
Le jour où Vinted change sa page, aucune règle ne bouge ; le jour où Yacine change une règle, aucune page ne bouge.
- DEV1. QUI FAIT QUOI (pas de nouveaux dossiers : ces rôles existent déjà ; tout nouveau fichier est ajouté ici) :
  - Règles (le cœur) : `prix`, `style`, `annonce`, `champs`, `comptes`, `entrepot`, `rythme`, `limites_shein`, `redaction`,
    `redaction_eden`, `calendrier` (jour et heure de Paris).
  - Actions (ce que Yacine demande) : `chaine` (chercher), `seance_photo` (photos d'une fiche), `carte_fiche` (carte d'une fiche en doute),
    `carte_envoi` (contrôler), `publication` et `publieur` (publier), `controle_prix`, `recalage` (rythme des prix), `stock` (retrouver
    une fiche), `photo_produit` (/photo), `ordres` (réponse à chaque commande tapée).
  - Entrée : `telegram`, `aiguillage`, `__main__`, `guichet_cartes` (cartes et boutons), `courrier` (alertes, bilan du soir), `tableau`.
    Ils transmettent et affichent, ils ne décident d'aucune règle.
  - Mémoire : `base`, `depot_prix` et `depot_fiches` (seuls à écrire les prix et les fiches, avec `publieur` au moment du clic : vérifié par
    les tests), `memoire_rythme`, `visites_shein`, `cartes`, `alertes`, `boutique`.
  - Technique : `vinted`, `gardien`, `shein`, `verifications`, `adspower`, `claude`, `envoi`, `verrou`, `brancher`, `correcteur`,
    `surveillance` (santé du serveur), `detourage` et `decor` (images), et `studio.py`. Réglages : `config`.
- DEV2. SENS UNIQUE. Une règle n'appelle jamais une page, Telegram, Claude NI LA BASE ; l'heure et le hasard lui sont donnés aussi.
  `tests/test_architecture.py` le vérifie tout seul : un fichier de règles nouveau s'ajoute à sa liste `RANGES`, on n'en enlève jamais.
  Exemples à copier : `prix.ArticlePrix` (règles) et `depot_prix` (base), `limites_shein` et `visites_shein`,
  `Rythme(compte, memoire, hasard)`, `redaction.rediger(…, demander=…)`, `Publieur(compte, controle=…, cadence=…, garde=…)`.
- DEV3. ON RANGE EN PASSANT. Le grand rangement est fait (23/12/2026, feu vert de Yacine). Tout NOUVEAU code respecte DEV1 et DEV2 ; ne pas
  relancer de refonte. Si un fichier redevient mélangé, le ranger quand on y touche, sans changer ce qu'il fait, tests verts avant et après.
- DEV4. LE CYCLE, un comportement à la fois : Yacine valide la règle en français → 🔴 un test qui échoue POUR LA BONNE RAISON (pas
  « fonction introuvable ») → 🟢 le code minimal → 🔵 nettoyage, tests verts. Un test vert dès le départ ne prouve rien : casser la règle
  exprès pour vérifier qu'il la protège. Pas de code qu'aucun test ne demande ; un test neuf ne se retouche pas pour passer. Une
  vérification existante ne change que si Yacine change la règle.
- DEV5. LE ROUGE NE VA JAMAIS EN PRODUCTION. Ce dossier part sur le serveur en quelques secondes : coder et tester dans une COPIE hors du
  dossier, puis tout recopier d'un coup quand `outils/tests.sh` est vert, bot au repos, base sauvegardée si elle change.
  Donc pas de commit « rouge » : un commit = une règle finie, avec ses tests. Envoi sur GitHub à la demande de Yacine.
- DEV6. QUOI TESTER. Les règles et les actions, avec de faux Vinted, Shein, Telegram et Claude : rapide, sans internet. Les pages, elles, se
  vérifient en vrai : vraies pages Shein (`tests/pages/`) et `pilote.vinted essai`, captures à l'appui, sans jamais publier.
- DEV7. BUG : le reproduire pour de vrai → un test rouge qui le montre → corriger → vérifier dans le bot. Jamais au feeling.
  Erreur prévue (page lente, prix refusé) = dite clairement à Yacine. Erreur imprévue = au journal ET visible, jamais avalée.
  Aucun `except … : pass` dans `pilote/` (vérifié par `tests/test_architecture.py`) : au minimum une ligne au journal.
- DEV8. ÉCRIRE SIMPLE. Noms complets et en français ; un commentaire dit POURQUOI, pas quoi ; un objet agit lui-même au lieu qu'on lise ses
  données pour décider à sa place ; ne pas toucher aux fichiers hors sujet. À la fin, dire à Yacine en trois phrases ce qui a été fait et
  quel fichier lire. Une règle ne convient pas : le dire, ne pas la contourner.

## Règles depuis le blocage du compte de Vittoria (Yacine, 23/12/2026)
- Publication COUPÉE. `vittoria_nike` est bloqué définitivement par Vinted : ne plus jamais ouvrir ce compte avec le bot.
  La recherche Shein, les fiches et leur contrôle sur Telegram continuent, sans publier.
- NM1 FAIT (tests : `test_studio_annonce.py`, `test_audit_lot2.py`). PAS DE MANNEQUIN : aucune photo portée fabriquée, même sur demande
  (`studio.MANNEQUIN = False`). L'annonce = à plat de face + à plat de dos ; une ancienne `face.png` n'est plus jamais reprise. Les règles
  sur la modèle (PH1 à PH4, CH1, B3, H1, EH4, EH5) dorment.
- NM2 (consigne, pas du code). Les 3 premiers articles de chaque mois sont faits À LA MAIN par Yacine : vêtements qu'il a achetés et qu'il a en main.
- DC1–DC5 FAIT (tests : `tests/test_photo_produit.py`). `/photo` : un vêtement que Yacine ou Adnene a en main revient sur SON parquet.
  DC1. Le vêtement n'est jamais modifié ni redessiné (aucun générateur d'images) : détouré, recadré, posé sur une vraie photo du sol.
  DC2. Coupé par le bord de la photo : le bot dit de quel côté. DC3. Détourage raté : un conseil, jamais une photo moche ; grand vide au milieu (blanc sur blanc) : il prévient.
  DC4. Photo du sol vide avec la légende « /parquet » = nouveau décor (`data/decor/parquet.jpg`).
  DC5. Toute photo reçue d'un membre est traitée, une à la fois. Rien n'est publié.
  Sur le serveur : `onnxruntime` et `data/modeles/isnet-general-use.onnx` (pas sur GitHub).

## Boutique et références de compte
- Vittoria vend uniquement des pantalons cargo et outdoor AMPLES pour femme, tailles M (voir Planning des comptes).
- Un compte = un dossier `data/comptes/<nom>/` sur le serveur. Un nouveau compte ne touche jamais aux autres dossiers.
- Références d'un compte : personne.png, chambre.png, parquet.png, fiche.txt, profil.png,
  dans `comptes/<nom>/references/` sur le Mac et `data/comptes/<nom>/references/` sur le serveur.
  Créées par `references_compte.py <nom>` (3 propositions, carte `modele`, on garde celle validée).
- Les références d'un compte ne sont JAMAIS regénérées sans que Yacine le demande.
  Un nouveau compte = un nouveau dossier ; les autres comptes n'y touchent jamais.
- Images générées avec Codex (compte ChatGPT), sans clé API.

## Plusieurs comptes, aucun mélange (règles MC1–MC4 validées par Yacine le 22/12/2026)
- MC1 FAIT (tests : `tests/test_deux_comptes.py`). Le même article Shein peut être sur deux comptes : une ligne par compte ET
  article dans `fiches` et `prix_articles`, donc sa fiche, son prix, son plancher et ses alertes. Toujours passer le compte :
  `depot_prix.article(id, compte)`. Sans compte, un article présent deux fois = None ou refus, jamais deviné. Sur Telegram, le bot
  affiche alors « 4742 eden », à retaper tel quel : « annonce 4742 eden ».
- MC2 FAIT (tests : `tests/test_comptes_separes.py`). Nom de compte mal écrit (« cherche … edden », « vittoria ») = rien ne part, le
  bot propose le bon nom (`aiguillage.compte_mal_ecrit`). Compte absent de `config.TAILLE_COMPTE` = ni recherche ni publication.
- MC3 FAIT (tests : `tests/test_bon_compte_vinted.py`). `Gardien` lit le pseudo connecté (`gardien.PSEUDO`) à l'ouverture de la page
  de vente ET juste avant l'envoi. Autre compte ou pseudo illisible = compte arrêté + alerte ; « compte ok » relit avant de reprendre.
  Pseudo attendu : `Compte.pseudo` = le nom du compte, sauf pour ceux de `COMPTES`, où il faut remplir `vinted=` (Eden : À REMPLIR
  quand Yacine l'aura connecté ; d'ici là, tout compte est refusé dans son profil).
- MC4 FAIT (tests : `tests/test_comptes_separes.py`). Chaque compte utilise SES photos modèles et SON profil AdsPower.

## Planning des comptes (22/12/2026) : un profil = une niche
- Compte Vittoria (`vittoria_nike`) : EN COURS. Pantalons cargo / outdoor amples, Y2K, vintage 90, rien d'autre (pas de PAVTROS).
- Compte Eden : EN PRÉPARATION. Compte Vinted créé par Yacine le 22/12/2026, profil AdsPower « Eden ».
  Niche : coupe-vent vintage, sweats, doudounes asiatiques, bombers larges, PAVTROS ; style streetwear asiatique, vintage.
  Mots de recherche : « coupe-vent vintage », « heavyweight », « boxy », « bomber oversize ».
  La règle « uniquement cargo et outdoor amples » et le style S1–S3 valent pour Vittoria, pas pour Eden.
  Étapes, une à la fois, chacune validée par Yacine avant le code :
  1. FAIT (22/12/2026). `pilote/comptes.py` = les réglages de chaque compte ; `style.StyleEden` = sa niche. Tests :
     `tests/test_compte_eden.py`, `tests/test_entrepot_ue.py`. Règles validées par Yacine :
     ED1. Chaque compte a ses mots, son style, sa taille. ED2. Eden : homme seulement, bouton 48 (M) (« 38 (M) » = M femme, refusé).
     ED3. Coupe-vent, sweats, doudounes, bombers, pantalons larges PAVTROS ; jamais slim. Les hauts attendent le studio
     (`config.TYPES_STUDIO` : y ajouter "haut" quand il saura les faire). ED4. « cherche eden », « cherche <mots> eden »,
     « <lien> eden » ; sans « eden » = Vittoria. ED5. 20 recherches par jour, tous comptes confondus.
     ED6. Tant que `Compte.manque` n'est pas vide, aucune recherche NI publication pour ce compte : le bot répond ce qu'il manque.
     UE1–UE3. Eden : TOUJOURS en entrepôt UE, dans LA taille vendue, même pour un lien seul ; pas sûr = pas pris
     (`pilote/entrepot.py`). La ligne « Expédié à partir de SHEIN Entrepôt UE » reste affichée pour une taille qui n'y est
     pas : on lit `isSupportQuickShip` de la taille et la phrase « est / n'est pas éligible » après le clic.
  2. FAIT (22/12/2026). Modèle d'Eden (`references_compte.py eden`) : homme, visage JAMAIS visible, style japonais / coréen,
     toujours classe, montre au poignet gauche, manches relevées. Choix de Yacine : modèle 1 (tokyo minimal) avec la chambre et
     le parquet de la proposition 3. Les 3 propositions sont gardées dans `articles/_eden_essais/`.
  3. FAIT pour les pantalons (`studio_homme.py`, règles EH1 et EH2, tests : `tests/test_studio_homme.py`) : la ligne « Genre :
     homme » de fiche.txt choisit les consignes au masculin. Essai réussi : `articles/pavtros-563084742`.
     DEMANDES DE YACINE SUR LES PHOTOS D'EDEN (22/12/2026, « c'est la photo qui est hyper importante ») :
     EH1. Visage jamais visible, même en partie. EH2. Classe, manches relevées, montre au poignet gauche.
     EH3. Photos portées du TORSE AUX CHAUSSURES ; téléphone tenu à hauteur du visage, donc hors cadre, jamais visible.
     EH4. Rien de lisse, rien qui fasse « IA » : consigne RENDU, grain de capteur léger (`grain.py`, `FORCE` réglée à l'œil : plus
     fort, il cache les côtes du velours), 3e contrôle `controler_rendu`. Parquet de référence refait ce jour-là (l'ancien, trop
     orange et répétitif, est dans `articles/_eden_essais/parquet/ancien.png`).
     Volume du pantalon : largeurs et longueur du fournisseur, jamais affinées (défaut le plus fréquent). À FAIRE : les hauts (il ne connaît que le type `bas`).
  4. FAIT pour les pantalons (22/12/2026, tests : `tests/test_annonce_eden.py`). `pilote/redaction_eden.py` : au masculin, PAVTROS dans
     le titre, « M / 48 », jamais « je le portais » (RE1 à RE5). Catégories Hommes lues sur vinted.fr (CH1, `annonce.CATEGORIES_HOMME`) :
     Pantalons à jambes larges, Jogging, Jeans coupe droite. EH5 : avec un pantalon noir, TOUJOURS la chemise écrue ouverte sur le
     t-shirt blanc (ligne « Avec un pantalon noir : » de fiche.txt). Photos validées par Yacine (« incroyable, c'est parfait »).
     « cherche eden » est OUVERT (`Compte.recherche_ouverte`). La PUBLICATION reste fermée tant que `Compte.manque` n'est pas vide.
  5. À FAIRE. Connecter le compte à Vinted dans le profil AdsPower « Eden » (Yacine lui-même ; profil k1kelits, proxy port 10002),
     puis lire son formulaire sans rien publier (catégories Hommes et tailles) et vider `Compte.manque`.
  6. À FAIRE. Les hauts : studio, puis "haut" dans `config.TYPES_STUDIO`. À demander à Yacine : grille de prix PAVTROS.
  Réponses de Yacine (22/12/2026) : taille M / 48 (tailles homme Shein) ; le profil Eden a son propre proxy dans AdsPower ;
  c'est le compte d'Adnene, « Eden » est le prénom affiché ; les fiches arrivent à Yacine et à Adnene sur Telegram.
  Article modèle : pantalon large PAVTROS en velours côtelé noir, homme, Shein 563084742 (lu le 22/12/2026 : 25,99 € en 48 (M),
  entrepôt UE, 100 % polyester, doublé).
  Reste à demander : si les pièces « vintage » sont vraiment d'époque (une pièce neuve ne s'annonce pas « vintage »).

## Studio photo (`studio.py`, lancé sur le Mac)
- Usage : `.venv/bin/python studio.py <compte> articles/<article>`. Codex fabrique, Claude contrôle.
- `articles/<article>/article.json` est écrit par Claude APRÈS avoir lu les photos du fournisseur :
  titre, type (`bas`), description de contrôle, et pour chaque photo l'angle VRAIMENT photographié et le coloris.
- Rendu amateur : pris au téléphone par la vendeuse, cadrage de la taille aux baskets un peu de travers,
  souvent dans le miroir, lumière de la pièce ou flash (jamais de studio), léger grain, appui sur une jambe,
  deux mains qui font des choses différentes, petits plis. Toujours la modèle, la chambre et la fiche du compte.
- Le VISAGE de la modèle n'est JAMAIS visible (téléphone devant, tête tournée ou hors cadre).
- Chaque photo doit être PHYSIQUEMENT POSSIBLE pour une femme seule avec son téléphone (vérifié au contrôle).
- Photo du fournisseur avec quelqu'un : on ne garde que le vêtement, jamais son visage ni son corps.
- Vues d'un pantalon : face (miroir), profil (même scène, elle s'est tournée), dos aux TROIS QUARTS dans le miroir
  (une épaule vers le miroir, téléphone toujours tourné vers le miroir ; jamais complètement de dos avec le
  téléphone à l'opposé : impossible pour une fille seule — choix de Yacine d'après la photo du Coolane), détail (poche tenue à la main),
  à plat sur parquet.jpg du compte (pantalon seul, ni pied ni main).
- RÈGLES A1–A6 (21/12/2026, vérité terrain d'Adnene : ça part plus vite ; tests : `tests/test_studio_annonce.py`) :
  A1. L'annonce = 2 photos : à plat de face, à plat de dos (`VUES_ANNONCE` ; la photo portée est supprimée par NM1).
  A2. Dos, profil et détail portés : seulement SUR DEMANDE (`fabriquer(..., vues=[...])`), jamais d'avance.
  A3. À plat de dos seulement si le fournisseur a une photo de dos (verrou a).
  A4. À plat sur le parquet de la chambre (pas de tapis), portrait 3:4 pour toutes les photos.
  A5. À plat : vue de dessus au téléphone, lumière du jour, bien étalé sans gros plis, rien d'autre, ni texte ni logo.
  A6. À plat de dos : le générateur et le contrôle reçoivent la photo de dos ET la photo de face du fournisseur.
- Filtre de contenu : on montre le vêtement, pas le corps (pas de gros plan hanches/fesses).
  Vue refusée : le 2e essai recule le cadrage.
- Coût : Codex sur l'abonnement ChatGPT = 0 € en plus par photo. Chaque article est noté (`boutique.noter_studio`)
  et apparaît dans le récap de 21 h. Carte `studio` envoyée à Yacine avec les photos, le contrôle et les vues non faites.

## Style de la boutique (`pilote/style.py`, règles S1–S3 du 21/12/2026, tests : `tests/test_style.py`)
Niche de Vittoria (précisée le 22/12/2026) : pantalons cargo et outdoor amples (parachute, nylon, gorpcore), Y2K, vintage 90.
S1. On ne garde que les pantalons femme cargo OU outdoor (parachute, nylon, gorpcore, randonnée, utilitaire, multi-poches), à jambe large
    (ample, large, wide, baggy, loose) ou joggers ; les cargos en jean sont gardés s'ils sont larges. Écartés : hauts, shorts,
    jupes, ensembles, pantalons homme, jean baggy ou survêtement sans rien de cargo ni d'outdoor.
    Tests : `tests/test_niche_vittoria.py`.
N1. « vintage » se dit « style vintage » : l'article est récent. N2. « nylon » n'est écrit que si la composition en contient.
S2. On écarte les coupes skinny, slim, ajustées, même si un mot « large » traîne. Un article sauté est noté « vu ».
S3. « cherche » tout seul utilise `config.MOTS_RECHERCHE`, à tour de rôle. Un lien Shein envoyé seul passe toujours.

### LES 4 VERROUS — à ne JAMAIS assouplir pour faire passer une photo
a. Un angle pas sûr n'est pas fait : pas de photo de dos chez le fournisseur = pas de vue de dos.
b. Une photo non contrôlée n'est pas livrée : Claude compare chaque photo à celle du fournisseur
   (forme, couleur, poches, cordons, bas, nombre de pièces). Au plus 3 corrections, sinon la photo est écartée.
   Si Claude ne répond pas, la photo n'est pas livrée.
c. Pas de séance photo sans texte écrit : sans titre ni type dans article.json, rien n'est fabriqué (0 € dépensé).
d. La bonne couleur : toutes les photos de départ sont dans le coloris vendu, sinon l'article est écarté.
Règles D1–D3 (21/12/2026, fiche n°14 : la photo « détail » de Shein n'était qu'un gros plan de poche, la coupe a été
inventée ; tests : `tests/test_studio_detail.py`) :
D1. Pour la vue détail, le générateur reçoit aussi la photo « face » du fournisseur (le pantalon en entier).
D2. Le contrôle de chaque vue compare aussi la photo fabriquée à cette photo complète (coupe, cordon, bas des jambes).
D3. Sans photo « face » chez le fournisseur, la vue détail n'est pas faite.
Règles B1–B2 (21/12/2026, fiche n°15 : baskets avec des bandes de marque ; tests : `tests/test_studio_chaussures.py`) :
B1. Le générateur reçoit la consigne de chaussures unies : sans bande décorative, sans logo, sans marque reconnaissable.
B2. Le contrôle de chaque vue portée vérifie aussi les chaussures : bande ou logo de marque = photo refaite.
PH1. (21/12/2026, après un téléphone géant) Chaque photo PORTÉE passe un 2e contrôle séparé, sur la modèle seule
     (`studio.controler_modele`, référence personne.png) : téléphone de taille réelle, mains normales, même
     silhouette et mêmes proportions (hanches/fesses non grossies), yeux jamais visibles, pose possible.
     Défaut = photo refaite (3 essais), sinon écartée. Tests : `tests/test_studio_modele.py`.
PH2. Une photo portée de face sur deux (stable par article) est en cadrage serré coupé au niveau du nez,
     téléphone incliné vers le bas : la bouche et le menton peuvent apparaître, JAMAIS les yeux.
PH3. (21/12/2026) La modèle est sportive mais FÉMININE : bras, avant-bras et épaules fins, jamais musclés, pas de buste en V.
     Dans la consigne du générateur et dans le contrôle de la modèle. Tests : `tests/test_silhouette_matiere.py`.
PH4. `references/silhouette.png` = la photo portée que Yacine a trouvée parfaite (camouflage vert, 21/12/2026). Elle donne la
     silhouette au générateur et au contrôle de la modèle. Tests : `tests/test_silhouette_validee.py`.
CH1. Cheveux naturels : ligne « Cheveux : … » de fiche.txt, prioritaire sur les images jointes. Tests : `tests/test_cheveux.py`.
H1. Le haut de la modèle change d'un article à l'autre (ligne « Hauts portés : a | b | c » de fiche.txt, choix stable
    par article) : débardeur gris, crop top qui laisse voir le nombril, débardeur boutonné à léger décolleté.
    Tests : `tests/test_studio_hauts.py`.
B3. Aux pieds, la modèle porte toujours ses baskets rétro beige unies (ligne « Aux pieds : » de fiche.txt), jamais
    les baskets de running grises posées par terre dans sa chambre.
R1. (abandonnée le 21/12/2026 par Yacine) On garde la chambre d'origine : devant le miroir, on voit surtout le lit.

## Prix (règles : `pilote/prix.py`, base : `depot_prix.py`, réglages : `config.py`)
- Montants en centimes. Baisses et offres sont calculées mais PAS encore appliquées sur Vinted.
- RÈGLES PL1–PL5 (21/12/2026, priorité 3 de l'audit, OBLIGATOIRE avant d'ouvrir la publication ;
  tests : `tests/test_plancher.py`) :
  PL1. Un seul point d'écriture : `prix.au_dessus_du_plancher()`. `prix_affiche`, `releve`,
       `fixe_a_la_main`, `paye` et `baisse` passent toutes par là.
  PL2. Pas de prix d'achat connu = pas de prix à la main (avant, le contrôle était sauté).
  PL3. « achat <payé> » recalcule le plancher ET remonte le prix affiché s'il passe dessous
       (même un prix fixé à la main), avec une ligne « remontee » dans le journal du jour.
  PL4. Le recalage ne propose jamais un coefficient sous `PLANCHER["coef_min"]` (1,4).
  PL5. Contre-offres et baisses jamais sous le plancher ; une baisse sous le plancher est refusée
       et notée, jamais enregistrée.
  Tant que c'est False, rien n'est publié, baissé ni répondu sur Vinted. Rien sur Vinted sans carte validée.
- LA GRILLE : prix affiché = achat × multiplicateur (au prorata entre deux points), arrondi au ,90 du dessus.
  Grille dans UN seul réglage : `GRILLE` (config.py). Après un recalage validé, la grille en vigueur est en base.
  Commande Telegram « prix » : affiche la grille actuelle.
- LE PLANCHER : jamais sous le plus haut de (achat + 10 €) et (achat × 1,4). Jamais rien vendu ni accepté dessous.
- LE VRAI PRIX D'ACHAT : prix réellement payé, coupons déduits, dans la taille vendue (S ou M).
  - Pas de carte « fiche » sans relevé Shein de moins de 24 h, taille cliquée (`depot_prix.ligne_carte` refuse sinon).
  - Le relevé se fait dans un profil AdsPower « shein » à part, JAMAIS dans un profil de compte Vinted.
    Captcha = on s'arrête, on ne contourne jamais.
  - « achat <article> <montant> » sur Telegram : corrige le prix d'achat, le plancher et la marge de la vente.
  - Shein augmente et l'annonce passe sous le plancher : le prix remonte (grille) et c'est noté au récap de 21 h.
- LE MARCHÉ : médiane d'annonces NEUVES comparables sur Vinted = INFORMATION sur la carte, JAMAIS une cible.
  Lecture lente, sans compte connecté, jamais depuis un profil vendeur. Bloqué : ligne vide, rien n'est bloqué.
- Carte « fiche » : une ligne achat (taille, coupon) · prix affiché · plancher · marché.
- « prix <article> <montant> » sur Telegram : prix fixé à la main, jamais recalculé par la grille (refusé sous le plancher).
- BAISSES (quand Vinted sera relié) : −10 % au 3e jour sans vente, encore −10 % au 6e, 2 baisses max,
  arrondi au ,90 du dessous, jamais sous le plancher. Étalées dans la journée. Le prix est relu sur Vinted
  avant d'être enregistré. Annonce masquée/supprimée ou prix manuel : pas de baisse. Récap de 21 h, pas d'alerte.
- OFFRES (quand Vinted sera relié) : ≥ 92 % du prix ET ≥ plancher = acceptée. Sinon contre-offre à ~92 %
  (arrondie à l'euro ; si l'offre vaut déjà ce montant, on accepte). 2e tour : au-dessus du plancher on accepte,
  sinon dernière contre-offre = le plancher. Jamais rien sous le plancher.
  40 favoris et plus : accepte dès 88 %, offre à −5 % aux personnes en favori, une seule fois par personne.
  Pourcentages dans `OFFRES` (config.py). Offres et contre-offres au récap de 21 h.
- RECALAGE : toutes les 10 ventes, carte « finance » à Yacine (marge moyenne, délai, ventes par premier prix,
  coût des offres/baisses + proposition de grille). La grille ne change qu'après son ✅.

## Shein et chaîne des fiches (`pilote/shein.py`, `redaction.py`, `chaine.py`, `seance_photo.py`, `adspower.py`)
- Installation (une fois) : `Installer_Shein.command` sur le Mac. Clé API AdsPower → `~/.config/adspower-api-key`,
  proxy Shein → `~/.config/shein-proxy` (sur le serveur, jamais affichés, jamais sur le Mac).
- LE PROFIL « Shein » (AdsPower, créé par l'API locale) : réservé à la recherche. JAMAIS un profil de compte Vinted,
  jamais la recherche dans Vittoria_nike. Langue fr-FR, fuseau Europe/Paris, son PROPRE proxy (pas de proxy = pas de profil).
  Son numéro : en base (`profil_shein`) et dans `PROFIL_SHEIN` (config.py). Personne d'autre ne l'utilise.
- LA RECHERCHE, par le serveur dans ce profil (Playwright branché sur AdsPower, pas d'extension) :
  « cherche <mots> [compte] » sur Telegram, ou un lien Shein envoyé seul (= cet article-là).
  Au plus 8 pages ouvertes, 3 articles gardés (liens « grande taille / curve » ignorés). Pour chacun : TOUTE la galerie
  du coloris vendu (« allColorDetailImages » de la page), prix dans la taille CLIQUÉE, tailles, tableau
  des mesures, composition. On lit la vraie page avant d'agir (bouton trouvé par son texte visible, jamais deviné).
  Rythme humain : pauses de 4 à 11 s, défilement. Toujours la taille de la modèle (`TAILLE_COMPTE`) ;
  absente ou en rupture = article sauté. Pas de doublon sur un compte (même produit ou même photo : `shein_vus`).
- VÉRIFICATION « ÊTES-VOUS HUMAIN » : le bot ne la résout JAMAIS et n'utilise aucun service qui la résout.
  Pause, profil laissé ouvert sur la page, UNE alerte « verification » (ouvre « Voir l'écran du serveur » sur le Mac).
  Relecture toutes les 5 s, reprise seule. 30 min sans changement : arrêt propre, nouvel essai 2 h plus tard.
  Plus d'une vérification par jour : rythme ralenti (×2) et noté.
- MODULE VÉRIFICATIONS (règles de Yacine, 21/12/2026, tests : `tests/test_verifications.py`) :
  1. le profil Shein reste ouvert, le bot ne le ferme jamais ; 2. il réutilise le même onglet Shein ;
  3. pas connecté = une alerte « reconnecte-toi » (`shein_connexion`), la recherche continue, jamais d'identifiant tapé ;
  4. au plus 1 recherche par heure et 20 par jour, tous comptes confondus (6 avant le 22/12/2026) (`SHEIN_ECART`, `SHEIN_PAR_JOUR`) : trop tôt = heure annoncée,
     lancement automatique ; 5. 3 vérifications dans la journée = plus de nouvelle recherche avant le lendemain 9 h ;
  6. jamais de clic/glisser/frappe sur une vérification : c'est Yacine qui la passe, toujours ;
  7. chaque vérification est notée (heure, page, pages ouvertes avant) et apparaît au récap de 21 h ;
  8. le lien vers l'écran du serveur n'est dans l'alerte que si l'écran est protégé par mot de passe (`ECRAN_SERVEUR`).
  9. (remplacée par V2) « ok » / « fait » / « c'est passé » de Yacine = le bot RELIT la page avant de reprendre ;
  10. une vérification ne compte que si elle est VISIBLE (cadre affiché ou texte affiché), pas un cadre caché ni un mot
      dans l'adresse.
- PRIORITÉ 1 DE L'AUDIT (règles V1 à V6, 21/12/2026, tests : `tests/test_verifications_v.py`). Tout le code des
  vérifications est dans `pilote/verifications.py` (Horloge, Episode, Journal, Etat, Detecteur, Fenetres, Annonceur,
  Attente) ; `shein.py` ne fait que l'appeler.
  V1. chaque NOUVELLE vérification sonne, même 5 min après la précédente (`"repetable": True` dans ALERTES) ;
  V2. après « ok », le bot relit la page : encore visible = « 👀 je la vois encore », il attend sans recompter ;
  V3. une vérification n'est comptée qu'une fois par épisode ; V4. seul Yacine débloque avec « ok » ;
  V5. au démarrage (`reparer`), l'état « en attente » et ses alertes sont remis à zéro ;
  V6. le bot ne ferme que les fenêtres qu'il reconnaît (cookies, coupon, newsletter…) ; une fenêtre inconnue n'est
      jamais touchée : pause + alerte « 🪟 Fenêtre Shein inconnue » (ne compte pas dans les 3 vérifications/jour).
## Règles issues de l'audit du 21/12/2026 (tests : `tests/test_audit_lot1.py` à `lot4.py`)
- Rien ne se perd : la fiche est enregistrée (« redigee ») AVANT que l'article soit noté « vu ». Une panne sur un article ne
  perd rien et n'arrête pas les autres ; après `ECHECS_MAX` (3) pannes il est écarté. Un doute long est raccourci, jamais l'annonce.
- Codex : `CODEX_DELAI` (20 min) par image. Figé ou en erreur = `studio.Panne` : plus de photos pour cette recherche, fiches gardées.
- 4 images au plus par vue, refus du générateur compris. Les défauts et le recadrage se cumulent dans la consigne.
- Une consigne de contrôle par famille de vue (portée, à plat, détail). Yeux jamais visibles ; bouche et menton permis.
- Une vue sur demande s'ajoute à `studio.json`, elle ne remplace pas la séance de l'annonce.
- Style, arguments et type passent le filtre des mots interdits ; les marques connues sont interdites même sans le mot « marque ».
- Relecture Vinted À L'IDENTIQUE (prix en centimes, taille, couleur, sous-catégorie Jeans, nombre de photos).
- Catégorie Jeans : titre et matière seulement, jamais la description. Matériau : la fibre au plus gros pourcentage.
- ✏️ validée : le texte corrigé (et le prix) est reporté dans la fiche ; prix sous le plancher ou mot interdit = nouvelle carte.
- Article en rupture : pas rouvert avant `RUPTURE_JOURS` (7) jours, sauf lien envoyé seul.

## Vinted : le formulaire (`pilote/annonce.py` = les règles, `pilote/vinted.py` = la page ; 21/12/2026)
- Profil AdsPower du compte (même nom), JAMAIS le profil Shein. Un onglet neuf, refermé à la fin ; profil jamais fermé.
- Carte de la page (lue le 21/12/2026) : photos, titre, description, catégorie, puis marque (panneau avec son champ
  « Rechercher une marque »), taille (boutons), état (fenêtre + « Fait »), couleur (2 max), matériau (recommandé),
  prix, envoi (Petit coché par défaut). Boutons d'envoi : « Mettre en ligne » et « Sauvegarder le brouillon ».
- Un mot n'est cliqué que s'il est vraiment sous la souris et immobile (`Formulaire._choisir`, tests : `tests/test_vinted_clic.py`).
- Vinted coche tout seul une couleur d'après la photo : `Formulaire.cocher` décoche la sienne et ne garde que la nôtre.
- « PAVTROS » n'existe pas dans les marques de Vinted (vérifié le 22/12/2026) : champ « Sans marque », nom dans le titre.
- C1 cargo large/parachute → Pantalons à jambes larges ; C2 jogger → Autres pantalons ; C3 en jean → Jeans
  (sous-catégorie lue sur la page ; un jogger en jean va dans Jeans). Couleur inconnue de Vinted = rien n'est envoyé.
- ESSAI SANS PUBLIER (`python -m pilote.vinted essai <compte> <mots du titre>`) : verrou dans la page sur les deux
  boutons d'envoi AVANT toute action, remplissage complet, relecture de chaque champ, captures envoyées à Yacine.
  Le code ne cite ces boutons QUE dans le verrou (test `test_vinted_essai.py`). Une fiche écrite avant E1/E2 est
  remise aux règles (`redaction.mettre_aux_regles`) avant l'essai.
- LE VRAI CLIC (22/12/2026) : `pilote/publieur.py`, le SEUL fichier qui peut envoyer. `vinted.remplir()` sert à l'essai et au vrai.

## Publication (règles P1–P7 validées par Yacine le 22/12/2026)

- P1 FAIT (`pilote/publication.py`). Coupée par défaut ; « publication on » (Yacine seul), « publication off » (tout le monde).
  « on » est refusé et non mémorisé tant que `VINTED_RELIE` est faux.
- P2 (stock) RETIRÉE par Yacine le 22/12/2026 : le bot ne demande plus de stock et n'en parle plus. Tests P1 : `tests/test_publication_stock.py`.
- F1–F4 FAIT (Yacine, 22/12/2026 ; tests : `tests/test_controle_fiches.py`) :
  F1. Sans stock, une rupture chez Shein BLOQUE l'annonce (personne n'a la pièce).
  F2. CHAQUE fiche prête arrive à Yacine en carte ✅ / ✏️ / ❌ avec les 10 champs Vinted, publication ouverte ou non ; au plus
      `CARTES_A_LA_FOIS` (3) sans réponse. « annonce 1475 » la renvoie, et rouvre une carte déjà validée. « fiches » = la liste.
  F3. ✏️ : la nouvelle carte dit ce qui a changé et ce qui n'a pas pu l'être. Après le ✅, titre, description et couleur sont
      reportés dans la fiche ; jamais la composition. Les photos ne se modifient pas depuis la carte (elle le dit).
  F4. Tout message sur une fiche commence par « 🔖 Fiche 1475 · compte » (`comptes.etiquette`). Jamais parler à Yacine d'une fiche
      par un numéro qu'il ne voit pas : donner aussi son titre.
- LE VRAI CLIC FAIT (`pilote/publieur.py`, tests : `tests/test_publieur.py` ; vrai navigateur sur une fausse page :
  `outils/essai_bouton.py`). Ordre : `publication.depart()` → prix Shein (P5) → page (P6) → remplir et relire → viser → `plus_bon()`
  (tout est ENCORE vrai) → intention notée → UN clic → résultat. Le verrou de la page ne s'ouvre que pour ce bouton et ce clic.
  Statuts d'une fiche : `prete` → `a_verifier` (posé AVANT le clic) → `en_ligne`. Résultat pas sûr = compte arrêté, jamais republié seul ;
  Yacine répond « en ligne 1475 » ou « pas en ligne 1475 ». Échec sûr = mise de côté 24 h ; 3 de suite = compte arrêté.
  `VINTED_RELIE = True` veut dire « le bot sait publier » ; il ne publie que si Yacine a écrit « publication on » (coupé par défaut).
  Répétition sans clic : `python -m pilote.publieur repetition <compte> <article>`.
  Relu par une IA indépendante le 22/12/2026 (3 défauts critiques, 9 importants, 5 mineurs, tous corrigés :
  `tests/test_relecture_publication.py`). À garder vrai : un doute = fiche `a_verifier` + compte arrêté + Yacine prévenu
  (`publieur.reparer()`, au démarrage et chaque minute) ; un clic, même en doute, compte dans la rampe ; l'historique `publications`
  fait foi (`carte_envoi.deja_partie`), pas le statut de la fiche ; « pause » arrête aussi la publication ; page figée plus de
  15 min = le pilote redémarre.
- RAMPE (décision de Yacine, 22/12/2026) : 1, 2, 3, puis 5 annonces par jour, comptées en jours où le compte a VRAIMENT publié.
- P3 À FAIRE. Remise en ligne après une vente (à redéfinir avec Yacine, sans le stock).
- P4 FAIT (`pilote/rythme.py`, tests : `tests/test_rythme.py`). De 9 h (ouverture variable, jusqu'à 55 min plus tard) à 21 h 50, écart au
  hasard de 45 min à 2 h 30 gardé en base, nombre par jour selon la rampe, jamais de rattrapage en rafale. Réglages : `PUBLICATION`.
  `publication.depart(compte)` = LA seule porte de sortie (P1, P4, P6 et P8 verts ensemble).
- P5 FAIT (`pilote/controle_prix.py`, tests : `tests/test_controle_prix.py`). Prix Shein relu juste avant. « Trop monté » =
  notre prix passerait sous le plancher calculé au prix du jour. Répond oui ou non, ne change jamais un prix. Page
  illisible ou vérification = non. Rupture chez Shein = non (F1). À brancher dans la publication.
  Le contrôle du prix est une VISITE : `visites_shein.visite_permise()` (une visite Shein par heure, recherche comprise ; rien après
  3 vérifications) et `verrou.un_seul("shein")` (un seul programme sur Shein, même un script lancé à la main). Trop tôt, occupé
  ou vérification = `Verdict.quand` (réessayer plus tard), sans alerte. Tests : `tests/test_shein_partage.py`.
- P8 FAIT (`pilote/carte_envoi.py`, `pilote/champs.py`, tests : `tests/test_carte_envoi.py`). RIEN ne part sans le ✅ de Yacine sur la
  carte `envoi` de cette annonce, même sans doute. Une annonce ne part QUE de `publication.a_envoyer()`. Photos changées ou
  plancher monté après le ✅ = nouvelle carte. Envoi des cartes : règle F2.
- P9 FAIT. La carte montre les 10 champs Vinted et ✏️ peut changer n'importe lequel ; la carte corrigée revient avant l'envoi.
  « annonce <4 derniers chiffres> » la demande à tout moment, même publication coupée. La carte validée EST l'annonce
  (relue telle quelle). Un changement refusé (`champs.Regles`) garde l'ancienne valeur et dit pourquoi : prix sous le plancher,
  marque autre que celle du lien Shein, fibre absente de la composition, mot interdit, valeur inconnue de Vinted.
- P6 FAIT (`pilote/gardien.py`, tests : `tests/test_gardien_vinted.py`). Toute action Vinted passe par `Gardien(compte).page_de_vente()`,
  et `controler(page)` est rappelé avant l'envoi. Vérification, déconnexion ou formulaire absent = ce compte s'arrête (en base),
  page laissée ouverte, une alerte avec capture. « compte ok » (Yacine) : le bot relit la page avant de reprendre.
- P7 À FAIRE. Bilan du soir : publié, vendu, bloqué.

- AC1–AC3 (règles de Yacine, 22/12/2026 ; tests : `tests/test_annonce_courte.py`) :
  AC1. Matière principale POLYESTER = case « Matériau » de Vinted laissée VIDE (`annonce.case_materiau`), car c'est dans la description :
       la ligne « • Matière » commence donc TOUJOURS par la vraie composition (« 100 % polyester, fluide, légère… »). Autre fibre : case remplie.
  AC2. La description = SEULEMENT la liste à puces construite par le code (type, matière, couleur, style, état, taille). Aucune phrase
       au-dessus, aucune ligne « ✨ ». Les phrases de Claude restent dans `f["details"]`, pour le contrôle des photos, jamais publiées.
       Une annonce déjà validée n'est jamais réécrite.
  AC3. La carte montre en haut « 💶 PRIX SUR VINTED », puis achat, plancher et marge. ✏️ « prix 35 » le change (jamais sous le plancher).
- DS2 (21/12/2026 au soir ; tests : `tests/test_sans_mesures.py`) : AUCUNE mesure en cm dans l'annonce, Yacine les donne en
  message ; elles restent dans la fiche et sur la carte Telegram (📏). `redaction.sans_mesures`.
- RF1. `python -m pilote.chaine refaire <compte> <article>…` refait seulement la photo à plat de face ; ratée = fiche en doute.
  `python -m pilote.chaine regles <compte>` remet les annonces prêtes aux règles d'écriture.
- DS3. Polyester majoritaire : après la composition, ses vraies qualités, « fluide, légère, solide et qui sèche vite » (« solide et
  qui sèche vite » si jean, épais ou doublé). La composition elle-même est toujours écrite (AC1).
- RÈGLES E1 et E2 (21/12/2026, tests : `tests/test_marque_etat.py`) :
  E1. L'annonce est en « Très bon état » (`config.ETAT_ANNONCE`, choix de Yacine). La description ne dit donc
      JAMAIS « neuf », « jamais porté » ni « avec étiquette » : une annonce ne se contredit pas elle-même.
  E2. Le champ marque est « Sans marque » (`config.MARQUE_ANNONCE`) : ces cargos n'ont pas d'étiquette de marque
      cousue. On n'écrit JAMAIS le nom d'une marque qui n'a pas fait le vêtement (ni Shein, ni « Japan Style »,
      ni aucune autre) : les acheteuses filtrent et jugent le prix sur ce champ. La ligne « Marque : … » est
      retirée de la description par `redaction.sans_ligne_marque`, quoi qu'elle nomme.
- LA RÉDACTION par Claude, en un appel : titre (60 car. max), type, taille, couleur du coloris vendu, matière, mesures,
  description. MATIÈRE = LA VRAIE COMPOSITION, affichée telle quelle
  (décision de Yacine : on met en avant les vraies qualités du tissu, on ne remplace JAMAIS une fibre par une autre).
  Description à la 1re personne par la vendeuse, rien d'inventé, jamais « la fiche », « selon », « le tableau indique »,
  « le fournisseur », « demandez-moi avant d'acheter », ni prétendre l'avoir essayé. Contradiction : le tableau des
  tailles gagne, sinon on n'en parle pas. Toute phrase interdite est réécrite ; si elle reste, c'est un doute.
  Le prix vient de la grille (section Prix).
- LA RAMPE (`RAMPE`, `DEBUT_COMPTES`) ne limite QUE la publication sur Vinted (règle R2 de Yacine, 21/12/2026) :
  1, 2, 3, puis 5 par jour à partir de la première annonce (changé le 22/12/2026). Elle ne limite plus ni la recherche ni les photos :
  chaque article trouvé reçoit ses photos et arrive sur Telegram ; Yacine vérifie tout avant l'envoi sur Vinted.
- R3. Quota Codex : au plus `STUDIO_PAR_JOUR` (15) séances photo par jour, tous comptes confondus ; au-delà, les
  fiches sont rédigées et mises de côté, et finies d'abord à la recherche suivante.
- M1. Une fiche mise de côté n'est pas envoyée en entier : une seule ligne « 🗂️ N article(s) mis de côté ».
  Tests : `tests/test_quota_studio.py`.
  Manque d'articles pour la publication du jour (rampe) : prévenu une fois par jour.
  Pas de séance photo sans fiche rédigée (les 4 verrous du studio s'appliquent ; le studio tourne sur le serveur).
- PAS DE FACE, PAS D'ARTICLE : si Claude ne trouve aucune vraie photo de face chez le fournisseur, l'article est
  sauté AVANT le studio (statut « ecartee », rien fabriqué, raison envoyée sur Telegram).
- LA VALIDATION : acceptée seule (statut « prete ») seulement s'il n'y a AUCUN doute, après un dernier contrôle où
  Claude regarde la photo du fournisseur et les photos de l'annonce côte à côte. Doute (taille bizarre, couleur qui ne
  colle pas, photo non contrôlée, pas de face, prix remonté, info manquante, hors cargo…) = carte ✅ / ✏️ / ❌ avec la
  raison. Rien n'est publié sans « publication on » ET la carte `envoi` validée (P1, P8).
