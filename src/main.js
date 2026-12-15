import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { loadTerrain } from './terrain.js';
import { loadTrees } from './trees.js';
import { Player } from './player.js';
import { PLACES } from './places.js';
import { World } from './world.js';
import { asset } from './asset.js';
import { setupFamille } from './famille.js';

const canvas = document.getElementById('scene');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
const SKY = new THREE.Color(0xdfe7ea);
scene.background = SKY;
scene.fog = new THREE.Fog(SKY, 180, 900);

const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.1, 4000);

// Lumière douce de fin d'après-midi, ombres nettes « maquette »
const hemi = new THREE.HemisphereLight(0xf4f1ea, 0x8a8f78, 1.7);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff2dc, 2.4);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
const S = 110;
Object.assign(sun.shadow.camera, { left: -S, right: S, top: S, bottom: -S, near: 1, far: 600 });
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.04;
const SUN_DIR = new THREE.Vector3(-0.55, 0.62, 0.55).normalize(); // soleil au sud-ouest
scene.add(sun, sun.target);
scene.add(makeSkyDome());

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

const $ = (id) => document.getElementById(id);
const progress = $('progress');

async function init() {
  progress.textContent = 'relief';
  const terrain = await loadTerrain();
  scene.add(terrain.group);

  progress.textContent = 'arbres';
  const trees = await loadTrees();
  scene.add(trees.group);

  const world = new World(terrain, trees.colliders);

  progress.textContent = 'bâtiments';
  const gltf = new GLTFLoader();
  for (const name of ['batiments', 'rez_de_chaussee', 'premier_etage', 'colombier']) {
    try {
      const g = await gltf.loadAsync(asset(`/assets/models/${name}.glb`));
      g.scene.traverse((o) => {
        if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
      });
      scene.add(g.scene);
      world.addMeshes(g.scene);
    } catch (e) { console.info('modèle absent :', name); }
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
  const setAmbiance = (a) => {
    hemi.color.set(a ? a.ciel : 0xf4f1ea);
    hemi.groundColor.set(a ? a.sol : 0x8a8f78);
    hemi.intensity = a ? a.intensite : 1.7;
    sun.intensity = a ? a.soleil : 2.4;
  };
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
  // Vues : home (accueil), lieux, aide. Clavier : flèches + Entrée, Échap = retour.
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
  $('start').onclick = enter;
  addEventListener('keydown', (e) => {
    if (!menuOn) {
      if (e.code === 'Escape' && player.enabled) showMenu(true); // sans verrouillage de la souris
      return;
    }
    const dir = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.code];
    if (dir) { e.preventDefault(); moveFocus(...dir); }
    else if (e.code === 'Escape' || e.code === 'Backspace') { if (view !== 'home') openView('home'); }
    else if (/^(Digit|Numpad)\d$/.test(e.code)) { const n = Number(e.code.at(-1)); goPlace((n + 9) % 10); enter(); }
    else if (e.code === 'Enter' && !buttons().includes(document.activeElement)) { e.preventDefault(); enter(); }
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
    else if (edge(9)) enter();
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
  if (params.has('cam')) { // capture d'écran : ?cam=x,y,z,yaw,pitch
    const [x, y, z, yaw, pitch] = params.get('cam').split(',').map(Number);
    if (!player.fly) player.toggleFly();
    player.teleport({ x, z, y, yaw, pitch });
  }
  const camFixed = params.has('cam') || params.has('vue') || params.has('place') || params.has('fixe');
  await dedicace;
  if (params.has('auto')) { showMenu(false); player.enabled = true; }
  else showMenu(true);

  const clock = new THREE.Clock();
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
    renderer.render(scene, camera);
  });
  window.__visite = { scene, camera, player, renderer, world, interiors, setInside };
}

let toastTimer;
function toast(msg) {
  const t = $('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('show'), 2500);
}

function makeSkyDome() {
  const geo = new THREE.SphereGeometry(3000, 32, 16);
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { top: { value: new THREE.Color(0x9fbfd6) }, bottom: { value: SKY } },
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: 'uniform vec3 top; uniform vec3 bottom; varying vec3 vP; void main(){ float t = smoothstep(0.0, 0.5, vP.y); gl_FragColor = vec4(mix(bottom, top, t), 1.0);\n#include <colorspace_fragment>\n}',
  });
  const m = new THREE.Mesh(geo, mat);
  m.renderOrder = -1;
  m.onBeforeRender = (r, s, cam) => m.position.copy(cam.position);
  return m;
}

init().catch((e) => { progress.textContent = 'erreur : ' + e.message; console.error(e); });
