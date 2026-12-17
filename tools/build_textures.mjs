#!/usr/bin/env node
// Textures PBR libres de droits (CC0) : téléchargement, réduction en 1K, compression KTX2 (Basis Universal).
// Sources et auteurs : docs/CREDITS.md.  Usage : node tools/build_textures.mjs
// Sortie : public/assets/textures/<nom>_{col,nor,arm}.ktx2 et textures.json
//   (taille d'un motif en mètres, couleur moyenne de la texture pour garder les teintes relevées sur les photos).
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import sharp from 'sharp';
import { encodeToKTX2 } from 'ktx2-encoder';
import * as THREE from 'three';
import { HDRLoader } from 'three/examples/jsm/loaders/HDRLoader.js';

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const RAW = path.join(ROOT, 'data/raw/textures');
const OUT = path.join(ROOT, 'public/assets/textures');
fs.mkdirSync(RAW, { recursive: true });
fs.mkdirSync(OUT, { recursive: true });

// nom : [source, identifiant, taille du motif en m (si la source ne la donne pas), taille en px]
const LISTE = {
  enduit: ['polyhaven', 'white_plaster_rough_02'],
  pierre: ['polyhaven', 'old_sandstone_02'],
  ardoise: ['polyhaven', 'roof_slates_02'],
  tuile: ['polyhaven', 'clay_roof_tiles_02'],
  gravier: ['polyhaven', 'gravel_floor'],
  bois: ['polyhaven', 'wood_planks_grey'],
  herbe: ['ambientcg', 'Grass004', 2.0],
  // intérieurs
  veinage: ['polyhaven', 'oak_veneer_01'],      // fil du bois : parquets, meubles, poutres
  marbre: ['polyhaven', 'marble_01'],
  platre: ['polyhaven', 'plastered_wall_04'],   // plafonds, murs peints, chaux
  tissu: ['polyhaven', 'rough_linen'],          // tentures, sièges, nappes
  tapis: ['polyhaven', 'dirty_carpet'],
  terre: ['polyhaven', 'dirt'],                 // sol en terre battue du colombier
};
const FEUILLES = ['ambientcg', 'LeafSet024'];   // feuilles détourées : on en compose des rameaux (plus bas)

