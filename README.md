# Château de la Chèze – visite 3D libre

Maquette 3D du château de la Chèze (86190 Latillé), à visiter dans le navigateur à la première personne
(clavier, souris, manette). Style maquette soignée, construite à partir des données ouvertes de l'IGN.

## Commandes de la visite

| Action | Clavier / souris | Manette |
|---|---|---|
| Marcher | Z Q S D (ou W A S D) / flèches | stick gauche |
| Regarder | souris | stick droit |
| Courir | Maj | gâchette droite (RT/R2) |
| Sauter | Espace | A |
| Vue d'oiseau (vol) | V, puis E / A pour monter / descendre | Y, gâchettes pour monter / descendre |
| Entrer / sortir (logis, colombier), monter / descendre l'escalier | E, quand l'invite s'affiche | X |
| Lieux remarquables | 1 à 9, puis 0 (et le menu) | croix ← → |
| Menu | Échap | Start |
| Dans le menu : choisir / valider / revenir | flèches, Entrée, Échap | croix ou stick, A, B |

## Personnaliser l'écran d'accueil

Le fichier **`public/config.json`** contient la ligne de dédicace affichée sous le titre :

```json
{ "dedicace": "Pour la famille, Noël 2026" }
```

Laisser `""` pour ne rien afficher. Pas besoin de toucher au code.

## Ajouter la famille

Le fichier **`public/famille.json`** décrit les membres de la famille présents dans la visite.
Pour l'instant :
- **Manou**, dans la cour, avec Tosca et Ultra. On lui parle avec **E** (manette : **X**) ; elle propose une
  visite guidée du château (les chiens restent dehors) ;
- **Paddy** (le grand-père), à table dans la cuisine, devant un rôti de bœuf. Il en propose ; si on accepte, une part
  arrive dans l'assiette posée à côté de lui.

Pendant un dialogue, la souris est libre pour cliquer les réponses ; on ne marche plus mais on peut **regarder autour** en glissant avec le clic maintenu sur la scène (ou stick droit, ou glisser du doigt).

- `position` : où se tient le personnage (`x`, `z` en mètres, `regard` = orientation ; `y` = hauteur du sol
  pour un personnage à l'intérieur). `interieur` : `"logis"` si le personnage est dans le château.
- `objets` : ce qui est posé à côté de lui (`"roti"`, `"assiette"`).
- `apparence` : taille, couleurs (peau, cheveux, haut rayé ou à carreaux, gilet, pantalon, chaussures), lunettes,
  collier, `"assis": true`, `"coiffure": "degarni"`.
- `chiens` : couleur du pelage, du masque et du collier de chaque chien.
- `dialogue` : toutes ses phrases et le texte des boutons (`reponse_oui` = ce qu'il dit quand on accepte).
- `visite` : les étapes de la visite guidée, dans l'ordre. Chaque étape a un `texte`, et soit un `lieu`
  (nom d'un lieu du menu, ex. `"L'étang"`), soit une `vue` (pièce du rez-de-chaussée, ex. `"logis:cuisine"`).
  Option `"guide": { "devant": 2.8, "cote": 0.9 }` pour placer Manou plus près ou plus loin dans l'image.

Dans le dialogue : flèches (ou croix) pour choisir, Entrée / E (ou A) pour valider, Échap (ou B) pour arrêter.

## Lancer en local

```bash
npm install
npm run dev
```

## Chaîne de fabrication (tout est régénérable par scripts)

```
IGN (LiDAR HD, BD ORTHO, BD TOPO) ─ tools/fetch_ign.py ─> data/raw/          (non versionné)
data/raw ─ tools/build_terrain.py ─> public/assets/terrain/ (relief + texture maquette)
data/raw ─ tools/build_trees.py   ─> public/assets/data/trees.json (arbres mesurés au LiDAR)
tools/chateau.json + data/raw ─ tools/analyze_buildings.py ─> data/processed/scene.json
tools/chateau.json + scene.json ─ Blender (headless) tools/blender/build_models.py ─> public/assets/models/batiments.glb
tools/rez_de_chaussee.json ─ Blender (headless) tools/blender/build_logis.py ─> public/assets/models/rez_de_chaussee.glb
tools/premier_etage.json   ─ build_logis.py -- tools/premier_etage.json ─> public/assets/models/premier_etage.glb
tools/colombier.json     ─ Blender (headless) tools/blender/build_colombier.py ─> public/assets/models/colombier.glb
                                                    (les intérieurs écrivent public/assets/data/interieurs.json)
batiments.blend ─ Blender (headless) tools/blender/bake_ao.py ─> batiments.glb avec UV + occlusion ambiante précalculée
Poly Haven, ambientCG ─ node tools/build_textures.mjs ─> public/assets/textures/ (KTX2, ciel HDRI, occlusion)
```

`make all` enchaîne tout (Python 3 avec numpy, scipy, shapely, pillow, opencv ; Blender 4.2).
Pour corriger le château : modifier **`tools/chateau.json`** (dimensions, hauteurs, couleurs, fenêtres,
lucarnes, grille ; chaque élément indique sa source), puis `make models`. Les pièces du rez-de-chaussée (vestibule,
hall, salle à manger, cuisine, salon de jeux, billard, chapelle) se corrigent de la même façon dans
**`tools/rez_de_chaussee.json`** (dimensions, niveau du sol, portes, marches et escaliers, décor, position des meubles, couleurs), le palier et le salon du premier étage dans **`tools/premier_etage.json`**, l'intérieur du colombier
dans **`tools/colombier.json`** (boulins, échelle tournante). Les fichiers `data/processed/*.blend` permettent d'inspecter le
résultat dans Blender. Les outils de géométrie communs sont dans `tools/blender/geo.py`.

Détail des hypothèses et photos manquantes : [docs/HYPOTHESES.md](docs/HYPOTHESES.md).
Captures d'écran des étapes : [docs/captures/](docs/captures/).

## Rendu réaliste et fluidité

- Textures et ciel : voir [docs/CREDITS.md](docs/CREDITS.md) (toutes CC0). Extérieur, intérieurs du logis et colombier :
  textures PBR ; occlusion ambiante (dehors) et lumière complète (intérieurs : soleil, ciel, lampes, rebonds)
  précalculées dans Blender (`tools/blender/bake_ao.py [-- <modèle>]`). Meubles CC0 : `tools/fetch_models.py`.
- **`?fps`** dans l'adresse affiche les images par seconde, la résolution de rendu, le nombre d'appels de dessin et de triangles.
- La résolution de rendu baisse automatiquement d'un cran si la machine reste sous 50 images par seconde (télé),
  et remonte quand elle a de la marge.
- Été par défaut ; **`?saison=hiver`** : version d'hiver (feuillus sans feuilles, herbe plus terne, soleil bas).

## Données

- LiDAR HD IGN (MNT et MNS à 50 cm), BD ORTHO 20 cm, BD TOPO — © IGN, licence ouverte Etalab 2.0.
- Zone couverte : carré de 800 m centré sur le château.

## Mise en ligne (Vercel)

Le site est un site statique (Vite). `vercel.json` ajoute l'en-tête `X-Robots-Tag: noindex` ; la page contient
aussi `<meta name="robots" content="noindex">` et `robots.txt` interdit l'indexation.
