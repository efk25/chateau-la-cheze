import * as THREE from 'three';
import { asset } from './asset.js';

// Terrain issu du LiDAR HD IGN (voir tools/build_terrain.py).
// Grille N×N, ligne 0 = nord ; repère local : x = est, z = sud (= -nord), y = altitude relative.
export async function loadTerrain(base = '/assets/terrain/') {
  const meta = await (await fetch(asset(base + 'terrain.json'))).json();
  const buf = await (await fetch(asset(base + 'height.bin'))).arrayBuffer();
  const h = new Float32Array(buf);
  const { n, size } = meta;
  const half = size / 2;
  const step = size / (n - 1);

  const geo = new THREE.PlaneGeometry(size, size, n - 1, n - 1);
  geo.rotateX(-Math.PI / 2); // plan horizontal ; sommets ordonnés nord → sud, ouest → est
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) pos.setY(i, h[i]);
  geo.computeVertexNormals();

  const tex = await new THREE.TextureLoader().loadAsync(asset(base + 'terrain.jpg'));
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  const mat = new THREE.MeshLambertMaterial({ map: tex });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.receiveShadow = true;
  mesh.name = 'terrain';

  // Altitude au point (x, z) par interpolation bilinéaire
  function heightAt(x, z) {
    const fx = THREE.MathUtils.clamp((x + half) / step, 0, n - 1.001);
    const fz = THREE.MathUtils.clamp((z + half) / step, 0, n - 1.001);
    const i = Math.floor(fx), j = Math.floor(fz);
    const u = fx - i, v = fz - j;
    const a = h[j * n + i], b = h[j * n + i + 1], c = h[(j + 1) * n + i], d = h[(j + 1) * n + i + 1];
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
  }

  // Au-delà des données : prolongement doux du relief jusqu'à l'horizon (dans la brume)
  const group = new THREE.Group();
  group.add(mesh, makeSkirt(h, n, size));
  return { group, mesh, heightAt, size, half };
}

function makeSkirt(h, n, size) {
  const half = size / 2;
  // contour du terrain dans l'ordre (sens horaire vu du dessus)
  const per = [];
  for (let i = 0; i < n - 1; i++) per.push([i, 0]);
  for (let j = 0; j < n - 1; j++) per.push([n - 1, j]);
  for (let i = n - 1; i > 0; i--) per.push([i, n - 1]);
  for (let j = n - 1; j > 0; j--) per.push([0, j]);
  const m = per.length;
  let mean = 0;
  for (const [i, j] of per) mean += h[j * n + i];
  mean /= m;
  const scales = [1, 1.08, 1.25, 1.6, 2.4, 4, 8];
  const verts = [], idx = [];
  for (let r = 0; r < scales.length; r++) {
    const t = Math.min(1, r / 3);
    for (const [i, j] of per) {
      const x = -half + (i / (n - 1)) * size, z = -half + (j / (n - 1)) * size;
      const y = h[j * n + i] * (1 - t) + (mean - 2) * t;
      verts.push(x * scales[r], y, z * scales[r]);
    }
  }
  for (let r = 0; r < scales.length - 1; r++)
    for (let k = 0; k < m; k++) {
      const a = r * m + k, b = r * m + ((k + 1) % m), c = a + m, d = b + m;
      idx.push(a, c, b, b, c, d);
    }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  const mat = new THREE.MeshStandardMaterial({ color: 0x7c8f62, roughness: 1, side: THREE.DoubleSide });
  const mesh = new THREE.Mesh(g, mat);
  mesh.receiveShadow = true;
  return mesh;
}