const get = async (url, file) => {
  if (fs.existsSync(file)) return file;
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status} ${url}`);
  fs.writeFileSync(file, Buffer.from(await r.arrayBuffer()));
  return file;
};

const decode = async (buf) => {
  const { data, info } = await sharp(buf).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  return { data: new Uint8Array(data), width: info.width, height: info.height };
};

async function ktx2(input, out, { normal = false, srgb = true, size = 1024, uastc = normal } = {}) {
  const png = await sharp(input).resize(size, size).png().toBuffer();
  const enc = await encodeToKTX2(new Uint8Array(png), {
    isUASTC: uastc, needSupercompression: uastc, isNormalMap: normal, generateMipmap: true,
    isSetKTX2SRGBTransferFunc: srgb && !normal, isPerceptual: srgb && !normal, qualityLevel: 200, imageDecoder: decode,
  });
  fs.writeFileSync(out, enc);
  return enc.length;
}

// couleur moyenne (linéaire) : le matériau garde sa teinte, la texture n'apporte que le détail
async function moyenne(file) {
  const { data } = await sharp(file).resize(64, 64).removeAlpha().raw().toBuffer({ resolveWithObject: true });
  const lin = (c) => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4);
  const s = [0, 0, 0];
  for (let i = 0; i < data.length; i += 3) for (let k = 0; k < 3; k++) s[k] += lin(data[i + k]);
  return s.map((v) => +(v / (data.length / 3)).toFixed(4));
}

// ONLY=rameau,ao node tools/build_textures.mjs : ne refait que ces étapes (les autres gardent textures.json)
const ONLY = process.env.ONLY?.split(',');
const ancien = fs.existsSync(path.join(OUT, 'textures.json')) ? JSON.parse(fs.readFileSync(path.join(OUT, 'textures.json'))) : {};
const manifeste = {};
for (const [nom, [src, id, motif, px = 1024]] of Object.entries(LISTE)) {
  if (ONLY && !ONLY.includes(nom) && ancien[nom]) { manifeste[nom] = ancien[nom]; continue; }
  const dir = path.join(RAW, id);
  fs.mkdirSync(dir, { recursive: true });
  let col, nor, arm, alpha, taille = motif;   // alpha : réservé (textures à transparence)
  if (src === 'polyhaven') {
    const files = await (await fetch(`https://api.polyhaven.com/files/${id}`)).json();
    const info = await (await fetch(`https://api.polyhaven.com/info/${id}`)).json();
    taille = taille ?? info.dimensions[0] / 1000;
    col = await get(files.Diffuse['1k'].jpg.url, path.join(dir, 'col.jpg'));
    nor = await get(files.nor_gl['1k'].jpg.url, path.join(dir, 'nor.jpg'));
    arm = await get(files.arm['1k'].jpg.url, path.join(dir, 'arm.jpg'));
  } else {
    const zip = await get(`https://ambientcg.com/get?file=${id}_1K-JPG.zip`, path.join(dir, `${id}.zip`));
    execFileSync('unzip', ['-o', '-q', zip, '-d', dir]);
    const f = (suffix) => path.join(dir, `${id}_1K-JPG_${suffix}.jpg`);
    col = f('Color');
    nor = f('NormalGL');
    // ARM à la mode glTF : R = occlusion, G = rugosité, B = métal
    const rough = await sharp(f('Roughness')).greyscale().raw().toBuffer({ resolveWithObject: true });
    const ao = fs.existsSync(f('AmbientOcclusion')) ? (await sharp(f('AmbientOcclusion')).resize(rough.info.width, rough.info.height).greyscale().raw().toBuffer()) : null;
    const n = rough.info.width * rough.info.height, buf = Buffer.alloc(n * 3);
    for (let i = 0; i < n; i++) { buf[i * 3] = ao ? ao[i] : 255; buf[i * 3 + 1] = rough.data[i]; buf[i * 3 + 2] = 0; }
    arm = path.join(dir, 'arm.png');
    await sharp(buf, { raw: { width: rough.info.width, height: rough.info.height, channels: 3 } }).png().toFile(arm);
  }
  const tailles = {
    col: await ktx2(alpha ?? col, path.join(OUT, `${nom}_col.ktx2`), { size: px }),
    nor: await ktx2(nor, path.join(OUT, `${nom}_nor.ktx2`), { normal: true, size: Math.min(px, 512) }),   // relief : 512 px suffisent
    arm: await ktx2(arm, path.join(OUT, `${nom}_arm.ktx2`), { srgb: false, size: px }),
  };
  manifeste[nom] = { source: `${src}:${id}`, motif_m: taille, moyenne: await moyenne(col), alpha: !!alpha };
  console.log(nom.padEnd(9), id.padEnd(24), `${taille} m`, Object.entries(tailles).map(([k, v]) => `${k} ${(v / 1024).toFixed(0)} Ko`).join(', '));
}

