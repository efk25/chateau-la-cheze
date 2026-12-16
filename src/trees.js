import * as THREE from 'three';
import { asset } from './asset.js';
import { textures, SAISON } from './rendu.js';

// Arbres détectés dans le LiDAR HD (tools/build_trees.py).
// Chaque entrée : [x, z, y_sol, hauteur, rayon_houppier, r, g, b]
// Rendu : 4 silhouettes (feuillu rond, feuillu élancé, feuillu étalé, conifère) faites de « cartes » de rameaux
// (texture à transparence tirée de feuilles CC0, cf. tools/build_textures.mjs) autour d'une masse sombre,
// avec tronc et charpentières. Positions, hauteurs et rayons du LiDAR conservés ; teinte tirée de l'orthophoto.
// Instances regroupées par carrés de 100 m (les carrés hors champ ne sont pas dessinés) ;
// au-delà de ~150 m, version allégée, sans ombre portée (hors de la zone d'ombres du soleil).
// Hiver (?saison=hiver) : feuillus sans feuilles (rameaux nus), conifères inchangés.

const CELL = 100, LOIN = 110;
const FEUILLE = [0.1474, 0.2588, 0.0458], AIGUILLE = [0.0235, 0.09, 0.0287];   // teintes moyennes des textures (linéaire)
const V0 = 0.035;   // bande du haut de la texture réservée aux pastilles opaques (masse du houppier, écorce)
const UV_MASSE = [0.015, 0.015], UV_ECORCE = [0.047, 0.015];

