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
const FEUILLE = [0.1185, 0.2151, 0.0535], AIGUILLE = [0.0137, 0.068, 0.0185];   // teintes moyennes des textures (linéaire)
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
    rond: [arbre('rond', 240, rnd, true, hiver), arbre('rond', 44, rnd, false, hiver), 'feuillu'],
    haut: [arbre('haut', 210, rnd, true, hiver), arbre('haut', 40, rnd, false, hiver), 'feuillu'],
    etale: [arbre('etale', 290, rnd, true, hiver), arbre('etale', 52, rnd, false, hiver), 'feuillu'],
    conifere: [arbre('conifere', 0, rnd, true, false), arbre('conifere', 0, rnd, false, false), 'sapin'],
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
    VENT.value = performance.now() / 1000;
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
// Vent : le feuillage se balance doucement (plus en haut du houppier), chaque arbre à son rythme.
const VENT = { value: 0 };
function materiau(map) {
  const patch = (sh) => {
    sh.uniforms.uVent = VENT;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float aTronc; attribute float aBas; attribute float aEcorce; attribute float aOmbre; uniform float uVent;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        if (aBas > 0.5) transformed.y = -aTronc;
        #ifdef USE_INSTANCING
          float ph = instanceMatrix[3].x * 0.37 + instanceMatrix[3].z * 0.23;
        #else
          float ph = 0.0;
        #endif
        float hb = max(0.0, transformed.y + 1.0) * (1.0 - aEcorce * 0.8);
        transformed.x += hb * 0.012 * (sin(uVent * 1.1 + ph) + 0.4 * sin(uVent * 2.7 + ph * 1.7 + position.y * 3.0));
        transformed.z += hb * 0.009 * sin(uVent * 0.9 + ph * 1.3 + position.x * 3.0);`);
    if (sh.vertexShader.includes('#include <color_vertex>')) {
      sh.vertexShader = sh.vertexShader.replace('#include <color_vertex>', `
        #if defined( USE_INSTANCING_COLOR )
          vColor = vec4(mix(instanceColor.rgb, vec3(1.0), aEcorce) * aOmbre, 1.0);
        #endif`);
    }
  };
  const mat = new THREE.MeshStandardMaterial({ map, alphaTest: 0.45, alphaToCoverage: true, side: THREE.DoubleSide, roughness: 0.85, metalness: 0 });
  // feuilles mates : peu de reflet du ciel (sinon les cartes vues de biais bleuissent tout le houppier)
  mat.onBeforeCompile = (sh) => {
    patch(sh);
    sh.fragmentShader = sh.fragmentShader.replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
      reflectedLight.indirectSpecular *= 0.2; reflectedLight.directSpecular *= 0.4;`);
  };
  mat.customProgramCacheKey = () => 'arbre';
  const depth = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map, alphaTest: 0.45, side: THREE.DoubleSide });
  depth.onBeforeCompile = patch;
  depth.customProgramCacheKey = () => 'arbre_ombre';
  return { mat, depth };
}

// Géométrie d'un arbre, dans le repère du houppier : ellipsoïde de rayon 1 (x, z) et de demi-hauteur 1 (y),
// centré à l'origine ; le pied du tronc (aBas = 1) est descendu au sol dans le shader.
// Feuillus : tronc, 4 à 7 charpentières, branches secondaires ; rameaux feuillus (cartes) au bout des branches,
// surtout vers l'extérieur du houppier, quelques-uns à l'intérieur (plus sombres) pour qu'on ne voie pas au travers.
// Conifères : étages de branches tombantes, chaque branche portant deux cartes de rameau d'aiguilles.
function arbre(forme, n, rnd, detail, nu) {
  const P = [], N = [], U = [], E = [], O = [], B = [];
  const push = (p, nrm, uv, ecorce, ombre, bas = 0) => { P.push(...p); N.push(...nrm); U.push(...uv); E.push(ecorce); O.push(ombre); B.push(bas); };
  const v3 = (x, y, z) => new THREE.Vector3(x, y, z);
  const conif = forme === 'conifere';
  // rayon du houppier à la hauteur y (-1 en bas, 1 en haut)
  const env = (y) => conif ? 0.06 + 0.94 * Math.pow(Math.max(0, (1 - y) / 2), 0.95)
    : Math.sqrt(Math.max(0, 1 - y * y)) * (forme === 'etale' ? 1 - 0.15 * Math.max(0, y) : 1);

  // ---- branches (tubes à 5 pans)
  const tube = (a, b, r0, r1, ombre = 0.75) => {
    const d = b.clone().sub(a), L = d.length();
    if (L < 1e-4) return;
    d.divideScalar(L);
    const u = Math.abs(d.y) < 0.9 ? v3(0, 1, 0).cross(d).normalize() : v3(1, 0, 0).cross(d).normalize();
    const w = d.clone().cross(u);
    const ring = (c, r) => Array.from({ length: 5 }, (_, i) => {
      const t = (i / 5) * Math.PI * 2, nrm = u.clone().multiplyScalar(Math.cos(t)).addScaledVector(w, Math.sin(t));
      return [c.clone().addScaledVector(nrm, r), nrm];
    });
    const A = ring(a, r0), Bq = ring(b, r1);
    for (let i = 0; i < 5; i++) {
      const j = (i + 1) % 5;
      for (const [p, nn] of [A[i], Bq[i], Bq[j], A[i], Bq[j], A[j]]) push(p.toArray(), nn.toArray(), UV_ECORCE, 1, ombre);
    }
  };
  const R0 = conif ? 0.045 : 0.06;
  const haut = conif ? 0.97 : forme === 'haut' ? 0.72 : forme === 'etale' ? 0.2 : 0.4;
  // tronc dans le houppier, légèrement sinueux
  const tronc = [v3(0, -1, 0)];
  for (let k = 1; k <= 4; k++) tronc.push(v3((rnd() - 0.5) * 0.07, -1 + ((haut + 1) * k) / 4, (rnd() - 0.5) * 0.07));
  for (let k = 0; k < 4; k++) tube(tronc[k], tronc[k + 1], R0 * (1 - 0.55 * k / 4), R0 * (1 - 0.55 * (k + 1) / 4), 0.7);
  const surTronc = (y) => { const t = THREE.MathUtils.clamp((y + 1) / (haut + 1), 0, 1) * 4, k = Math.min(3, Math.floor(t)); return tronc[k].clone().lerp(tronc[k + 1], t - k); };
  // pied du tronc (de la base du houppier jusqu'au sol)
  const pied = new THREE.CylinderGeometry(R0, R0 * 1.3, 1, 6, 1, true).translate(0, -0.5, 0);
  const pp = pied.attributes.position, bas = new Float32Array(pp.count);
  for (let i = 0; i < pp.count; i++) if (pp.getY(i) < -0.9) bas[i] = 1; else pp.setY(i, -1);
  ajoute(pied, UV_ECORCE, 1, 0.75, bas);

  // points porteurs de feuillage : [position, direction vers l'extérieur]
  const porteurs = [];
  if (!conif) {
    const nb = detail ? (forme === 'etale' ? 7 : 6) : 4;
    const monte = forme === 'haut' ? 1.3 : forme === 'etale' ? 0.45 : 0.8;
    for (let i = 0; i < nb; i++) {
      const th = i * 2.39996 + rnd() * 0.5;
      const y0 = -0.85 + (haut + 0.7) * (i / nb) * (0.85 + 0.3 * rnd());
      const yE = Math.min(0.85, y0 + (0.3 + 0.35 * rnd()) * monte);
      const R = env(yE) * (0.72 + 0.18 * rnd());
      const a = surTronc(y0), e = v3(Math.cos(th) * R, yE, Math.sin(th) * R);
      const m = a.clone().lerp(e, 0.5).add(v3(0, 0.08 + 0.08 * rnd(), 0));   // branche arquée
      const r0 = R0 * (0.55 - 0.2 * i / nb);
      tube(a, m, r0, r0 * 0.6, 0.65); tube(m, e, r0 * 0.6, 0.008, 0.7);
      const dirH = v3(Math.cos(th), 0, Math.sin(th));
      for (let t = 0.45; t <= 1.001; t += 0.11) porteurs.push([t < 0.5 ? a.clone().lerp(m, t * 2) : m.clone().lerp(e, (t - 0.5) * 2), dirH]);
      if (detail || nu) for (let k = 0; k < 3; k++) {   // branches secondaires
        const t = 0.35 + 0.2 * k + 0.1 * rnd(), p0 = t < 0.5 ? a.clone().lerp(m, t * 2) : m.clone().lerp(e, (t - 0.5) * 2);
        const th2 = th + (k % 2 ? 1 : -1) * (0.6 + 0.5 * rnd());
        const y2 = Math.min(0.92, p0.y + 0.1 + 0.3 * rnd());
        const R2 = env(y2) * (0.8 + 0.15 * rnd());
        const p1 = v3(Math.cos(th2) * R2, y2, Math.sin(th2) * R2);
        if (p1.distanceTo(p0) > 0.7) p1.sub(p0).setLength(0.7).add(p0);
        tube(p0, p1, r0 * 0.35, 0.005, 0.72);
        const dh = v3(Math.cos(th2), 0, Math.sin(th2));
        for (let t2 = 0.4; t2 <= 1.001; t2 += 0.2) porteurs.push([p0.clone().lerp(p1, t2), dh]);
      }
    }
    if (forme !== 'etale') porteurs.push([tronc[4].clone(), v3(0, 1, 0)], [tronc[4].clone().add(v3(0, 0.15, 0)), v3(0, 1, 0)]);
  }

  // ---- cartes de rameaux
  const carte = (c, a, side, sz, nrm, ombre, l0 = 0.1) => {
    const lo = c.clone().addScaledVector(a, -l0 * sz), hi = c.clone().addScaledVector(a, (1 - l0) * sz);
    const k = [lo.clone().addScaledVector(side, -sz / 2), lo.clone().addScaledVector(side, sz / 2),
      hi.clone().addScaledVector(side, sz / 2), hi.clone().addScaledVector(side, -sz / 2)];
    const uvs = [[0, 1], [1, 1], [1, V0], [0, V0]];
    for (const i of [0, 1, 2, 0, 2, 3]) push(k[i].toArray(), nrm.toArray(), uvs[i], 0, ombre);
  };
  if (conif) {
    const etages = detail ? 14 : 6, parEtage = detail ? 8 : 5;
    for (let k = 0; k < etages; k++) {
      const y = -0.95 + (1.85 * k) / etages + (rnd() - 0.5) * 0.04;
      const R = env(y) * (0.9 + 0.15 * rnd());
      for (let i = 0; i < parEtage; i++) {
        const th = (i / parEtage) * Math.PI * 2 + k * 0.9 + rnd() * 0.4;
        const dh = v3(Math.cos(th), 0, Math.sin(th));
        const a = surTronc(y), e = v3(dh.x * R, y - 0.12 * R, dh.z * R);
        if (detail) tube(a, e, R0 * 0.3, 0.004, 0.6);
        const dir = e.clone().sub(a).normalize(), L = a.distanceTo(e) * 1.15;
        const side = dir.clone().cross(v3(0, 1, 0)).normalize();
        const up = side.clone().cross(dir).normalize();
        const nrm = dh.clone().add(v3(0, 0.6, 0)).normalize();
        const om = 0.5 + 0.5 * ((y + 1) / 2) * 0.6 + 0.2;
        carte(a.clone().addScaledVector(dir, 0.05), dir, side.clone().addScaledVector(up, 0.25).normalize(), L, nrm, om, 0);
        carte(a.clone().addScaledVector(dir, 0.05), dir, side.clone().addScaledVector(up, -0.9).normalize(), L * 0.85, nrm, om * 0.85, 0);
      }
    }
    // cime
    for (let i = 0; i < 3; i++) {
      const th = (i / 3) * Math.PI;
      carte(v3(0, 0.72, 0), v3(0, 1, 0), v3(Math.cos(th), 0, Math.sin(th)), 0.32, v3(0, 1, 0), 0.9, 0.05);
    }
  } else {
    for (let i = 0; i < n; i++) {
      const [p0, dh] = porteurs[Math.floor(rnd() * porteurs.length)];
      const c = p0.clone().add(v3((rnd() - 0.5) * 0.22, (rnd() - 0.4) * 0.18, (rnd() - 0.5) * 0.22));
      const lim = env(c.y), rh = Math.hypot(c.x, c.z);
      if (rh > lim) c.multiplyScalar(lim / rh * 0.98 + 0.02);
      const out = dh.clone().multiplyScalar(0.8).add(v3(0, 0.75, 0)).add(v3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).multiplyScalar(0.9)).normalize();
      const side = v3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).cross(out).normalize();
      const sz = (detail ? 0.5 : 0.85) * (0.75 + 0.5 * rnd());
      const prof = Math.min(1, Math.hypot(c.x, c.z) / Math.max(0.2, env(c.y)) * 0.7 + (c.y + 1) * 0.15);
      const nrm = c.clone().add(v3(0, 0.45, 0)).normalize();
      carte(c, out, side, sz, nrm, 0.5 + 0.5 * prof);
    }
    // feuillage intérieur, plus sombre (évite les trous au cœur du houppier)
    if (!nu) for (let i = 0; i < Math.round(n / 7); i++) {
      const th = rnd() * Math.PI * 2, y = (rnd() - 0.4) * 1.1, R = env(y) * (0.25 + 0.35 * rnd());
      const c = v3(Math.cos(th) * R, y, Math.sin(th) * R);
      const out = v3(Math.cos(th), 0.8, Math.sin(th)).normalize();
      const side = v3(-Math.sin(th), 0, Math.cos(th));
      carte(c, out, side, (detail ? 0.6 : 0.9), c.clone().add(v3(0, 0.45, 0)).normalize(), 0.42, 0.4);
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