// ---------------------------------------------------------------- rameaux pour les arbres (cartes à transparence)
// 9 feuilles détourées de LeafSet024, posées par centaines sur des rameaux dessinés : un rameau feuillu (été)
// et le même sans feuilles (hiver). Les cartes des houppiers utilisent ces deux images.
if (ONLY && !ONLY.includes('rameau') && ancien.rameau) manifeste.rameau = ancien.rameau;
else {
  const [, id] = FEUILLES;
  const dir = path.join(RAW, id);
  fs.mkdirSync(dir, { recursive: true });
  const zip = await get(`https://ambientcg.com/get?file=${id}_1K-JPG.zip`, path.join(dir, `${id}.zip`));
  execFileSync('unzip', ['-o', '-q', zip, '-d', dir]);
  const col = path.join(dir, `${id}_1K-JPG_Color.jpg`), op = path.join(dir, `${id}_1K-JPG_Opacity.jpg`);
  const a = await sharp(op).greyscale().toBuffer();
  const rgba = await sharp(col).joinChannel(a).png().toBuffer();
  const S = 1024;
  let seed = 7;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  // Rameau feuillu vu d'assez loin : une tige, des ramilles sur 4 niveaux, et ~1500 petites feuilles (2 à 3 % de la
  // carte) posées le long de chaque ramille, alternées, plus sombres vers le cœur (ombre propre du feuillage).
  const tiges = [], segs = [];
  const branche = (x, y, ang, len, w, d) => {
    const cx = (x + x + Math.cos(ang) * len) / 2 + (rnd() - 0.5) * len * 0.25, cy = (y + y + Math.sin(ang) * len) / 2 + (rnd() - 0.5) * len * 0.25;
    const x2 = x + Math.cos(ang) * len, y2 = y + Math.sin(ang) * len;
    tiges.push(`<path d="M${x.toFixed(1)} ${y.toFixed(1)} Q${cx.toFixed(1)} ${cy.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}" stroke="#4a3b2c" stroke-width="${w.toFixed(1)}" fill="none" stroke-linecap="round"/>`);
    segs.push([x, y, cx, cy, x2, y2, ang, d]);
    if (d > 0) {
      const nb = d >= 3 ? 4 : 3;
      for (let k = 0; k < nb; k++) {
        const t = 0.25 + (0.65 * k) / nb + rnd() * 0.08, u = 1 - t;
        const px = u * u * x + 2 * u * t * cx + t * t * x2, py = u * u * y + 2 * u * t * cy + t * t * y2;
        branche(px, py, ang + (k % 2 ? 1 : -1) * (0.55 + rnd() * 0.5), len * (0.66 - 0.06 * k) * (0.85 + rnd() * 0.3), w * 0.62, d - 1);
      }
    }
  };
  branche(S / 2, S - 8, -Math.PI / 2, S * 0.6, 16, 4);
  const svg = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}">${tiges.join('')}</svg>`);
  const rameaux = await sharp(svg).png().toBuffer();
  // feuilles préparées : 9 formes × 3 tons × 8 orientations × 2 tailles
  const feuilles = [];
  for (let i = 0; i < 9; i++) feuilles.push(await sharp(rgba).extract({ left: (i % 3) * 341, top: Math.floor(i / 3) * 341, width: 341, height: 341 }).png().toBuffer());
  const pret = new Map();
  const feuille = async (i, ton, rot, taille) => {
    const k = `${i}|${ton}|${rot}|${taille}`;
    if (!pret.has(k)) {
      const t = [22, 30][taille], b = [0.55, 0.8, 1.05][ton];
      const f = await sharp(feuilles[i]).resize(t, t).modulate({ brightness: b, saturation: 0.72 + 0.08 * ton, hue: [-8, 0, 10][ton] })
        .rotate(rot * 45, { background: { r: 0, g: 0, b: 0, alpha: 0 } }).png().toBuffer();
      pret.set(k, [f, (await sharp(f).metadata()).width]);
    }
    return pret.get(k);
  };
  const poses = [];
  for (const [x, y, cx, cy, x2, y2, ang, d] of segs) {
    if (d > 2) continue;   // les grosses tiges restent visibles
    const n = d === 0 ? 9 : 6;
    for (let j = 0; j < n; j++) {
      const t = 0.15 + (0.85 * j) / n, u = 1 - t, sg = j % 2 ? 1 : -1;
      const px = u * u * x + 2 * u * t * cx + t * t * x2, py = u * u * y + 2 * u * t * cy + t * t * y2;
      const a2 = ang + sg * (0.5 + rnd() * 0.6);
      const taille = rnd() < 0.55 ? 0 : 1;
      const ton = Math.min(2, Math.max(0, Math.round(d * 0.5 + rnd() * 1.6 - 0.3)));   // ramilles du bout : plus claires
      const rot = (((Math.round(((a2 * 180) / Math.PI + 90) / 45)) % 8) + 8) % 8;
      const [f, w] = await feuille(Math.floor(rnd() * 9), 2 - Math.min(2, ton), rot, taille);
      const L = [22, 30][taille] * 0.5;
      const qx = Math.round(px + Math.cos(a2) * L - w / 2), qy = Math.round(py + Math.sin(a2) * L - w / 2);
      if (qx > 0 && qy > 40 && qx + w < S && qy + w < S) poses.push({ input: f, left: qx, top: qy });
    }
  }
  // en bout de ramille, une petite grappe en plus (silhouette dense mais ajourée)
  for (const [, , , , x2, y2, ang, d] of segs) if (d === 0) for (let j = 0; j < 4; j++) {
    const a2 = ang + (rnd() - 0.5) * 1.6;
    const [f, w] = await feuille(Math.floor(rnd() * 9), rnd() < 0.5 ? 0 : 1, (((Math.round(((a2 * 180) / Math.PI + 90) / 45)) % 8) + 8) % 8, 1);
    const qx = Math.round(x2 + Math.cos(a2) * 12 - w / 2), qy = Math.round(y2 + Math.sin(a2) * 12 - w / 2);
    if (qx > 0 && qy > 40 && qx + w < S && qy + w < S) poses.push({ input: f, left: qx, top: qy });
  }
  console.log('rameau   ', `${poses.length} feuilles`);
  const ete0 = path.join(dir, 'rameau_ete0.png'), ete = path.join(dir, 'rameau_ete.png'), hiver = path.join(dir, 'rameau_hiver.png');
  const vide = () => sharp({ create: { width: S, height: S, channels: 4, background: { r: 74, g: 59, b: 44, alpha: 0 } } });
  await vide().composite([{ input: rameaux }, ...poses]).png().toFile(ete0);
  // deux pastilles opaques en haut à gauche (32 px) : couleur moyenne des feuilles (masse intérieure du houppier)
  // et écorce (tronc, branches) ; les cartes n'utilisent pas cette bande (cf. src/trees.js, V0)
  const { data: px0 } = await sharp(ete0).raw().toBuffer({ resolveWithObject: true });
  const m = [0, 0, 0];
  let na = 0;
  for (let i = 0; i < px0.length; i += 4) if (px0[i + 3] > 200) { for (let k = 0; k < 3; k++) m[k] += px0[i + k]; na++; }
  const vert = m.map((v) => Math.round((v / na) * 0.8));
  const pastilles = (c, e = '#6b5a48') => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}">
    <rect x="0" y="0" width="32" height="32" fill="rgb(${c.join(',')})"/><rect x="32" y="0" width="32" height="32" fill="${e}"/></svg>`);
  await vide().composite([{ input: rameaux }, ...poses, { input: await sharp(pastilles(vert)).png().toBuffer() }]).png().toFile(ete);
  // hiver : ramilles plus nombreuses et plus marquées (sinon invisibles de loin)
  tiges.length = 0;
  segs.length = 0;
  branche(S / 2, S - 8, -Math.PI / 2, S * 0.5, 20, 4);
  const nus = await sharp(Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}">${tiges.join('').replaceAll('#4a3b2c', '#5a4a3b')}</svg>`)).png().toBuffer();
  await vide().composite([{ input: nus }, { input: await sharp(pastilles([92, 78, 62])).png().toBuffer() }]).png().toFile(hiver);
  // conifère : branche de sapin à plat (tige, rameaux alternés, aiguilles fines serrées), plus claire au bout
  const traits = [];
  const rameau = (x, y, ang, len, d) => {
    const x2 = x + Math.cos(ang) * len, y2 = y + Math.sin(ang) * len;
    traits.push(`<line x1="${x.toFixed(1)}" y1="${y.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#4a3b2c" stroke-width="${(3 + d * 3).toFixed(1)}" stroke-linecap="round"/>`);
    for (let t = 0.05; t < 1; t += 0.018) for (const sg of [-1, 1]) {
      const px = x + (x2 - x) * t, py = y + (y2 - y) * t, a2 = ang + sg * (0.8 + rnd() * 0.6), l = (30 + rnd() * 16) * (1 - t * 0.35) * (d ? 1.25 : 1);
      const g = Math.round((50 + rnd() * 45) * (0.8 + 0.4 * t));
      traits.push(`<line x1="${px.toFixed(1)}" y1="${py.toFixed(1)}" x2="${(px + Math.cos(a2) * l).toFixed(1)}" y2="${(py + Math.sin(a2) * l).toFixed(1)}" stroke="rgb(${Math.round(g * 0.42)},${g},${Math.round(g * 0.5)})" stroke-width="4.5" stroke-linecap="round"/>`);
    }
    if (d > 0) for (let k = 0; k < 16; k++) rameau(x + (x2 - x) * (0.08 + 0.055 * k), y + (y2 - y) * (0.08 + 0.055 * k), ang + (k % 2 ? 1 : -1) * (0.8 + rnd() * 0.2), len * (0.44 - 0.022 * k), d - 1);
  };
  rameau(S / 2, S - 10, -Math.PI / 2, S * 0.9, 1);
  const sapin = path.join(dir, 'sapin.png');
  await vide().composite([{ input: Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}">${traits.join('')}</svg>`) },
    { input: await sharp(pastilles([30, 52, 34])).png().toBuffer() }]).png().toFile(sapin);
  const t1 = await ktx2(ete, path.join(OUT, 'rameau_ete.ktx2'), { size: S });
  const t2 = await ktx2(hiver, path.join(OUT, 'rameau_hiver.ktx2'), { size: S });
  const t3 = await ktx2(sapin, path.join(OUT, 'sapin.ktx2'), { size: S });
  manifeste.rameau = { source: `ambientcg:${id}`, moyenne: await moyenne(ete), sapin: await moyenne(sapin) };
  console.log('rameaux  ', id.padEnd(24), `été ${(t1 / 1024).toFixed(0)} Ko, hiver ${(t2 / 1024).toFixed(0)} Ko, sapin ${(t3 / 1024).toFixed(0)} Ko`);
}