export async function loadTrees(url = '/assets/data/trees.json', renderer) {
  const data = await (await fetch(asset(url))).json();
  const group = new THREE.Group();
  group.name = 'arbres';
  const hiver = SAISON === 'hiver';

  const ktx = textures(renderer);
  const [tFeuillu, tSapin] = await Promise.all([
    ktx.loadAsync(asset(`/assets/textures/rameau_${hiver ? 'hiver' : 'ete'}.ktx2`)), ktx.loadAsync(asset('/assets/textures/sapin.ktx2')),
  ]);
  for (const t of [tFeuillu, tSapin]) { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; }
  const mats = { feuillu: materiau(tFeuillu), sapin: materiau(tSapin) };

  // silhouettes : [géométrie détaillée, géométrie allégée, matériau]
  const rnd = mulberry32(42);
  const V = {
    rond: [arbre('rond', 64, rnd, true, hiver), arbre('rond', 16, rnd, false, hiver), 'feuillu'],
    haut: [arbre('haut', 56, rnd, true, hiver), arbre('haut', 14, rnd, false, hiver), 'feuillu'],
    etale: [arbre('etale', 80, rnd, true, hiver), arbre('etale', 20, rnd, false, hiver), 'feuillu'],
    conifere: [arbre('conifere', 76, rnd, true, false), arbre('conifere', 18, rnd, false, false), 'sapin'],
  };

  const col = new THREE.Color(), hsl = {};
  const colliders = [];
  const cells = new Map();   // "i,j|variante" -> liste d'instances
  for (const t of data) {
    const [x, z, y0, h, r, cr, cg, cb] = t;
    // mêmes proportions que la version « maquette » : le bas du houppier reste au-dessus de ~2 m
    const crownH = Math.min(h * 0.5, Math.max(r * 1.35, 1.2), (h - Math.max(2, h * 0.28)) / 2);
    const cy = y0 + h - crownH;
    const tr = THREE.MathUtils.clamp(0.12 + r * 0.035, 0.12, 0.6);
    colliders.push({ x, z, r: tr + 0.25 });

    col.setRGB(cr / 255, cg / 255, cb / 255, THREE.SRGBColorSpace).getHSL(hsl);
    const hash = fract(Math.sin(x * 12.9898 + z * 78.233) * 43758.5453);
    // ombres bleutées ou violacées de l'orthophoto : conifère (comme la version précédente, qui les teintait en vert sombre)
    const sombre = hsl.h > 0.45 || hsl.h < 0.02;
    const v = sombre && hash < 0.45 ? 'conifere' : h > 3.4 * r ? 'haut' : r > 0.42 * h ? 'etale' : 'rond';
    if (hsl.s < 0.12 || (hsl.h > 0.03 && hsl.h < 0.16 && hsl.l > 0.3)) Object.assign(hsl, { h: 0.25, s: 0.32, l: 0.26 });
    if (sombre) Object.assign(hsl, { h: 0.33, s: Math.max(0.22, hsl.s * 0.6) });
    col.setHSL(hsl.h + (hash - 0.5) * 0.04, Math.min(0.5, hsl.s * 1.1 + 0.05), THREE.MathUtils.clamp(hsl.l * 1.05 + 0.02, 0.14, 0.4));
    const ref = v === 'conifere' ? AIGUILLE : FEUILLE;
    // couleur d'instance = teinte voulue / teinte moyenne de la texture (linéaire) ; hiver : écorce et rameaux nus tels quels
    // (la luminosité suit l'orthophoto, la teinte n'est déplacée qu'à moitié pour rester naturelle)
    const lum = (c) => 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2];
    const L = lum([col.r, col.g, col.b]) / lum(ref);
    const ic = hiver && v !== 'conifere' ? [1, 1, 1] : [col.r / ref[0], col.g / ref[1], col.b / ref[2]].map((c) => Math.min(2.5, L * (0.5 + 0.5 * c / L)));
    const key = `${Math.floor(x / CELL)},${Math.floor(z / CELL)}|${v}`;
    if (!cells.has(key)) cells.set(key, []);
    // conifère : la ramure descend presque jusqu'au sol (silhouette en flèche)
    const [vy, vh] = v === 'conifere' ? [y0 + 0.9 + (h - 0.9) / 2, (h - 0.9) / 2] : [cy, crownH];
    cells.get(key).push({ x, z, cy: vy, r: v === 'conifere' ? Math.min(r, h * 0.3) : r, crownH: vh, tronc: (vy - y0 + 0.3) / vh, yaw: hash * Math.PI * 2, ic });
  }

  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), pos = new THREE.Vector3();
  const lods = [];
  for (const [key, list] of cells) {
    const v = key.split('|')[1];
    const [ghi, glo, mk] = V[v];
    const centre = new THREE.Vector3();
    const pair = [ghi, glo].map((g, lod) => {
      const mesh = new THREE.InstancedMesh(g, mats[mk].mat, list.length);
      mesh.customDepthMaterial = mats[mk].depth;
      mesh.castShadow = lod === 0;
      mesh.receiveShadow = true;
      const tronc = new Float32Array(list.length);
      list.forEach((t, k) => {
        q.setFromAxisAngle(THREE.Object3D.DEFAULT_UP, t.yaw);
        m.compose(pos.set(t.x, t.cy, t.z), q, s.set(t.r, t.crownH, t.r));
        mesh.setMatrixAt(k, m);
        mesh.setColorAt(k, col.setRGB(...t.ic));
        tronc[k] = t.tronc;
      });
      mesh.geometry = g.clone();   // l'attribut d'instance (longueur du tronc) est propre à ce groupe
      mesh.geometry.setAttribute('aTronc', new THREE.InstancedBufferAttribute(tronc, 1));
      mesh.instanceMatrix.needsUpdate = true;
      mesh.instanceColor.needsUpdate = true;
      mesh.computeBoundingSphere();
      group.add(mesh);
      return mesh;
    });
    list.forEach((t) => centre.add(pos.set(t.x, t.cy, t.z)));
    centre.divideScalar(list.length);
    lods.push({ centre, hi: pair[0], lo: pair[1] });
  }
  for (const g of Object.values(V)) { g[0].dispose(); g[1].dispose(); }

  // détaillé près du visiteur, allégé au loin
  const update = (cam) => {
    for (const l of lods) {
      const near = l.centre.distanceTo(cam.position) < LOIN + CELL * 0.5;
      l.hi.visible = near;
      l.lo.visible = !near;
    }
  };
  return { group, colliders, update };
}

