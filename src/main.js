import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { loadTerrain } from './terrain.js';
import { loadTrees } from './trees.js';
import { Player } from './player.js';
import { PLACES } from './places.js';
import { World } from './world.js';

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
  for (const name of ['batiments']) {
    try {
      const g = await gltf.loadAsync(`/assets/models/${name}.glb`);
      g.scene.traverse((o) => {
        if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
      });
      scene.add(g.scene);
      world.addMeshes(g.scene);
    } catch (e) { console.info('modèle absent :', name); }
  }
  try {
    const fp = await (await fetch('/assets/data/emprises.json')).json();
    world.addFootprints(fp);
  } catch { /* pas encore de bâtiments */ }

  const player = new Player(camera, canvas, world);
  let placeIdx = 0;
  const goPlace = (i) => {
    placeIdx = (i + PLACES.length) % PLACES.length;
    const p = PLACES[placeIdx];
    if (p.fly !== undefined && p.fly !== player.fly) player.toggleFly();
    player.teleport(p);
    if (p.fly) player.pos.y = p.y;
    toast(p.name);
    $('place').textContent = p.name;
  };
  player.events.addEventListener('place', (e) => PLACES[e.detail] && goPlace(e.detail));
  player.events.addEventListener('nextPlace', (e) => goPlace(placeIdx + e.detail));
  player.events.addEventListener('mode', (e) => ($('mode').textContent = e.detail ? "Vue d'oiseau (V pour redescendre)" : ''));
  player.events.addEventListener('menu', () => showMenu(true));

  // Menu / démarrage
  const placesDiv = $('places');
  PLACES.forEach((p, i) => {
    const b = document.createElement('button');
    b.textContent = `${i + 1}. ${p.name}`;
    b.onclick = () => { goPlace(i); enter(); };
    placesDiv.appendChild(b);
  });
  const enter = () => {
    showMenu(false);
    player.enabled = true;
    canvas.requestPointerLock?.();
  };
  const showMenu = (on) => {
    $('intro').classList.toggle('hidden', !on);
    $('hud').classList.toggle('hidden', on);
    player.enabled = !on;
    if (on) document.exitPointerLock?.();
  };
  $('start').onclick = enter;
  document.addEventListener('pointerlockchange', () => {
    if (!document.pointerLockElement && player.enabled && !navigator.getGamepads?.()?.some((g) => g)) showMenu(true);
  });
  canvas.addEventListener('click', () => player.enabled && canvas.requestPointerLock?.());
  addEventListener('gamepadconnected', () => toast('Manette connectée'));
  // la manette peut aussi démarrer la visite (bouton A / Start)
  const pollStart = () => {
    const gp = [...(navigator.getGamepads?.() ?? [])].find((g) => g);
    if (gp && !player.enabled && (gp.buttons[0]?.pressed || gp.buttons[9]?.pressed)) {
      player.gpPrev[0] = player.gpPrev[9] = true;
      enter();
    }
  };

  goPlace(0);
  $('loading').classList.add('hidden');
  const params = new URLSearchParams(location.search);
  if (params.has('place')) goPlace(Number(params.get('place')));
  if (params.has('cam')) { // capture d'écran : ?cam=x,y,z,yaw,pitch
    const [x, y, z, yaw, pitch] = params.get('cam').split(',').map(Number);
    if (!player.fly) player.toggleFly();
    player.teleport({ x, z, y, yaw, pitch });
  }
  if (params.has('auto')) { showMenu(false); player.enabled = true; }
  else showMenu(true);

  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), 0.05);
    pollStart();
    player.update(dt);
    // l'ombre suit le visiteur
    const c = camera.position;
    sun.target.position.set(c.x, c.y - 2, c.z);
    sun.position.copy(sun.target.position).addScaledVector(SUN_DIR, 300);
    renderer.render(scene, camera);
  });
  window.__visite = { scene, camera, player, renderer, world };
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
