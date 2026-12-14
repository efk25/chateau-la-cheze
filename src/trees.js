import * as THREE from 'three';
import { asset } from './asset.js';

// Arbres détectés dans le LiDAR HD (tools/build_trees.py).
// Chaque entrée : [x, z, y_sol, hauteur, rayon_houppier, r, g, b]
// Rendu « maquette » : houppier facetté + tronc, couleur tirée de l'orthophoto.
export async function loadTrees(url = '/assets/data/trees.json') {
  const data = await (await fetch(asset(url))).json();
  const group = new THREE.Group();
  group.name = 'arbres';

  const VARIANTS = 3;
  const crownGeos = [];
  for (let v = 0; v < VARIANTS; v++) {
    const g = new THREE.IcosahedronGeometry(1, 2);
    const p = g.attributes.position;
    const rnd = mulberry32(17 + v * 101);
    // bosselage déterministe (mêmes positions partagées → pas de fissures)
    const seen = new Map();
    for (let i = 0; i < p.count; i++) {
      const key = `${p.getX(i).toFixed(3)},${p.getY(i).toFixed(3)},${p.getZ(i).toFixed(3)}`;
      if (!seen.has(key)) seen.set(key, 0.86 + rnd() * 0.24);
      const s = seen.get(key);
      p.setXYZ(i, p.getX(i) * s, p.getY(i) * s, p.getZ(i) * s);
    }
    g.computeVertexNormals();
    crownGeos.push(g);
  }
  const crownMat = new THREE.MeshLambertMaterial({ flatShading: true });
  const trunkGeo = new THREE.CylinderGeometry(0.7, 1, 1, 6).translate(0, 0.5, 0);
  const trunkMat = new THREE.MeshLambertMaterial({ color: 0x6b5641 });

  const buckets = Array.from({ length: VARIANTS }, () => []);
  data.forEach((t, i) => buckets[i % VARIANTS].push(t));

  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), pos = new THREE.Vector3();
  const col = new THREE.Color(), hsl = {};
  const colliders = [];

  const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, data.length);
  trunks.castShadow = true;
  let ti = 0;

  buckets.forEach((list, v) => {
    const crowns = new THREE.InstancedMesh(crownGeos[v], crownMat, list.length);
    crowns.castShadow = true;
    crowns.receiveShadow = true;
    list.forEach((t, k) => {
      const [x, z, y0, h, r, cr, cg, cb] = t;
      // demi-hauteur du houppier ; le bas du houppier reste au-dessus de ~2 m (on passe dessous)
      const crownH = Math.min(h * 0.5, Math.max(r * 1.35, 1.2), (h - Math.max(2, h * 0.28)) / 2);
      const cy = y0 + h - crownH;
      const yaw = (x * 12.9898 + z * 78.233) % (Math.PI * 2);
      q.setFromAxisAngle(THREE.Object3D.DEFAULT_UP, yaw);
      m.compose(pos.set(x, cy, z), q, s.set(r, crownH, r));
      crowns.setMatrixAt(k, m);
      // couleur ortho → teinte maquette : plus claire et un peu plus saturée
      col.setRGB(cr / 255, cg / 255, cb / 255, THREE.SRGBColorSpace).getHSL(hsl);
      // houppier clairsemé : l'orthophoto montre surtout le sol (gravier, herbe sèche) → vert par défaut
      if (hsl.s < 0.12 || (hsl.h > 0.03 && hsl.h < 0.16 && hsl.l > 0.3)) Object.assign(hsl, { h: 0.27, s: 0.3, l: 0.28 });
      // ombres bleutées ou violacées de l'orthophoto → vert sombre de conifère
      if (hsl.h > 0.45 || hsl.h < 0.02) Object.assign(hsl, { h: 0.36, s: Math.max(0.22, hsl.s * 0.6) });
      col.setHSL(hsl.h, Math.min(0.55, hsl.s * 1.25 + 0.08), THREE.MathUtils.clamp(hsl.l * 1.25 + 0.06, 0.18, 0.5));
      crowns.setColorAt(k, col);

      const tr = THREE.MathUtils.clamp(0.12 + r * 0.035, 0.12, 0.6);
      m.compose(pos.set(x, y0 - 0.3, z), q.identity(), s.set(tr, cy - y0 + 0.3, tr));
      trunks.setMatrixAt(ti++, m);
      colliders.push({ x, z, r: tr + 0.25 });
    });
    crowns.instanceMatrix.needsUpdate = true;
    crowns.instanceColor.needsUpdate = true;
    crowns.computeBoundingSphere();
    group.add(crowns);
  });
  trunks.computeBoundingSphere();
  group.add(trunks);
  return { group, colliders };
}

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
