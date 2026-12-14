# Ce qui est mesuré, ce qui est supposé, ce qui manque

Légende :
- **MESURÉ** : données IGN (LiDAR HD 50 cm, orthophoto 20 cm, BD TOPO).
- **PHOTO** : relevé sur les photos de la famille (`/photos`) ou indiqué par elle.
- **SUPPOSÉ** : hypothèse à vérifier.
- **ABSENT** : pas encore modélisé, faute d'information.

Toutes les valeurs sont dans `tools/chateau.json` et `tools/salle_billard.json`, chacune avec sa source.

## Terrain et parc
- Relief : MESURÉ (LiDAR HD, MNT, maille ramenée à 1,25 m).
- Couleurs du sol (allées, piscine, étang) : MESURÉ (orthophoto simplifiée en aplats, ombres atténuées).
- Les quatre pelouses de la cour : MESURÉES (zones vertes de l'orthophoto), rendues en vert franc comme
  sur la photo de drone.
- Arbres : position, hauteur et largeur MESURÉES (2 773 houppiers détectés au LiDAR).
  - Couleur tirée de l'orthophoto.
  - Forme (boule facettée) SUPPOSÉE, volontairement stylisée.
- Massifs et mobilier de jardin : ABSENTS. Le vase sur piédestal côté parc, visible sur une photo, n'est pas
  encore placé.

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

## Intérieur : la salle de billard
- Emplacement : rez-de-chaussée, partie droite (est) du corps principal, fenêtres sur le parc (indiqué par la
  famille). On la voit sur la photo de la façade nord (boiseries ocre derrière les deux grandes
  portes-fenêtres).
- Dimensions de la pièce (9,9 × 5,8 m) : intérieur du bloc nord-est (BD TOPO), avec des murs de 0,4 m
  SUPPOSÉS. Hauteur sous plafond (3,9 m) SUPPOSÉE.
- Décor et mobilier, d'après PHOTO `billard-vue-ensemble` :
  - boiseries ocre à panneaux moulurés ;
  - plafond à caissons octogonaux ;
  - parquet ;
  - billard français (sans trous), tapis bleu-vert, bois de palissandre ;
  - deux lustres à abat-jour rouges ;
  - vitrine à fond rouge et porcelaines ;
  - rideaux à fleurs ;
  - canapés et fauteuils à fleurs, banquettes ;
  - guéridon en marbre, tapis persan, chemin de tapis ;
  - gravures et trophée de cornes.
  - Positions et tailles **approximatives** ; les formes des meubles sont simplifiées (maquette).
- Le mur ouest (derrière le photographe) n'a pas été photographié : il ne porte que des boiseries
  (SUPPOSÉ). La cheminée éventuelle est ABSENTE.
- On entre dans la salle depuis le parc, devant une des deux portes-fenêtres, ou depuis la cour, devant la
  petite porte du bloc d'angle. C'est un raccourci de visite : les couloirs ne sont pas modélisés.

## Photos encore utiles (à déposer dans `/photos`)
1. La porte du colombier (où se trouve-t-elle ?).
2. Le mur de la salle de billard du côté de la porte d'entrée (ouest), et le plafond de face.
3. Les ailes vues de l'extérieur de la cour (côté ouest et côté est).
5. Le portail fermé, de face, pour dessiner son couronnement.

Des photos prises « de face, à hauteur d'homme, en entier » sont les plus utiles pour les proportions.
