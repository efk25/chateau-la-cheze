# Ce qui est mesuré, ce qui est supposé, ce qui manque

Légende :
- **MESURÉ** : données IGN (LiDAR HD 50 cm, orthophoto 20 cm, BD TOPO).
- **PHOTO** : relevé sur les photos de la famille (`/photos`) ou indiqué par elle.
- **SUPPOSÉ** : hypothèse à vérifier.
- **ABSENT** : pas encore modélisé, faute d'information.

Toutes les valeurs sont dans `tools/chateau.json`, `tools/rez_de_chaussee.json` et `tools/colombier.json`, chacune avec sa source.

## Terrain et parc
- Relief : MESURÉ (LiDAR HD, MNT, maille ramenée à 1,25 m).
- Couleurs du sol (allées, piscine, étang) : MESURÉ (orthophoto simplifiée en aplats, ombres atténuées).
- Les quatre pelouses de la cour : MESURÉES (zones vertes de l'orthophoto), rendues en vert franc comme
  sur la photo de drone.
- Arbres : position, hauteur et largeur MESURÉES (2 773 houppiers détectés au LiDAR).
  - Couleur tirée de l'orthophoto.
  - Essence SUPPOSÉE d'après la couleur et la forme : conifère si l'orthophoto est sombre ou bleutée (en partie),
    feuillu élancé si l'arbre est haut et étroit, étalé s'il est large, rond sinon.
  - Silhouette : « cartes » de rameaux à transparence autour d'une masse sombre, tronc et charpentières (cf. `src/trees.js`).
- Massifs et mobilier de jardin : ABSENTS. Le vase sur piédestal côté parc, visible sur une photo, n'est pas
  encore placé.

## Rendu réaliste (lumière, matières)
- Soleil SUPPOSÉ : été (par défaut), début d'après-midi, 48° au-dessus de l'horizon, au sud-ouest (azimut 215°).
  La façade sur le parc (nord-nord-ouest) reste à l'ombre à cette heure-là.
  Version d'hiver (`?saison=hiver`) : soleil de décembre à 18°, azimut 200°.
- Ciel : photo HDRI (Poly Haven) dont le soleil a la même hauteur que celui de la scène, tournée pour qu'ils coïncident :
  ciel d'été avec quelques nuages ; ciel d'hiver clair.
- Matières : textures photographiques CC0 (docs/CREDITS.md). La couleur de chaque matériau reste celle relevée sur
  les photos ; la texture n'ajoute que le grain, le relief et la rugosité.
- Occlusion ambiante (coins, pieds de murs, dessous de toits) précalculée dans Blender (Cycles, 24 échantillons,
  portée 6 m) sur les bâtiments et sur le sol autour du château (`tools/blender/bake_ao.py`).
- Saison : été par défaut (prairies plus vertes que l'orthophoto) ; `?saison=hiver` : feuillus sans feuilles, herbe d'hiver, soleil bas.
- Intérieurs et colombier : mêmes principes. Grain du bois, du plâtre, du marbre, des tissus et des tapis ; terre battue
  au colombier.
  Les essences et étoffes réelles ne sont pas connues : une seule texture par famille (bois, tissu…) SUPPOSÉE.
  Reflets : une pièce claire neutre (pas le ciel).
- Lumière des intérieurs précalculée dans Blender (Cycles) : soleil d'été par les fenêtres (même soleil que dehors),
  lumière du ciel, lampes et lustres allumés, rebonds sur les murs. Les bâtiments voisins et les arbres ne font pas
  d'ombre dans les pièces (SUPPOSÉ négligeable). Les petits objets restent éclairés en direct.
- Meubles : fauteuils, bergères, canapés, lustres de laiton et guéridon remplacés par des modèles 3D CC0
  (docs/CREDITS.md) de style proche, à la place et à l'encombrement relevés ; tissu à la teinte des photos.
  Le dessin exact (sculptures, pieds) est celui du modèle, pas celui des vrais meubles : SUPPOSÉ.
- Piste 5 : les 2 grands meubles sculptés, la commode et le buste du salon de jeux sont aussi des modèles CC0.
  Différences connues avec les photos : meubles sculptés de style gothique (sans colonnes torses), commode droite
  (pas galbée ; son dessus de marbre et le bronze sont gardés), buste de marbre (plâtre sur la photo). Même place,
  même encombrement, collisions inchangées. Chaises, tables de jeu, armoires, vaisselier : aucun modèle libre proche,
  versions simplifiées gardées.

## Château (ensemble en U autour de la cour)
Repère : l'axe du corps de logis est orienté à 31° (ENE) et les ailes partent vers le SSE.

### Volumes et toits
- Emprises au sol : MESURÉES (BD TOPO).
- Faîtages et croupes : MESURÉS (LiDAR).
- Corniche du corps de logis : à 10,1 m au-dessus de la cour, d'après PHOTO (drone, façade sud) et LiDAR.
- Ailes : égout 3,85 m (BD TOPO) et faîtage 8,5 m (LiDAR).
- Pavillons du bout des ailes : sommet 10,3 m (LiDAR) et égout 5,4 m (PHOTO).

### Façades (PHOTO)
- Côté cour, relevés sur les photos :
  - avant-corps à fronton et oculus ;
  - porte d'entrée entre deux œils-de-bœuf ovales et deux lanternes ;
  - fenêtres à petits-bois, bandeau, chaînes d'angle ;
  - lucarnes à fronton du corps de logis ;
  - lucarnes cintrées des blocs d'angle ;
  - petites lucarnes des ailes.
- Côté parc : 7 travées au corps de logis, grandes portes-fenêtres et lucarnes cintrées aux blocs d'angle.
  Positions **approximatives** (une seule photo, de biais).
- Perron côté parc : palier devant la porte centrale, volée de marches le long de la façade descendant vers
  l'**ouest**, rampe en fer forgé (PHOTO, confirmé par trois photos). Nombre de marches calculé avec le
  LiDAR : le parc est environ 1,3 m plus bas que la cour.
- Annexe à toit plat (à l'est, côté parc) : fenêtre, porte à quelques marches, fenêtre (PHOTO ancienne en
  noir et blanc ; positions approximatives).
- Caisses à orangers devant la façade sur le parc (PHOTO ; nombre et positions approximatifs).
- Ailes : portes charretières cintrées, portes, fenêtres, oculus, treilles de vigne sur les murs et bande
  pavée le long des façades (PHOTO).
  - Le nombre exact et l'ordre des ouvertures sont **approximatifs** (photos partielles).
  - Le mur de l'aile côté extérieur n'a pas été photographié : il est laissé nu.
- Couleurs des murs, ardoises, tuiles et menuiseries : PHOTO.
- Cheminées : position et hauteur MESURÉES (LiDAR), section d'après PHOTO.
- Grille de la cour, d'après PHOTO :
  - mur bahut, grille à barreaux ;
  - piliers à pots à feu, grands piliers du portail ;
  - haies basses de part et d'autre.
  - Le portail est représenté **ouvert**. Son couronnement en fer forgé est **simplifié**.
- Épis de faîtage du corps de logis : PHOTO, dessin **simplifié**.

### Colombier
- C'est le pavillon au **bout de l'aile ouest**, côté portail (indiqué par la famille).
- Les lucarnes à trou d'envol et le treillage du mur sud viennent de la PHOTO.
- Intérieur (PHOTO `colombier-interieur-*`), visitable :
  - murs chaulés couverts de boulins (niches à pigeons) en grille, avec leurs seuils et des larmiers ;
  - échelle tournante : arbre central, bras haut et bas, échelle ;
  - charpente apparente : entraits croisés, arêtiers, chevrons, contrefiches, lattes sous la tuile ;
  - ampoule accrochée à l'arbre.
  - Le nombre exact de boulins n'est pas compté : grille régulière SUPPOSÉE.
  - Épaisseur des murs (0,6 m) SUPPOSÉE.
  - La **porte d'accès côté cour est SUPPOSÉE** : on ne l'a pas vue sur les photos.
- Le toit de l'aile ouest s'arrête désormais contre le mur du colombier, pour dégager son intérieur.

### Puits
- Il est à l'**intérieur**, d'après la famille : il n'est pas modélisé. L'objet rond repéré au sud du château a
  été retiré.

### Ferme et autres bâtiments
- Ils sont représentés en volumes simples et neutres : emprise BD TOPO, hauteurs LiDAR. Ils ne sont
  volontairement pas détaillés.

## Intérieur : le rez-de-chaussée du logis
On y entre par la porte de la cour (vestibule), la porte-fenêtre de la cuisine, la porte du perron côté parc
(hall), les portes-fenêtres du billard ou la porte de la chapelle ; on passe ensuite d'une pièce à l'autre à
pied, portes ouvertes.

### Plan
- Répartition des pièces : PLAN dessiné à la main par la famille (`photos/plan-rez-de-chaussee-main.jpg`).
  - Côté parc, d'ouest en est : salle à manger, hall, salon de jeux, salle de billard, puis la chapelle dans
    l'annexe à toit plat.
  - Côté cour : cuisine (sous la salle à manger), hall d'entrée (le « hall » côté cour, derrière la porte d'entrée).
- Corrections de la famille (avec une vidéo du hall d'entrée) :
  - Hall d'entrée : de chaque côté, 3 marches de pierre et un palier mènent à une porte ; à gauche, la cuisine.
    De chaque côté, un grand escalier de pierre part du palier, juste à droite de la porte, et monte au 1er étage
    (pas d'arcade).
  - La cuisine : porte vers le hall d'entrée, et porte pile en face vers une pièce non modélisée (fermée). Son sol
    est plus haut que le hall (pas d'autre escalier). Très grande pièce ; table perpendiculaire à la fenêtre.
  - Chapelle : l'autel est face à la porte du billard, le grand tableau sur le mur de droite en entrant.
  - Salle à manger : plus longue que large, table dans la longueur. Sa porte du fond est une porte simple.
  - La porte du haut des marches de droite mène à un bureau, non modélisé faute de photo.
  - Salon de jeux plus grand ; ses portes (vers le hall et vers le billard) sont côté fenêtres, avec un passage
    libre entre les deux.
  - Les parties hachurées du plan (bloc nord-ouest, côté cour à l'est du vestibule, ailes) ne sont pas
    modélisées : leurs portes restent fermées.
- Le plan n'a pas de cotes. Les dimensions sont calées sur les emprises (BD TOPO) et sur les fenêtres des
  façades. Sont SUPPOSÉS :
  - les cloisons, placées entre les fenêtres ;
  - le mur de refend, à mi-profondeur du logis ;
  - l'épaisseur des murs (0,4 à 1 m) ;
  - les hauteurs sous plafond (4,3 m au logis, 3,9 m au billard, 4,1 m au hall d'entrée) ;
  - la largeur du hall d'entrée (8,4 m), calée sur l'avant-corps et les deux œils-de-bœuf de la façade cour ;
  - la hauteur du sol de la cuisine : 45 cm, le niveau du palier des 3 marches ;
  - les dimensions de la cuisine (9 × 6,8 m) : elle déborde sur le bloc nord-ouest ;
  - les dimensions de la salle à manger (6,3 × 4,8 m) ; la photo est prise depuis son bout est ;
  - la profondeur du salon de jeux (7,6 m), qui dépasse le mur de refend.
- Les portes entre les pièces : leur côté du mur vient des PHOTOS, leur position exacte est SUPPOSÉE.
  - Hall d'entrée ↔ cuisine : porte en haut des 3 marches (VIDÉO, famille) ; sur la photo de la cuisine, c'est
    la porte à droite de la cheminée.
  - Hall d'entrée → porte de droite, en haut des 3 marches : fermée (partie non modélisée).
  - Salle à manger : la porte du fond (PHOTO) reste fermée ; elle ne mène pas à la cuisine.
  - Hall côté parc ↔ hall d'entrée : grand passage.
  - Hall côté parc ↔ salon de jeux : porte double, côté fenêtres (famille).
  - Salon de jeux ↔ billard : porte en enfilade (PHOTO).
  - Billard ↔ chapelle : porte double (PHOTO).
  - Salle à manger ↔ hall : porte SUPPOSÉE (hors des photos).
  - Pour la visite, toutes les portes intérieures sont **ouvertes**, même quand elles sont fermées sur les
    photos.

### Décor et mobilier (PHOTOS des pièces)
Dans toutes les pièces, les positions et les tailles sont **approximatives**, et les meubles ont des formes
simplifiées (maquette).
- **Hall d'entrée** (vestibule voûté côté cour, `hall-vestibule-vers-cour` et VIDÉO) :
  - pierre de taille, pilastres, arcs doubleaux et voûte à faux joints ;
  - aux deux bouts, 3 marches, un palier, une porte de bois sombre et une urne sur une gaine ;
  - deux grands escaliers de pierre qui partent des paliers, le long d'un noyau de pierre, avec une urne au palier
    haut. Après le premier tournant, leur forme est SUPPOSÉE. L'étage n'est pas modélisé : un cordon ferme
    l'escalier et la suite se perd dans l'ombre ;
  - sol de carreaux blancs à cabochons bleu nuit ;
  - imposte en vitrail bleu et rouge, bancs de pierre.
- **Hall côté parc** (`hall-grande-salle-cheminee`) :
  - damier de marbre rouge et blanc ;
  - plafond à poutres et solives blanches ;
  - grande cheminée sculptée à médaillon ;
  - volets intérieurs fermés ;
  - lustre et appliques de fer ;
  - fauteuils Louis XIII, statue de bois, meuble sculpté.
  - Le motif du médaillon est simplifié.
- **Salle à manger** (`salle-a-manger`) :
  - damas encadré de boiseries blanches à filets gris-bleu ;
  - alcôve cintrée avec vitrine d'argenterie ;
  - cheminée de marbre blanc, miroir doré, pendule ;
  - lustre de cristal ;
  - table ovale à nappe jaune et ses chaises ;
  - grand meuble sculpté.
- **Cuisine** (`cuisine`) :
  - murs vert d'eau, poutres blanches, dallage clair ;
  - cheminée de pierre et trophée de cerf ;
  - vaisselier aux cuivres ;
  - longue table et chaises housées, suspensions ;
  - piano de cuisson.
- **Salon de jeux** (`salon-de-jeux`) :
  - boiseries vertes, toiles peintes en camaïeu (paysages **simplifiés**), miroirs ;
  - rosace, lustre de cristal ;
  - parquet Versailles, tapis d'Aubusson ;
  - tables de jeu et échiquier ;
  - harpe, buste, commode.
- **Salle de billard** (`billard-vue-ensemble`, `billard-vers-ouest`) :
  - boiseries ocre, plafond à caissons octogonaux ;
  - billard français, lustres à abat-jour rouges ;
  - vitrine, rideaux à fleurs, gravures, cornes.
  - Mur ouest, désormais connu : cheminée, appliques et porte vers le salon de jeux.
- **Chapelle** (`chapelle-interieur`) :
  - murs chaulés ;
  - charpente de chêne apparente (entraits, poinçons, chevrons, voliges) ;
  - grandes dalles, autel de chêne clair, croix, icônes ;
  - grand tableau, stalles, chaises paillées, lustres de laiton.
  - La fenêtre du mur est est SUPPOSÉE : on n'en voit que l'embrasure.
  - L'annexe a un toit plat vu de dehors (LiDAR). La charpente intérieure est logée dessous : à vérifier.
- Les tableaux ne sont pas reproduits : ce sont des aplats de couleur. Les photos de famille et les souvenirs
  viendront plus tard.

## Famille : Manou et les chiens

- **D'après la photo :** cheveux courts blond cendré, lunettes, collier fin, gilet bleu marine ouvert,
  haut rayé rose / blanc / gris, pantalon noir, chaussures bordeaux.
- **Supposé :**
  - taille d'environ 1,62 m ;
  - figurine sans traits du visage (style maquette) ;
  - posée au milieu de l'allée de gravier de la cour, face au portail.
- **Chiens : Tosca et Ultra** (famille), bergers malinois d'après les deux photos.
  - Tosca a le collier violet, Ultra le collier orange (famille).
  - Ils restent dehors pendant la visite guidée.
- **Textes de la visite guidée :** Manou ne dit plus que le nom de chaque lieu (demande de la famille).
- **Photo :** non publiée dans le site, elle n'a servi que de modèle.

## Famille : le grand-père

- **D'après la photo :** crâne dégarni, cheveux blancs très ras sur l'arrière et les côtés, lunettes, gilet zippé taupe,
  col de polo bleu-vert, chemise à carreaux bleus, jean, chaussures marron.
- **Nom et place (famille) :** **Paddy**, toujours assis en bout de table, face à la fenêtre (côté cour).
- **Supposé :**
  - taille d'environ 1,75 m ;

- **Rôti de bœuf :** posé sur la table, avec une saucière. Si on accepte, une part arrive dans l'assiette posée à côté de lui.

## Intérieur : le premier étage (palier et salon)

Fichier : `tools/premier_etage.json`, construit par le même script que le rez-de-chaussée
(`blender -b --factory-startup --python tools/blender/build_logis.py -- tools/premier_etage.json`).

- **Ce que la famille a décrit :**
  - les deux escaliers du hall d'entrée se rejoignent sur un demi-palier, avec une grande tapisserie au mur ;
  - 5 marches mènent ensuite au palier de l'étage, au-dessus du hall d'entrée ;
  - en arrivant : une fenêtre sur la cour, la statue équestre de Louis XIV devant (PHOTO), une grande armoire de chaque côté ;
  - une porte à gauche et une à droite, pile au-dessus des portes du bureau et de la cuisine ;
  - des escaliers montent au grenier, comme au rez-de-chaussée ;
  - derrière la porte de gauche (côté bureau) : le salon (PHOTO), fenêtres côté cour seulement ;
  - au bout gauche du mur d'entrée du salon : la porte du bureau du grand-père (à faire plus tard).
- **Palier, d'après la 2e photo :** sol de carreaux blancs à cabochons noirs ; store de voilage blanc devant
  la fenêtre ; statue sur un haut socle de brèche rouge mouluré, dalle noire, le cheval marche vers la cuisine ;
  sellette-colonne avec candélabre de laiton à 3 bras à gauche de la fenêtre ; armoires à pointes de diamant
  (sombre côté salon, merisier côté cuisine) ; portes cintrées peintes vert olive dans un encadrement de pierre.
  Supposé : la porte du salon est pareille à celle de la cuisine (seule celle-ci est sur la photo).
- **Perron côté parc (PHOTO) :** escalier double, une volée de chaque côté du palier, parallèles à la façade,
  rampe en fer forgé à volutes.
- **On monte et on descend avec la touche E**, au pied des escaliers du hall d'entrée et devant les arches
  du demi-palier. Les escaliers eux-mêmes ne se parcourent pas à pied.
- **Supposé :**
  - hauteur du plancher de l'étage : 5,40 m au-dessus du hall d'entrée, calée sur le bandeau et les fenêtres de la façade ;
  - demi-palier 85 cm plus bas (5 marches de 17 cm) ;
  - palier voûté en pierre, comme le hall d'entrée ;
  - sujet de la tapisserie : une verdure (arbres, un cerf). Le vrai sujet reste à préciser ;
  - salon de 6 m × 7,7 m, 4 m sous plafond, une seule fenêtre : la façade côté cour n'en montre qu'une à cet endroit.
    Il ne peut pas être plus long vers l'est : le pavillon central s'arrête là (le bloc voisin n'a pas d'étage) ;
- **Disposition du salon (PHOTO prise de la porte, en biais vers le fond à gauche, et famille) :**
  - à gauche en entrant, le piano à queue (couvercle fermé, livres et roses) ; derrière, la table ronde à nappe jaune ;
  - au centre, sur le grand tapis, la causeuse à balustres dos à la porte, les bergères et la table basse, face à la cheminée ;
  - au fond, de gauche à droite : porte blanche, lampadaire, cabinet noir et doré, cheminée et miroir entre deux portraits ovales,
    télévision, lampe, porte beige ;
  - mur de gauche : bas de buffet vitré et statuette, grand portrait rond, porte beige, petit meuble vitré ;
  - côté fenêtre : radiateur, petit bureau, fauteuil crapaud, fauteuil de velours au premier plan ;
  - pièces derrière les autres portes (au-dessus de la cuisine, portes du fond du salon) : non modélisées, portes fermées ;
  - grenier non modélisé : cordon au pied des escaliers.
- **Correction au passage :** le bandeau de pierre de la façade n'est plus une dalle pleine qui traversait l'étage.
  Les noyaux des escaliers du hall ne dépassent plus du plafond.

## Photos encore utiles (à déposer dans `/photos`)
1. La porte du colombier (où se trouve-t-elle ?).
2. Le mur de la salle à manger côté fenêtres, et la porte vers le hall.
3. Le vestibule vu depuis la porte de la cour (vers le hall).
4. Les ailes vues de l'extérieur de la cour (côté ouest et côté est).
5. Le portail fermé, de face, pour dessiner son couronnement.

Des photos prises « de face, à hauteur d'homme, en entier » sont les plus utiles pour les proportions.

## Effets de lumière et lumière renvoyée (décembre 2026)
- Halo (bloom) seulement à l'intérieur, sur les ampoules et les bougies des lustres ; dehors il voilait les arbres devant le ciel.
- Fenêtres vues de l'intérieur : un peu plus lumineuses (×1,5), sans halo.
- Vitres de l'extérieur : verre lisse qui reflète discrètement le ciel (reflet volontairement modéré, à la demande).
- Ombres du soleil : carte de 4096 px (≈ 3,7 cm par point).
- Extérieur : la lumière renvoyée (pelouse, gravier, murs) est précalculée dans Blender pour le soleil d'été ; en hiver
  (`?saison=hiver`) on garde la même, l'écart est faible. Le sol autour du château y est une couleur moyenne herbe/gravier.
- Intérieurs : lumière recalculée à 384 échantillons (moins de taches) ; fauteuils, canapés et guéridons 3D la reçoivent aussi.
- `?sans_effets` revient au rendu sans effets ; `?rebonds=0` coupe la lumière renvoyée dehors.
- Fenêtres des intérieurs : les panneaux blancs « jour » sont retirés ; la visite dessine d'abord le dehors avec sa
  lumière, puis les pièces par-dessus avec la leur. On voit donc le vrai parc, la cour et le ciel par les fenêtres
  (sans vitre visible depuis l'intérieur). La lumière précalculée des pièces reste celle d'avant.
- Porte billard / chapelle : le mur extérieur du château, pris dans l'épaisseur du mur entre les deux pièces, est
  recouvert par la pièce d'à côté : on voit la chapelle depuis le billard et inversement.

## Arbres plus réalistes (piste 4)

- Les arbres restent **générés** (pas d'espèces réelles relevées) : tronc légèrement sinueux, 4 à 7 charpentières, branches secondaires, rameaux en cartes de petites feuilles (feuilles CC0 LeafSet024, ambientCG), sapins en étages de branches tombantes.
- Le feuillage bouge doucement au vent (calcul sur la carte graphique, sans coût notable).
- Coût mesuré : environ +0,45 million de triangles par image (1,5 à 1,7 M au total), même nombre d'appels de dessin. La fluidité sur le Mac M1 reste à vérifier (`?fps`).
- Hiver (`?saison=hiver`) : le bas du tronc paraît plus clair que le haut (au soleil contre à l'ombre des branches) ; non corrigé, la version été est celle retenue.
