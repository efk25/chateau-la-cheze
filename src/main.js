import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { loadTerrain } from './terrain.js';
import { loadTrees } from './trees.js';
import { Player } from './player.js';
import { PLACES } from './places.js';
import { World } from './world.js';
import { asset } from './asset.js';
import { setupFamille } from './famille.js';
import { effets, EFFETS } from './effets.js';
import { SUN_DIR, BRUME, LUMIERE, ENV_DEDANS, ciel, cielInterieur, habiller, terrainRealiste, cadence } from './rendu.js';

const canvas = document.getElementById('scene');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: !EFFETS,   // avec les effets, l'anticrénelage est fait dans le rendu intermédiaire
  powerPreference: 'high-performance' });
const MAX_RATIO = Math.min(devicePixelRatio, 1.5);
renderer.setPixelRatio(MAX_RATIO);
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;   // filtrage doux (rayon : sun.shadow.radius)
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;

const scene = new THREE.Scene();
scene.background = BRUME;
scene.fog = new THREE.FogExp2(BRUME, 0.0017);   // brume légère : le lointain se fond dans l'horizon

const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.1, 4000);

// Soleil d'été (hiver avec ?saison=hiver, cf. rendu.js), lumière du ciel HDRI (scene.environment) et un peu de lumière d'appoint.
// Ombres : carte de 4096 px sur 150 m autour du visiteur, adoucies (PCF).
const EXT = { hemi: LUMIERE.hemi, soleil: LUMIERE.soleil[1] };   // ciel / sol (lumière renvoyée, chaude)
const hemi = new THREE.HemisphereLight(EXT.hemi[0], EXT.hemi[1], EXT.hemi[2]);
scene.add(hemi);
const sun = new THREE.DirectionalLight(LUMIERE.soleil[0], EXT.soleil);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);   // ombres fines (3,7 cm par point) au pied des murs et sous les arbres
const S = 75;
Object.assign(sun.shadow.camera, { left: -S, right: S, top: S, bottom: -S, near: 1, far: 700 });
sun.shadow.bias = -0.0003;
sun.shadow.normalBias = 0.05;
sun.shadow.radius = 3;   // pénombre douce
scene.add(sun, sun.target);

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

const $ = (id) => document.getElementById(id);
const progress = $('progress');