// ---------------------------------------------------------------- ciels (HDRI Poly Haven), un par saison
// ciel_<saison>_1k.hdr : éclairage d'ambiance (reflets, lumière du ciel) ;
// ciel_<saison>.jpg : image du ciel à l'écran (4K, moitié haute). Le soleil de la scène prend la hauteur de celui de l'HDRI.
const CIELS = {
  ete: ['kloofendal_48d_partly_cloudy_puresky', 1.6],   // été, soleil à 48°, quelques nuages
  hiver: ['syferfontein_18d_clear_puresky', 2.2],       // hiver, soleil bas à 18°, ciel clair
};
for (const [saison, [CIEL, expo]] of Object.entries(CIELS)) {
  const cle = `ciel_${saison}`;
  if (ONLY && !ONLY.includes('ciel') && ancien[cle]) { manifeste[cle] = ancien[cle]; continue; }
  const files = await (await fetch(`https://api.polyhaven.com/files/${CIEL}`)).json();
  const dir = path.join(RAW, CIEL);
  fs.mkdirSync(dir, { recursive: true });
  const h1 = await get(files.hdri['1k'].hdr.url, path.join(dir, '1k.hdr'));
  const h4 = await get(files.hdri['4k'].hdr.url, path.join(dir, '4k.hdr'));
  fs.copyFileSync(h1, path.join(OUT, `${cle}_1k.hdr`));
  const hdr = new HDRLoader().setDataType(THREE.FloatType).parse(fs.readFileSync(h4).buffer);
  const { width: W, height: Hh, data } = hdr;
  // soleil : pixel le plus lumineux
  let best = 0, bi = 0;
  for (let i = 0; i < W * Hh; i++) { const l = data[i * 4] + data[i * 4 + 1] + data[i * 4 + 2]; if (l > best) { best = l; bi = i; } }
  const su = ((bi % W) + 0.5) / W, sv = (Math.floor(bi / W) + 0.5) / Hh;
  // moitié haute + 6 % sous l'horizon, tons compressés doucement (exposition, puis sRGB)
  const H2 = Math.round(Hh * 0.56), out = Buffer.alloc(W * H2 * 3);
  const tm = (c) => { const x = 1 - Math.exp(-c * expo); return Math.round(255 * (x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055)); };
  for (let y = 0; y < H2; y++) for (let x = 0; x < W; x++) {
    const i = (y * W + x) * 4, o = (y * W + x) * 3;   // ligne 0 du HDR = zénith
    for (let k = 0; k < 3; k++) out[o + k] = Math.min(255, tm(data[i + k]));
  }
  await sharp(out, { raw: { width: W, height: H2, channels: 3 } }).jpeg({ quality: 82, mozjpeg: true }).toFile(path.join(OUT, `${cle}.jpg`));
  manifeste[cle] = { source: `polyhaven:${CIEL}`, soleil_u: +su.toFixed(4), soleil_v: +sv.toFixed(4), part_haute: +(H2 / Hh).toFixed(4), exposition: expo };
  console.log(cle.padEnd(11), CIEL, `soleil u=${su.toFixed(3)}, hauteur ${((0.5 - sv) * 180).toFixed(1)}°`, `${(fs.statSync(path.join(OUT, `${cle}.jpg`)).size / 1024).toFixed(0)} Ko`);
}

