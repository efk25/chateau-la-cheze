import * as THREE from 'three';

// Monde physique simplifié : sol (terrain + surfaces praticables des modèles)
// et obstacles 2D (troncs = cercles, bâtiments = polygones d'emprise).
const CELL = 16;

export class World {
  constructor(terrain, circles) {
    this.terrain = terrain;
    this.bounds = terrain.half - 4;
    this.grid = new Map();
    this.floors = [];
    this.ray = new THREE.Raycaster();
    this.ray.firstHitOnly = true;
    for (const c of circles) this.insert({ type: 'c', ...c }, c.x - c.r, c.z - c.r, c.x + c.r, c.z + c.r);
  }

  key(i, j) { return i * 100003 + j; }

  insert(o, x0, z0, x1, z1) {
    for (let i = Math.floor(x0 / CELL); i <= Math.floor(x1 / CELL); i++)
      for (let j = Math.floor(z0 / CELL); j <= Math.floor(z1 / CELL); j++) {
        const k = this.key(i, j);
        if (!this.grid.has(k)) this.grid.set(k, []);
        this.grid.get(k).push(o);
      }
  }

  // Emprises de bâtiments : [{ id, pts: [[x,z],...] }] (cf. tools/analyze_buildings.py)
  addFootprints(list) {
    for (const f of list) {
      if (f.walkable) continue;
      const xs = f.pts.map((p) => p[0]), zs = f.pts.map((p) => p[1]);
      this.insert({ type: 'p', pts: f.pts }, Math.min(...xs), Math.min(...zs), Math.max(...xs), Math.max(...zs));
    }
  }

  // Les objets nommés "sol_*" dans les glTF sont praticables (marches, perron, planchers)
  addMeshes(root) {
    root.updateMatrixWorld(true);
    root.traverse((o) => { if (o.isMesh && /^sol/i.test(o.name)) this.floors.push(o); });
  }

  // Intérieur (rez-de-chaussée, colombier) : plancher plat et obstacles propres, le reste du monde est ignoré
  setInterior(it) { this.interior = it || null; }

  groundAt(x, z, yHint = 1e4) {
    if (this.interior) { // plancher commun, ou marche / palier / pièce surélevée sous le visiteur
      let g = this.interior.sol;
      for (const n of this.interior.niveaux ?? []) if (n.y > g && inPolygon(x, z, n.poly)) g = n.y;
      return g;
    }
    let g = this.terrain.heightAt(x, z);
    if (this.floors.length) {
      this.ray.set(new THREE.Vector3(x, yHint, z), new THREE.Vector3(0, -1, 0));
      const hit = this.ray.intersectObjects(this.floors, false)[0];
      if (hit && hit.point.y > g) g = hit.point.y;
    }
    return g;
  }

  collide(p, r) {
    const out = { x: p.x, z: p.z };
    if (this.interior) {
      for (let iter = 0; iter < 2; iter++) for (const pts of this.interior.obstacles) pushOutPolygon(out, pts, r);
      return out;
    }
    const objs = this.grid.get(this.key(Math.floor(p.x / CELL), Math.floor(p.z / CELL))) || [];
    for (let iter = 0; iter < 2; iter++)
      for (const o of objs) {
        if (o.type === 'c') {
          const dx = out.x - o.x, dz = out.z - o.z, d = Math.hypot(dx, dz), m = o.r + r;
          if (d < m && d > 1e-6) { out.x = o.x + (dx / d) * m; out.z = o.z + (dz / d) * m; }
        } else pushOutPolygon(out, o.pts, r);
      }
    return out;
  }
}

function inPolygon(x, z, pts) {
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, zi] = pts[i], [xj, zj] = pts[j];
    if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) inside = !inside;
  }
  return inside;
}

function pushOutPolygon(p, pts, r) {
  let inside = false, best = Infinity, bx = 0, bz = 0;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, zi] = pts[i], [xj, zj] = pts[j];
    if ((zi > p.z) !== (zj > p.z) && p.x < ((xj - xi) * (p.z - zi)) / (zj - zi) + xi) inside = !inside;
    const ex = xi - xj, ez = zi - zj, L = ex * ex + ez * ez || 1;
    const t = Math.max(0, Math.min(1, ((p.x - xj) * ex + (p.z - zj) * ez) / L));
    const cx = xj + t * ex, cz = zj + t * ez, d = Math.hypot(p.x - cx, p.z - cz);
    if (d < best) { best = d; bx = cx; bz = cz; }
  }
  if (!inside && best >= r) return;
  let nx = p.x - bx, nz = p.z - bz;
  const d = Math.hypot(nx, nz) || 1;
  nx /= d; nz /= d;
  if (inside) { nx = -nx; nz = -nz; }
  p.x = bx + nx * r; p.z = bz + nz * r;
}