async function init() {
  progress.textContent = 'relief';
  const manifeste = await (await fetch(asset('/assets/textures/textures.json'))).json();
  const terrain = await loadTerrain();
  scene.add(terrain.group);
  await terrainRealiste(renderer, terrain.mesh, manifeste);
  const cielMesh = await ciel(renderer, scene, manifeste);
  scene.add(cielMesh);

  progress.textContent = 'arbres';
  const trees = await loadTrees(undefined, renderer);
  scene.add(trees.group);

  const world = new World(terrain, trees.colliders);

  progress.textContent = 'bâtiments';
  const gltf = new GLTFLoader();
  const vitres = [];   // vitres du château : opaques, masquées quand on regarde dehors depuis une pièce
  const dedans = [];   // intérieurs : affichés seulement quand on y est (moins de triangles dehors)
  const dehors = [terrain.group, trees.group, cielMesh];   // ce qui se voit par les fenêtres (rendu à part, cf. dessiner)
  for (const name of ['batiments', 'rez_de_chaussee', 'premier_etage', 'colombier']) {
    try {
      const g = await gltf.loadAsync(asset(`/assets/models/${name}.glb`));
      g.scene.traverse((o) => {
        if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
      });
      await habiller(renderer, g.scene, manifeste, name);
      // vitres : reflet du ciel à leur propre intensité (celle de la scène est réglée pour la lumière d'ambiance)
      g.scene.traverse((o) => {
        if (o.material?.userData.vitre) {
          o.material.envMap = scene.environment; o.material.envMapRotation.copy(scene.environmentRotation);
          vitres.push(o);
        }
      });
      if (name !== 'batiments') { g.scene.visible = false; dedans.push(g.scene); } else dehors.push(g.scene);
      scene.add(g.scene);
      world.addMeshes(g.scene);
    } catch (e) { console.info('modèle absent :', name, e.message); }
  }
  try {
    const fp = await (await fetch(asset('/assets/data/emprises.json'))).json();
    world.addFootprints(fp);
  } catch { /* pas encore de bâtiments */ }

  const player = new Player(camera, canvas, world);

  // Intérieurs : on y entre (et on en sort) par une porte signalée à l'écran, touche E / bouton X
  let interiors = [];
  try { interiors = await (await fetch(asset('/assets/data/interieurs.json'))).json(); } catch { /* aucun intérieur */ }
  // Lumières des lustres et lampes : un petit nombre de PointLight (toujours les mêmes, pas de recompilation des
  // shaders), placées à chaque instant sur les sources les plus proches du visiteur, dans sa pièce d'abord.
  const POOL = Array.from({ length: 6 }, () => {
    const p = new THREE.PointLight(0xffc98f, 0, 10, 2);
    scene.add(p);
    return p;
  });
  let inside = null, room = null, lightTimer = 0;
  const inPoly = (x, z, pts) => {
    let c = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const [xi, zi] = pts[i], [xj, zj] = pts[j];
      if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) c = !c;
    }
    return c;
  };
  const envDehors = scene.environment, envDedans = cielInterieur(renderer);
  let amb = null;   // ambiance de la pièce où l'on est (null dehors)
  const appliquer = (a) => {
    hemi.color.set(a ? a.ciel : EXT.hemi[0]);
    hemi.groundColor.set(a ? a.sol : EXT.hemi[1]);
    hemi.intensity = a ? a.intensite : EXT.hemi[2];
    sun.intensity = a ? a.soleil : EXT.soleil;
    // intérieurs : lumière d'ambiance de la pièce, lampes, et reflets d'une pièce claire au lieu du ciel
    scene.environment = a ? envDedans : envDehors;
    scene.environmentIntensity = a ? ENV_DEDANS : LUMIERE.env;
  };
  const setAmbiance = (a) => { amb = a; appliquer(a); rendu.ambiance(!!a); };
  // Dedans, deux passes : d'abord le dehors (terrain, arbres, château, ciel) avec la lumière du dehors, puis les
  // pièces par-dessus avec leur propre lumière (profondeur remise à zéro). Là où les pièces n'ont rien
  // (fenêtres, porte entre deux pièces séparées par un mur épais), le dehors reste visible ; le mur extérieur
  // pris dans l'épaisseur d'une porte intérieure est recouvert par la pièce d'à côté.
  const dessiner = () => {
    if (!inside) { renderer.render(scene, camera); return; }
    for (const g of dedans) g.visible = false;
    for (const v of vitres) v.visible = false;
    appliquer(null);
    renderer.render(scene, camera);
    for (const g of dehors) g.visible = false;
    for (const g of dedans) g.visible = true;
    appliquer(amb);
    renderer.autoClear = false;
    renderer.shadowMap.autoUpdate = false;   // ombres du soleil déjà calculées à la première passe
    renderer.clearDepth();
    scene.background = null;   // un fond de couleur effacerait l'image du dehors
    renderer.render(scene, camera);
    scene.background = BRUME;
    renderer.autoClear = true;
    renderer.shadowMap.autoUpdate = true;
    for (const g of dehors) g.visible = true;
    for (const v of vitres) v.visible = true;
  };
  const rendu = effets(renderer, scene, camera, dessiner);   // halo de lumière (effets.js)
  const updateLights = () => {
    const ls = inside ? [...inside.lumieres] : [];
    const d = (l) => Math.hypot(l.x - player.pos.x, l.z - player.pos.z) + (room && l.piece && l.piece !== room.id ? 12 : 0);
    ls.sort((a, b) => d(a) - d(b));
    POOL.forEach((p, i) => {
      const l = ls[i];
      p.intensity = l ? l.intensite : 0;
      if (l) { p.position.set(l.x, l.y, l.z); p.distance = l.portee; }
    });
  };
  // pièce où se trouve le visiteur (intérieurs à plusieurs pièces) : nom affiché et ambiance propre
  const updateRoom = () => {
    const r = inside?.pieces?.find((q) => inPoly(player.pos.x, player.pos.z, q.poly)) ?? null;
    if (r && r !== room) {
      room = r;
      setAmbiance(r.ambiance);
      $('place').textContent = r.nom;
      updateLights();
    }
  };
  const setInside = (it) => {
    inside = it;
    room = null;
    for (const g of dedans) g.visible = !!it;
    world.setInterior(it);
    // dedans : lumière d'ambiance propre à chaque intérieur, puis à chaque pièce (cf. interieurs.json)
    setAmbiance(it?.ambiance);
    updateLights();
  };
  const fade = async (fn) => {
    $('fade').classList.add('on');
    await new Promise((r) => setTimeout(r, 350));
    fn();
    $('fade').classList.remove('on');
  };
  const near = (h) => Math.hypot(player.pos.x - h.x, player.pos.z - h.z) < h.r;
  const findDoor = () => {
    if (player.fly) return null;
    if (inside) {
      for (const s of inside.sorties) if (s.int.some(near)) return { label: `E : sortir vers ${s.vers}`, go: () => { setInside(null); player.teleport(s.dehors); $('place').textContent = ''; } };
      // escaliers : passage vers un autre niveau du logis (rez-de-chaussée <-> étage)
      for (const s of inside.passages ?? []) {
        const it = interiors.find((x) => x.id === s.vers);
        if (it && s.int.some(near)) return { label: `E : ${s.label}`, go: () => { setInside(it); player.teleport({ ...s.arrivee, y: it.sol }); toast(it.nom); updateRoom(); } };
      }
      return null;
    }
    for (const it of interiors)
      for (const s of it.sorties)
        if (s.ext.some(near)) {
          const nom = s.entree ?? it.nom.replace(/^La /, 'la ').replace(/^Le /, 'le ');
          return { label: `E : entrer dans ${nom}`, go: () => { setInside(it); player.teleport({ ...s.dedans, y: it.sol }); toast(nom[0].toUpperCase() + nom.slice(1)); $('place').textContent = it.nom; updateRoom(); } };
        }
    return null;
  };
  let door = null;
  player.events.addEventListener('interact', () => { if (door) { const d = door; door = null; if (d.direct) d.go(); else fade(d.go); } });

  let placeIdx = 0;
  const goPlace = (i) => {
    placeIdx = (i + PLACES.length) % PLACES.length;
    const p = PLACES[placeIdx];
    const it = p.interieur && interiors.find((x) => x.id === p.interieur);
    if (p.interieur && !it) { toast('Cette pièce n\'est pas encore chargée : rechargez la page'); return; }
    if (p.fly !== undefined && p.fly !== player.fly) { setInside(null); player.toggleFly(); }
    setInside(it || null);
    player.teleport(it ? { ...(it.arrivees?.[p.arrivee] ?? it.arrivee), y: it.sol } : p);
    if (p.fly) player.pos.y = p.y;
    toast(p.name);
    $('place').textContent = p.name;
    updateRoom();
  };
  player.events.addEventListener('place', (e) => PLACES[e.detail] && goPlace(e.detail));
  player.events.addEventListener('nextPlace', (e) => goPlace(placeIdx + e.detail));
  player.events.addEventListener('mode', (e) => ($('mode').textContent = e.detail ? "Vue d'oiseau (V pour redescendre)" : ''));
  player.events.addEventListener('menu', () => showMenu(true));

  // ---------- Menu d'accueil ----------
  // Vues : home (accueil), guide (commandes, avant d'entrer), lieux, aide. Clavier : flèches + Entrée, Échap = retour.
  // Manette : croix ou stick gauche, A = valider, B = retour, Start = entrer.
  const intro = $('intro');
  let menuOn = false, view = 'home', mPrev = null, mRepeat = 0, orbit = 0;
  PLACES.forEach((p, i) => {
    const b = document.createElement('button');
    b.innerHTML = `<kbd>${i < 10 ? (i + 1) % 10 : ''}</kbd><span></span>`;
    b.lastChild.textContent = p.name;
    b.onclick = () => { goPlace(i); enter(); };
    $('places').appendChild(b);
  });
  const buttons = () => [...intro.querySelectorAll(`#${view} button`)];
  let prevView = 'home';
  const openView = (v) => {
    prevView = view; view = v;
    for (const el of intro.querySelectorAll('.view')) el.classList.toggle('hidden', el.id !== v);
    const from = v !== 'home' ? null : intro.querySelector(`#home [data-open="${prevView}"]`);
    (v === 'lieux' ? buttons()[placeIdx] : from || buttons()[0])?.focus({ focusVisible: true });
  };
  intro.querySelectorAll('[data-open]').forEach((b) => (b.onclick = () => openView(b.dataset.open)));
  // déplacement du focus vers le bouton le plus proche dans la direction voulue
  const moveFocus = (dx, dy) => {
    const list = buttons(), cur = document.activeElement;
    if (!list.includes(cur)) return list[0]?.focus();
    const c = cur.getBoundingClientRect(), cx = c.x + c.width / 2, cy = c.y + c.height / 2;
    let best = null, bestD = Infinity;
    for (const b of list) {
      if (b === cur) continue;
      const r = b.getBoundingClientRect(), vx = r.x + r.width / 2 - cx, vy = r.y + r.height / 2 - cy;
      const along = vx * dx + vy * dy, across = Math.abs(vx * dy - vy * dx);
      if (along <= 1) continue;
      const d = along + across * 3;
      if (d < bestD) { bestD = d; best = b; }
    }
    best?.focus();
  };
  // rendu allégé derrière le menu : basse définition + flou CSS
  const lowRes = (on) => {
    renderer.setPixelRatio(on ? 0.5 : Math.min(devicePixelRatio, 1.5));
    renderer.setSize(innerWidth, innerHeight);
    canvas.classList.toggle('menu', on);
  };
  const showMenu = (on) => {
    menuOn = on;
    intro.classList.remove('out');
    intro.classList.toggle('hidden', !on);
    $('hud').classList.toggle('hidden', on);
    player.enabled = !on;
    lowRes(on);
    if (on) { document.exitPointerLock?.(); mPrev = null; openView('home'); }
  };
  let entering = false;
  const enter = () => {
    if (!menuOn || entering) return;
    entering = true;
    canvas.requestPointerLock?.(); // doit partir du clic / de la touche
    player.gpPrev[0] = player.gpPrev[9] = true;
    intro.classList.add('out'); // fondu du menu
    $('fade').style.background = '#f4efe4';
    $('fade').classList.add('on');
    setTimeout(() => {
      showMenu(false);
      $('fade').classList.remove('on');
      setTimeout(() => { $('fade').style.background = ''; entering = false; }, 400);
    }, 450);
  };
  // « Entrer dans la visite » montre d'abord le guide des commandes ; « C'est parti ! » lance la visite
  $('start').onclick = () => openView('guide');
  $('go').onclick = enter;
  addEventListener('keydown', (e) => {
    if (!menuOn) {
      if (e.code === 'Escape' && player.enabled) showMenu(true); // sans verrouillage de la souris
      return;
    }
    const dir = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.code];
    if (dir) { e.preventDefault(); moveFocus(...dir); }
    else if (e.code === 'Escape' || e.code === 'Backspace') { if (view !== 'home') openView('home'); }
    else if (/^(Digit|Numpad)\d$/.test(e.code)) { const n = Number(e.code.at(-1)); goPlace((n + 9) % 10); enter(); }
    else if (e.code === 'Enter' && !buttons().includes(document.activeElement)) { e.preventDefault(); view === 'guide' ? enter() : openView('guide'); }
  });
  document.addEventListener('pointerlockchange', () => {
    if (!document.pointerLockElement && player.enabled && !navigator.getGamepads?.()?.some((g) => g)) showMenu(true);
  });
  canvas.addEventListener('click', () => player.enabled && canvas.requestPointerLock?.());
  addEventListener('gamepadconnected', () => toast('Manette connectée'));
  // la manette dans le menu
  const pollMenu = (dt) => {
    const gp = [...(navigator.getGamepads?.() ?? [])].find((g) => g && g.connected);
    if (!menuOn || !gp) return;
    const pr = gp.buttons.map((b) => b.pressed);
    if (!mPrev) { mPrev = pr; return; } // boutons encore enfoncés à l'ouverture : ignorés
    const edge = (i) => pr[i] && !mPrev[i];
    const ax = gp.axes[0] ?? 0, ay = gp.axes[1] ?? 0;
    const sx = Math.abs(ax) > 0.6 ? Math.sign(ax) : 0, sy = Math.abs(ay) > 0.6 ? Math.sign(ay) : 0;
    const dx = (pr[15] ? 1 : 0) - (pr[14] ? 1 : 0) || sx, dy = (pr[13] ? 1 : 0) - (pr[12] ? 1 : 0) || sy;
    if (dx || dy) { if ((mRepeat -= dt) <= 0) { moveFocus(dx, dy); mRepeat = mRepeat < -1 ? 0.4 : 0.18; } }
    else mRepeat = -2; // relâché : le prochain appui agit tout de suite
    if (edge(0)) (buttons().includes(document.activeElement) ? document.activeElement : $('start')).click();
    else if (edge(1) && view !== 'home') openView('home');
    else if (edge(9)) (view === 'guide' ? enter() : openView('guide'));
    mPrev = pr;
  };
  // derrière le menu, la vue d'oiseau tourne très lentement autour du château
  const orbitCam = (dt) => {
    if (inside) { camera.rotation.y += dt * 0.03; return; } // dans une pièce : on tourne sur place
    orbit += dt * 0.025;
    const a = 0.59 + orbit, R = 100;
    camera.position.set(20 + R * Math.sin(a), 45, 8 + R * Math.cos(a));
    camera.lookAt(20, 24, 8); // château dans le bas de l'image, sous le titre
  };
  const dedicace = fetch(asset('/config.json')).then((r) => r.json()).then((c) => {
    const t = (c.dedicace ?? '').trim();
    $('dedicace').textContent = t;
    $('dedicace').classList.toggle('hidden', !t);
  }).catch(() => {});

  // Famille : figurines et visite guidée (public/famille.json)
  const goVue = (id, k) => {
    const it = interiors.find((x) => x.id === id);
    if (!it?.vues?.[k]) return;
    if (player.fly) { setInside(null); player.toggleFly(); }
    setInside(it);
    player.teleport({ ...it.vues[k], y: it.sol });
    updateRoom();
  };
  const goOutside = (pose) => {
    if (player.fly) player.toggleFly();
    setInside(null);
    player.teleport(pose);
    $('place').textContent = '';
  };
  const famille = await setupFamille({
    scene, world, player, camera, asset, fade, goVue, goOutside,
    goPlace: (name) => goPlace(Math.max(0, PLACES.findIndex((p) => p.name === name))),
  });

  goPlace(0);
  $('loading').classList.add('hidden');
  const params = new URLSearchParams(location.search);
  if (params.has('place')) goPlace(Number(params.get('place')));
  if (params.has('vue')) { // capture d'écran dans un intérieur : ?vue=logis:hall (point de vue de la photo de la pièce)
    const [id, k] = params.get('vue').split(':');
    const it = interiors.find((x) => x.id === id);
    goVue(id, k);
  }
  if (params.has('dedans')) { // capture d'écran dans un intérieur : ?dedans=logis,x,z,yaw[,pitch]
    const [id, ...v] = params.get('dedans').split(',');
    const [x, z, yaw, pitch = 0] = v.map(Number);
    const it = interiors.find((q) => q.id === id);
    if (it) { setInside(it); player.teleport({ x, z, yaw, pitch, y: it.sol }); updateRoom(); }
  }
  if (params.has('cam')) { // capture d'écran : ?cam=x,y,z,yaw,pitch
    const [x, y, z, yaw, pitch] = params.get('cam').split(',').map(Number);
    if (!player.fly) player.toggleFly();
    player.teleport({ x, z, y, yaw, pitch });
  }
  const camFixed = params.has('cam') || params.has('dedans') || params.has('vue') || params.has('place') || params.has('fixe');
  await dedicace;
  if (params.has('auto')) { showMenu(false); player.enabled = true; }
  else showMenu(true);

  const clock = new THREE.Clock();
  const mesure = cadence(renderer, MAX_RATIO);
  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), 0.05);
    pollMenu(dt);
    player.update(dt);
    famille?.update(dt);
    if (menuOn && !camFixed) orbitCam(dt);
    door = findDoor() ?? famille?.near() ?? null;
    if (inside) {
      updateRoom();
      if ((lightTimer -= dt) < 0) { lightTimer = 0.3; updateLights(); }
    }
    $('prompt').textContent = door ? door.label : '';
    $('prompt').classList.toggle('show', !!door && player.enabled);
    // l'ombre suit le visiteur
    const c = camera.position;
    sun.target.position.set(c.x, c.y - 2, c.z);
    sun.position.copy(sun.target.position).addScaledVector(SUN_DIR, 300);
    trees.update?.(camera);
    rendu.render();
    mesure();
  });
  window.__visite = { scene, camera, player, renderer, world, interiors, setInside, THREE };
}

let toastTimer;
function toast(msg) {
  const t = $('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('show'), 2500);
}

init().catch((e) => { progress.textContent = 'erreur : ' + e.message; console.error(e); });