// ---------------------------------------------------------------- occlusion précalculée (tools/blender/bake_ao.py)
for (const n of ['ao_batiments', 'ao_sol']) {   // intérieurs : occlusion comprise dans la lumière précalculée (lum_*)
  if (ONLY && !ONLY.includes('ao')) break;
  const src = path.join(ROOT, 'data/processed', `${n}.png`);
  if (!fs.existsSync(src)) { console.log(n, ': absent (lancer bake_ao.py)'); continue; }
  const m = await sharp(src).metadata();
  // léger flou : atténue le bruit des quelques échantillons du précalcul
  const lisse = await sharp(src).blur(0.8).png().toBuffer();
  const t = await ktx2(lisse, path.join(OUT, `${n}.ktx2`), { srgb: false, size: Math.min(m.width, 2048) });   // 2K maximum
  console.log(n.padEnd(9), `${m.width} px`, `${(t / 1024).toFixed(0)} Ko`);
}
// ---------------------------------------------------------------- lumière précalculée des intérieurs (bake_ao.py)
// HDR → 8 bits : L / échelle, encodé en sRGB (plus de nuances dans les ombres) ; UASTC (pas de paliers visibles).
for (const nom of ['batiments', 'rez_de_chaussee', 'premier_etage', 'colombier']) {   // batiments : rebonds seuls
  if (ONLY && !ONLY.includes('lum')) { if (ancien[`lum_${nom}`]) manifeste[`lum_${nom}`] = ancien[`lum_${nom}`]; continue; }
  const src = path.join(ROOT, 'data/processed', `lum_${nom}.hdr`);
  if (!fs.existsSync(src)) { console.log(`lum_${nom} : absent (lancer bake_ao.py)`); continue; }
  const hdr = new HDRLoader().setDataType(THREE.FloatType).parse(fs.readFileSync(src).buffer);
  const { width: W, height: Hh, data } = hdr;
  const vals = [];
  for (let i = 0; i < W * Hh; i += 7) { const m = Math.max(data[i * 4], data[i * 4 + 1], data[i * 4 + 2]); if (m > 0) vals.push(m); }
  vals.sort((a, b) => a - b);
  const echelle = vals[Math.floor(vals.length * 0.98)] || 1;
  const buf = Buffer.alloc(W * Hh * 3);
  const enc = (x) => Math.round(255 * (x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055));
  for (let i = 0; i < W * Hh; i++) for (let k = 0; k < 3; k++) buf[i * 3 + k] = enc(Math.min(1, data[i * 4 + k] / echelle));
  const png = await sharp(buf, { raw: { width: W, height: Hh, channels: 3 } }).blur(0.7).png().toBuffer();
  const t = await ktx2(png, path.join(OUT, `lum_${nom}.ktx2`), { srgb: true, size: Math.min(W, 2048), uastc: true });
  manifeste[`lum_${nom}`] = { echelle: +echelle.toFixed(4) };
  console.log(`lum_${nom}`, `${W} px`, `échelle ${echelle.toFixed(3)}`, `${(t / 1024).toFixed(0)} Ko`);
}
fs.writeFileSync(path.join(OUT, 'textures.json'), JSON.stringify(manifeste, null, 1));