// Matériau commun : texture à transparence (test alpha + couverture alpha pour des bords doux),
// teinte par instance sauf l'écorce, ombrage d'ambiance par sommet, tronc à la longueur de chaque arbre.
function materiau(map) {
  const patch = (sh) => {
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float aTronc; attribute float aBas; attribute float aEcorce; attribute float aOmbre;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nif (aBas > 0.5) transformed.y = -aTronc;');
    if (sh.vertexShader.includes('#include <color_vertex>')) {
      sh.vertexShader = sh.vertexShader.replace('#include <color_vertex>', `
        #if defined( USE_INSTANCING_COLOR )
          vColor = vec4(mix(instanceColor.rgb, vec3(1.0), aEcorce) * aOmbre, 1.0);
        #endif`);
    }
  };
  const mat = new THREE.MeshStandardMaterial({ map, alphaTest: 0.45, alphaToCoverage: true, side: THREE.DoubleSide, roughness: 0.85, metalness: 0 });
  mat.onBeforeCompile = patch;
  mat.customProgramCacheKey = () => 'arbre';
  const depth = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map, alphaTest: 0.45, side: THREE.DoubleSide });
  depth.onBeforeCompile = patch;
  depth.customProgramCacheKey = () => 'arbre_ombre';
  return { mat, depth };
}

