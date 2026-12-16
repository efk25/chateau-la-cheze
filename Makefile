# Régénération des données et modèles (voir README)
BLENDER ?= blender

all: data terrain textures models

data:          ## télécharge les données IGN (LiDAR HD, ortho, BD TOPO)
	python3 tools/fetch_ign.py

terrain:       ## relief, texture maquette, arbres
	python3 tools/build_terrain.py
	python3 tools/build_trees.py

models:        ## bâtiments, rez-de-chaussée et premier étage du logis, colombier : tools/*.json -> Blender -> glTF
	python3 tools/analyze_buildings.py
	python3 tools/fetch_models.py
	$(BLENDER) -b --factory-startup --python tools/blender/build_models.py
	$(BLENDER) -b --factory-startup --python tools/blender/build_logis.py
	$(BLENDER) -b --factory-startup --python tools/blender/build_logis.py -- tools/premier_etage.json
	$(BLENDER) -b --factory-startup --python tools/blender/build_colombier.py
	$(BLENDER) -b --factory-startup --python tools/blender/bake_ao.py
	for m in rez_de_chaussee premier_etage colombier; do $(BLENDER) -b --factory-startup --python tools/blender/bake_ao.py -- $$m; done
	ONLY=ao,lum node tools/build_textures.mjs

textures:      ## textures PBR, ciel, rameaux des arbres (téléchargement CC0 + compression KTX2)
	node tools/build_textures.mjs

captures:      ## captures d'écran
	npm run build
	node tools/captures.mjs docs/captures/vue

.PHONY: all data terrain models textures captures