// Géométrie d'une silhouette, dans le repère du houppier : ellipsoïde de rayon 1 (x, z) et de demi-hauteur 1 (y),
// centré à l'origine ; le pied du tronc (aBas = 1) est descendu au sol dans le shader.
function arbre(forme, n, rnd, detail, nu) {
  const P = [], N = [], U = [], E = [], O = [], B = [];
  const push = (p, nrm, uv, ecorce, ombre, bas = 0) => { P.push(...p); N.push(...nrm); U.push(...uv); E.push(ecorce); O.push(ombre); B.push(bas); };
  const v3 = (x, y, z) => new THREE.Vector3(x, y, z);

  // cartes de rameaux
  const lobes = forme === 'etale' ? [v3(-0.45, -0.05, 0.1), v3(0.4, 0.1, -0.25), v3(0.05, 0.25, 0.45)] : [v3(0, 0, 0)];
  for (let i = 0; i < n; i++) {
    let d, c, rho, a;
    if (forme === 'conifere') {
      const y = -1 + 2 * Math.pow(rnd(), 0.85);
      const R = 0.95 * (1 - (y + 1) / 2) + 0.05;
      const th = rnd() * Math.PI * 2;
      d = v3(Math.cos(th), 0, Math.sin(th));
      rho = R * (0.55 + 0.45 * rnd());
      c = v3(d.x * rho, y, d.z * rho);
      a = d.clone().multiplyScalar(1).add(v3(0, -0.35, 0)).normalize();
    } else {
      d = v3(rnd() * 2 - 1, rnd() * 2 - 1, rnd() * 2 - 1);
      if (d.lengthSq() > 1 || d.lengthSq() < 0.05) { i--; continue; }
      d.normalize();
      if (d.y < -0.7) d.y = -0.7;
      rho = 0.5 + 0.48 * rnd();
      const lobe = lobes[i % lobes.length];
      const k = forme === 'etale' ? 0.62 : 1;
      c = d.clone().multiplyScalar(rho * k).add(lobe);
      if (forme === 'etale') c.y *= 0.8;
      a = d.clone().add(v3(0, 0.45, 0)).normalize();
    }
    const side = v3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).cross(a).normalize();
    const sz = (forme === 'conifere' ? 0.75 : forme === 'haut' ? 0.8 : 0.9) * (0.8 + 0.4 * rnd()) * (detail ? 1 : 1.5);
    const lo = c.clone().addScaledVector(a, -0.35 * sz), hi = c.clone().addScaledVector(a, 0.65 * sz);
    const corners = [
      lo.clone().addScaledVector(side, -sz / 2), lo.clone().addScaledVector(side, sz / 2),
      hi.clone().addScaledVector(side, sz / 2), hi.clone().addScaledVector(side, -sz / 2),
    ];
    const uvs = [[0, 1], [1, 1], [1, V0], [0, V0]];
    const ombre = 0.55 + 0.45 * Math.min(1, rho) * (0.75 + 0.25 * (c.y + 1) / 2);
    const nrm = c.clone().add(v3(0, 0.35, 0)).normalize();
    for (const k of [0, 1, 2, 0, 2, 3]) push(corners[k].toArray(), nrm.toArray(), uvs[k], 0, ombre);
  }

  // masse intérieure (évite de voir à travers le houppier) — absente en hiver
  if (!nu) {
    if (forme === 'conifere') {   // étages de branches (cônes ouverts), du bas vers la cime
      for (let k = 0; k < (detail ? 4 : 2); k++) {
        const n = detail ? 4 : 2, y = -0.95 + (k / n) * 1.6, R = 0.8 * (1 - k / n) + 0.15;
        ajoute(new THREE.ConeGeometry(R, 0.75, 8, 1, true).translate(0, y + 0.37, 0), UV_MASSE, 0, 0.55 + 0.1 * k);
      }
    } else {
      const g = new THREE.IcosahedronGeometry(forme === 'etale' ? 0.45 : 0.4, detail ? 1 : 0);
      if (forme === 'etale') g.scale(1, 0.75, 1);
      ajoute(g, UV_MASSE, 0, 0.8);
    }
  }
  // tronc, et charpentières pour les feuillus
  const tronc = new THREE.CylinderGeometry(0.045, 0.07, 1, 6, 1, true).translate(0, -0.5, 0);
  const pos = tronc.attributes.position;
  const bas = new Float32Array(pos.count);
  for (let i = 0; i < pos.count; i++) if (pos.getY(i) < -0.9) bas[i] = 1; else pos.setY(i, forme === 'conifere' ? 0.6 : 0.1);
  ajoute(tronc, UV_ECORCE, 1, 0.8, bas);
  if (forme !== 'conifere' && (detail || nu)) {
    const nb = nu ? 7 : 4;
    for (let k = 0; k < nb; k++) {
      const th = (k / nb) * Math.PI * 2 + rnd();
      const y0 = -0.55 + 0.25 * rnd(), L = 0.55 + 0.3 * rnd();
      const dir = v3(Math.cos(th), 0.9 + 0.5 * rnd(), Math.sin(th)).normalize();
      const br = new THREE.CylinderGeometry(0.012, 0.03, L, 5, 1, true).translate(0, L / 2, 0);
      br.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(v3(0, 1, 0), dir)).translate(0, y0, 0);
      ajoute(br, UV_ECORCE, 1, 0.75);
    }
  }

  function ajoute(g, uv, ecorce, ombre, bas = null) {
    const gi = g.index ? g.toNonIndexed() : g;
    const p = gi.attributes.position, nn = gi.attributes.normal;
    for (let i = 0; i < p.count; i++) push([p.getX(i), p.getY(i), p.getZ(i)], [nn.getX(i), nn.getY(i), nn.getZ(i)], uv, ecorce, ombre, bas ? bas[i] : 0);
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2));
  g.setAttribute('aEcorce', new THREE.Float32BufferAttribute(E, 1));
  g.setAttribute('aOmbre', new THREE.Float32BufferAttribute(O, 1));
  g.setAttribute('aBas', new THREE.Float32BufferAttribute(B, 1));
  return g;
}

const fract = (v) => v - Math.floor(v);

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
