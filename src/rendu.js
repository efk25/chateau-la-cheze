import * as THREE from 'three';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { asset } from './asset.js';
import { EFFETS, ACES_INVERSE } from './effets.js';

// Rendu réaliste de l'extérieur : textures PBR (Poly Haven, ambientCG — docs/CREDITS.md), ciel HDRI,
// soleil d'hiver bas, occlusion ambiante précalculée dans Blender (tools/blender/bake_ao.py).
// Saison : ?saison=hiver (arbres sans feuilles, herbe d'hiver) ; été par défaut.

const params = new URLSearchParams(location.search);
export const SAISON = params.get('saison') === 'hiver' ? 'hiver' : 'ete';

// Soleil à Latillé (46,6° N), début d'après-midi. Sa hauteur est celle du soleil de la photo du ciel (HDRI) :
//   été (par défaut) : 48°, azimut 215° (sud-ouest) ; hiver : 18°, azimut 200° (sud-sud-ouest).
// Repère : x = est, z = sud. SUN_DIR est fixé par ciel() une fois la photo du ciel connue.
const D = Math.PI / 180;
const AZIMUT = { ete: 215, hiver: 200 }[SAISON] * D;
export const SUN_DIR = new THREE.Vector3(0, 1, 0);
// lumières de l'extérieur : soleil (couleur, intensité), ciel / sol (lumière renvoyée), ciel HDRI, brume
export const LUMIERE = {
  ete: { soleil: [0xfff1dc, 3.4], hemi: [0xe6ebf0, 0xb3a17c, 0.45], env: 0.8, brume: 0xcfdbe4 },
  hiver: { soleil: [0xffe4c4, 3.2], hemi: [0xe6ebf0, 0xb09a78, 0.45], env: 0.75, brume: 0xc9d6df },
}[SAISON];
export const BRUME = new THREE.Color(LUMIERE.brume);   // couleur de l'horizon du ciel (brume légère)

let ktx2;
export function textures(renderer) {
  if (!ktx2) ktx2 = new KTX2Loader().setTranscoderPath(`${import.meta.env.BASE_URL}basis/`).detectSupport(renderer);
  return ktx2;
}
const cache = new Map();
function tex(renderer, nom, { repeat = 1, srgb = false } = {}) {
  const key = nom + repeat;
  if (!cache.has(key)) {
    cache.set(key, textures(renderer).loadAsync(asset(`/assets/textures/${nom}.ktx2`)).then((t) => {
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.repeat.set(repeat, repeat);
      t.anisotropy = 4;
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      return t;
    }));
  }
  return cache.get(key);
}

// ---------------------------------------------------------------- ciel et éclairage d'ambiance
export async function ciel(renderer, scene, manifeste) {
  const c = manifeste[`ciel_${SAISON}`];
  const el = (0.5 - c.soleil_v) * Math.PI;
  SUN_DIR.set(Math.sin(AZIMUT) * Math.cos(el), Math.sin(el), -Math.cos(AZIMUT) * Math.cos(el));
  // rotation qui amène le soleil de l'HDRI dans la direction du soleil de la scène
  const phiHdr = (c.soleil_u - 0.5) * 2 * Math.PI;
  const phiScene = Math.atan2(SUN_DIR.z, SUN_DIR.x);
  const rot = phiHdr - phiScene;

  const hdr = await new HDRLoader().setDataType(THREE.FloatType).loadAsync(asset(`/assets/textures/ciel_${SAISON}_1k.hdr`));
  // le soleil est une lumière à part (ombres) : on l'efface du ciel d'ambiance, sinon il éclaire aussi les zones d'ombre
  const px = hdr.image.data;
  for (let i = 0; i < px.length; i += 4) {
    const l = 0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2];
    if (l > 2.5) for (let k = 0; k < 3; k++) px[i + k] *= 2.5 / l;
  }
  hdr.needsUpdate = true;
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromEquirectangular(hdr).texture;
  scene.environmentRotation.set(0, rot, 0);
  scene.environmentIntensity = LUMIERE.env;
  hdr.dispose();
  pmrem.dispose();

  const img = await new THREE.TextureLoader().loadAsync(asset(`/assets/textures/ciel_${SAISON}.jpg`));
  img.colorSpace = THREE.SRGBColorSpace;
  img.generateMipmaps = false;           // pas de couture visible au raccord de l'image
  img.minFilter = THREE.LinearFilter;
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false, toneMapped: false,
    uniforms: { t: { value: img }, rot: { value: rot }, part: { value: c.part_haute }, brume: { value: BRUME } },
    vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); gl_Position.z = gl_Position.w; }',
    fragmentShader: `uniform sampler2D t; uniform float rot; uniform float part; uniform vec3 brume; varying vec3 vP;
      ${EFFETS ? ACES_INVERSE : ''}
      void main(){
        vec3 d = normalize(vP);
        float phi = atan(d.z, d.x) + rot;
        float u = fract(phi / 6.2831853 + 0.5);
        float v = (0.5 - asin(clamp(d.y, -1.0, 1.0)) / 3.14159265) / part;   // 0 au zénith
        vec3 c = texture2D(t, vec2(u, 1.0 - min(v, 0.999))).rgb;   // image retournée au chargement (flipY)
        // près de l'horizon, la brume du paysage
        c = mix(c, brume, smoothstep(0.06, -0.02, d.y) * 0.85);
        ${EFFETS ? 'c = acesInverse(c);   // le tone mapping final (effets.js) rendra exactement ces couleurs' : ''}
        gl_FragColor = vec4(c, 1.0);
        #include <colorspace_fragment>
      }`,
  });
  // la texture est en sRGB : on la lit linéaire puis on ré-encode (colorspace_fragment)
  const m = new THREE.Mesh(new THREE.SphereGeometry(3000, 48, 24), mat);
  m.renderOrder = -1;
  m.frustumCulled = false;
  m.onBeforeRender = (r, s, cam) => m.position.copy(cam.position);
  m.name = 'ciel';
  return m;
}

// Intérieurs : une pièce neutre et claire tient lieu de ciel (reflets doux sur le bois ciré, le marbre, le laiton),
// en plus de la lumière d'ambiance de chaque pièce et des lampes.
export const ENV_DEDANS = 0.1;
// exposition de la lumière précalculée des intérieurs (1 = valeurs physiques de Blender)
export const LUM_EXPO = Number(params.get('expo') ?? 0.8);
// lumière renvoyée dehors : soleil de Blender (5) ramené à celui de la visite (3,4) ; ?rebonds= pour régler
const REBONDS = Number(params.get('rebonds') ?? 0.68);
export function cielInterieur(renderer) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const t = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  pmrem.dispose();
  return t;
}

// ---------------------------------------------------------------- bruit pour casser la répétition des motifs
const BRUIT = /* glsl */`
  float h12(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
    return mix(mix(h12(i), h12(i+vec2(1,0)), f.x), mix(h12(i+vec2(0,1)), h12(i+vec2(1,1)), f.x), f.y); }
  float fbm(vec2 p){ return 0.55*vnoise(p) + 0.3*vnoise(p*2.7+3.1) + 0.15*vnoise(p*6.1+7.7); }
`;

// Détail de la texture autour de la couleur de base (part k), puis variation de teinte à grande échelle
// en coordonnées du monde (taches d'humidité, herbe plus ou moins verte).
function detail(mat, moy, k, force, echelle = 0.08) {
  const m = moy.map((v) => v.toFixed(4)).join(',');
  mat.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWP;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvWP = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP;\n${BRUIT}`)
      .replace('#include <map_fragment>', `
        #ifdef USE_MAP
          vec3 det = texture2D(map, vMapUv).rgb / vec3(${m});
          diffuseColor.rgb *= mix(vec3(1.0), det, ${k.toFixed(2)});
        #endif
        diffuseColor.rgb *= 1.0 + ${force.toFixed(3)} * (fbm(vWP.xz * ${echelle.toFixed(4)} + vWP.y * 0.05) - 0.5) * 2.0;`);
  };
  mat.customProgramCacheKey = () => `det${m}_${k}_${force}`;
}

// ---------------------------------------------------------------- matériaux du château et de la cour
// matériau du glTF -> [jeu de textures, intensité du relief, part du détail de couleur, variation à grande échelle]
// La couleur relevée sur les photos reste la couleur de base ; la texture la module autour de 1 (détail / moyenne).
const HABILLAGE = {
  mur: ['enduit', 0.4, 0.22, 0.06], mur_ailes: ['enduit', 0.4, 0.25, 0.07], ferme_mur: ['enduit', 0.6, 0.4, 0.08], cheminee: ['enduit', 0.6, 0.3, 0.05],
  pierre_claire: ['pierre', 0.6, 0.35, 0.04], soubassement: ['pierre', 0.9, 0.55, 0.07],
  ardoise: ['ardoise', 1.0, 0.75, 0.05], tuile: ['tuile', 1.0, 0.75, 0.1], tuile_pavillon: ['tuile', 1.0, 0.75, 0.08], ferme_toit: ['tuile', 1.0, 0.8, 0.12],
  pavage: ['gravier', 1.0, 0.8, 0.1], pelouse: ['herbe', 0.8, 0.85, 0.22],
  porte: ['bois', 0.3, 0.25, 0], menuiserie: ['bois', 0.2, 0.15, 0], treillage: ['bois', 0.6, 0.6, 0], caisse: ['bois', 0.35, 0.3, 0],
};

// Intérieurs et colombier : même principe, détail plus discret (la couleur relevée sur les photos prime).
// Les reflets restent ceux du matériau (bois ciré, marbre poli) : pas de carte de rugosité.
const BOIS = (k = 0.45) => ['veinage', 0.25, k, 0.04];
const PEINT = ['platre', 0.3, 0.12, 0.03];
const ETOFFE = ['tissu', 0.6, 0.35, 0.03];
const TAPIS = ['tapis', 0.7, 0.3, 0.03];
const MARBRE = ['marbre', 0.2, 0.55, 0.02];
const DEDANS = {
  parquet: BOIS(0.5), parquet_clair: BOIS(0.5), chene: BOIS(), chene_clair: BOIS(), noyer: BOIS(), acajou: BOIS(), palissandre: BOIS(),
  merisier: BOIS(), bois_clair: BOIS(), vaisselier: BOIS(), statue_bois: BOIS(0.3), boulle: BOIS(0.3),
  plafond: PEINT, platre: PEINT, chaux: ['platre', 0.5, 0.3, 0.06], blanc_boiserie: PEINT, gris_bleu: PEINT, moulure_blanche: PEINT, moulure: PEINT,
  boiserie: PEINT, boiserie_grise: PEINT, vert: PEINT, mur_cuisine: PEINT, menuiserie: PEINT, volet: PEINT, porte_olive: PEINT, porte_creme: PEINT,
  ocre: PEINT, ocre_fonce: PEINT, radiateur: PEINT,
  pierre: ['pierre', 0.6, 0.3, 0.05], pierre_brute: ['pierre', 0.9, 0.5, 0.06], dalle: ['pierre', 0.4, 0.25, 0.04], dalle_chapelle: ['pierre', 0.4, 0.25, 0.04],
  tomette: ['pierre', 0.5, 0.3, 0.06], seuil: ['pierre', 0.7, 0.4, 0.05],
  marbre: MARBRE, marbre_blanc: MARBRE, marbre_rouge: MARBRE, marbre_breche: ['marbre', 0.2, 0.3, 0.02], marbre_noir: MARBRE,
  velours: ETOFFE, velours_beige: ETOFFE, velours_vert: ETOFFE, tissu_olive: ETOFFE, tissu_fleuri: ETOFFE, housse: ETOFFE, nappe: ETOFFE,
  nappe_jaune: ETOFFE, rideau: ETOFFE, rideau_jaune: ETOFFE, damas: ETOFFE, tenture: ETOFFE, paille: ['tissu', 1.0, 0.5, 0.04],
  tapis_beige: TAPIS, tapis_rouge: TAPIS, tapis_ocre: TAPIS, tapis_bord: TAPIS, tapis_persan: TAPIS, aubusson: TAPIS, aubusson_bord: TAPIS,
  chemin: TAPIS, chemin_motif: TAPIS, tapis_billard: ['tissu', 0.3, 0.2, 0.02],
  // colombier
  terre: ['terre', 1.0, 0.8, 0.12], bois: ['veinage', 0.5, 0.6, 0.08], bois_sombre: ['veinage', 0.5, 0.6, 0.08], latte: ['veinage', 0.5, 0.6, 0.08],
  boulin: ['platre', 0.8, 0.45, 0.08], tuile_dessous: ['tuile', 0.8, 0.6, 0.08],
};

export async function habiller(renderer, root, manifeste, nom = 'batiments') {
  const dehors = nom === 'batiments', table = dehors ? HABILLAGE : DEDANS;
  // intérieurs : lumière précalculée dans Blender (soleil par les fenêtres, ciel, lampes, rebonds, occlusion comprise)
  // dehors : seulement la lumière renvoyée par le sol et les murs (le soleil et ses ombres restent en direct)
  const infoLum = manifeste[`lum_${nom}`];
  const lum = infoLum ? await tex(renderer, `lum_${nom}`, { srgb: true }).catch(() => null) : null;
  if (lum) { lum.channel = 1; lum.wrapS = lum.wrapT = THREE.ClampToEdgeWrapping; lum.repeat.set(1, 1); lum.flipY = false; }
  const ao = lum && !dehors ? null : await tex(renderer, `ao_${nom}`).catch(() => null);
  if (ao) { ao.channel = 1; ao.wrapS = ao.wrapT = THREE.ClampToEdgeWrapping; ao.repeat.set(1, 1); ao.flipY = false; }
  const jobs = [];
  root.traverse((o) => {
    if (!o.isMesh) return;
    const m = o.material, h = table[m.name];
    // vitres : verre lisse qui reflète le ciel (plus fort de biais, comme le vrai verre). Le reflet est renforcé : le
    // ciel d'ambiance est atténué et sans soleil, alors que derrière une vraie vitre la pièce est sombre.
    if (m.name === 'vitre') { m.color.multiplyScalar(0.75); m.roughness = 0.06; m.metalness = 0; m.envMapIntensity = 1.4; m.userData.vitre = true; }
    // dedans : les panneaux « jour » des fenêtres sont retirés, on voit le vrai dehors (cf. main.js, rendu en deux passes)
    if (!dehors && m.name === 'jour') { o.visible = false; return; }
    // les ampoules éblouissent un peu (halo, cf. effets.js ; plus fort que le ciel vu par les fenêtres)
    if (!dehors && EFFETS && m.name === 'ampoule' && !m.userData.eclat) { m.userData.eclat = true; m.emissiveIntensity *= 5; }
    if (lum && o.geometry.attributes.uv1) {   // l'occlusion est déjà dans la lumière précalculée
      m.lightMap = lum;
      m.lightMapIntensity = infoLum.echelle * Math.PI * (dehors ? REBONDS : LUM_EXPO);
    }
    if (ao && o.geometry.attributes.uv1 && !(lum && !dehors)) { m.aoMap = ao; m.aoMapIntensity = 1.0; }
    if (!h || !o.geometry.attributes.uv) return;
    const [jeu, relief, part, varie] = h, info = manifeste[jeu];
    const rep = 1 / (info.motif_m * (jeu === 'enduit' ? 2.5 : 1));   // enduit : grain plus large, motif moins répété
    const maps = dehors ? [`${jeu}_col`, `${jeu}_nor`, `${jeu}_arm`] : [`${jeu}_col`, `${jeu}_nor`];
    jobs.push(Promise.all(maps.map((t, i) => tex(renderer, t, { repeat: rep, srgb: i === 0 })))
      .then(([col, nor, arm]) => {
        m.map = col;
        m.normalMap = nor;
        m.normalScale.set(relief, relief);
        if (arm) { m.roughnessMap = arm; m.roughness = 1; m.metalness = 0; }
        if (SAISON === 'hiver' && jeu === 'herbe') m.color.multiply(new THREE.Color(0.85, 0.8, 0.55));   // herbe d'hiver, plus terne
        detail(m, info.moyenne, part, varie);
        m.needsUpdate = true;
      }));
  });
  await Promise.all(jobs);
  // Lumière précalculée : elle remplace toute la lumière diffuse (lampes, ambiance de la pièce, soleil) ;
  // les reflets des lampes et de la pièce restent calculés en direct.
  if (lum && !dehors) {
    root.traverse((o) => {
      const m = o.material;
      if (!o.isMesh || !m.lightMap || m.userData.lum) return;
      m.userData.lum = true;
      const avant = m.onBeforeCompile, cle = m.customProgramCacheKey;
      m.onBeforeCompile = (sh, r) => {
        avant.call(m, sh, r);
        sh.fragmentShader = sh.fragmentShader.replace('#include <lights_fragment_end>', `
          #ifdef USE_LIGHTMAP
            irradiance = lightMapIrradiance;
            reflectedLight.directDiffuse = vec3(0.0);
          #endif
          #include <lights_fragment_end>`);
      };
      m.customProgramCacheKey = () => `${cle.call(m)}_lum`;
    });
  }
  // Intérieurs : l'occlusion assombrit aussi en partie la lumière des lampes et des fenêtres (coins, dessous des
  // meubles), sinon elle ne joue que sur la lumière d'ambiance et reste peu visible.
  if (!dehors && ao) {
    root.traverse((o) => {
      const m = o.material;
      if (!o.isMesh || !m.aoMap || m.userData.aoDirect) return;
      m.userData.aoDirect = true;
      const avant = m.onBeforeCompile, cle = m.customProgramCacheKey;
      m.onBeforeCompile = (sh, r) => {
        avant.call(m, sh, r);
        sh.fragmentShader = sh.fragmentShader.replace('#include <aomap_fragment>', `#include <aomap_fragment>
          #ifdef USE_AOMAP
            reflectedLight.directDiffuse *= mix(1.0, ambientOcclusion, 0.6);
          #endif`);
      };
      m.customProgramCacheKey = () => `${cle.call(m)}_aod`;
    });
  }
}

// ---------------------------------------------------------------- terrain : orthophoto + herbe et gravier de près
export async function terrainRealiste(renderer, mesh, manifeste) {
  const [herbe, gravier, aoSol, aoInfo] = await Promise.all([
    tex(renderer, 'herbe_col', { srgb: true }), tex(renderer, 'gravier_col', { srgb: true }),
    tex(renderer, 'ao_sol').catch(() => null), fetch(asset('/assets/data/ao.json')).then((r) => r.json()).catch(() => null),
  ]);
  const old = mesh.material;
  const mat = new THREE.MeshStandardMaterial({ map: old.map, roughness: 1, metalness: 0 });
  const mh = manifeste.herbe.moyenne, mg = manifeste.gravier.moyenne;
  const s = aoInfo?.sol;
  if (aoSol) { aoSol.wrapS = aoSol.wrapT = THREE.ClampToEdgeWrapping; aoSol.repeat.set(1, 1); }
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, {
      tHerbe: { value: herbe }, tGravier: { value: gravier }, tAo: { value: aoSol },
      aoRect: { value: new THREE.Vector3(s?.x0 ?? 0, s?.z0 ?? 0, s?.taille ?? 1) },
    });
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWP;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvWP = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vWP; uniform sampler2D tHerbe, tGravier, tAo; uniform vec3 aoRect;\n${BRUIT}`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        {
          vec3 o = diffuseColor.rgb;
          // part d'herbe selon la couleur de l'orthophoto (verte : herbe ; grise ou beige : gravier, terre)
          float vert = smoothstep(0.0, 0.035, o.g - max(o.r, o.b) * 0.92);
          float n = fbm(vWP.xz * 0.045);
          vert = clamp(vert + (n - 0.5) * 0.5, 0.0, 1.0);
          vec3 dh = texture2D(tHerbe, vWP.xz / 2.0).rgb / vec3(${mh.join(',')});
          vec3 dh2 = texture2D(tHerbe, vWP.xz / 7.3 + 0.37).rgb / vec3(${mh.join(',')});
          vec3 dg = texture2D(tGravier, vWP.xz / 2.25).rgb / vec3(${mg.join(',')});
          vec3 det = mix(dg, mix(dh, dh2, 0.4), vert);
          o *= mix(vec3(1.0), det, 0.8);
          o *= 0.82 + 0.36 * n;   // taches plus sèches ou plus vertes
          ${SAISON === 'hiver' ? 'o = mix(o, vec3(dot(o, vec3(0.3, 0.55, 0.15))) * vec3(1.12, 1.0, 0.72), 0.45 * vert);'
    : 'o = mix(o, o * vec3(0.78, 1.0, 0.55), 0.6 * vert);   // été : prairie plus verte que l\'orthophoto adoucie'}
          diffuseColor.rgb = o;
        }`)
      .replace('#include <aomap_fragment>', `#include <aomap_fragment>
        {
          vec2 auv = vec2((vWP.x - aoRect.x) / aoRect.z, (vWP.z - aoRect.y) / aoRect.z);
          if (auv.x > 0.0 && auv.x < 1.0 && auv.y > 0.0 && auv.y < 1.0) {
            float a = texture2D(tAo, auv).r;
            reflectedLight.indirectDiffuse *= a;
            reflectedLight.directDiffuse *= mix(1.0, a, 0.35);
          }
        }`);
  };
  mat.customProgramCacheKey = () => `terrain_${SAISON}`;
  mesh.material = mat;
  old.dispose();
}

// ---------------------------------------------------------------- mesure des images par seconde (?fps) et résolution adaptative
// La résolution de rendu baisse d'un cran si l'on reste sous 50 i/s, remonte au-dessus de 58 (télé, vieux portable).
export function cadence(renderer, maxRatio) {
  const show = params.has('fps');
  let el;
  if (show) {
    el = document.createElement('div');
    el.style.cssText = 'position:fixed;top:8px;right:8px;z-index:99;font:600 14px/1.3 system-ui;color:#fff;background:#0008;padding:4px 8px;border-radius:6px;white-space:pre';
    document.body.append(el);
  }
  let n = 0, t0 = performance.now(), ratio = maxRatio, bas = 0, haut = 0;
  const min = Math.min(0.75, maxRatio);
  return () => {
    n++;
    const t = performance.now();
    if (t - t0 < 1000) return;
    const fps = (n * 1000) / (t - t0);
    n = 0; t0 = t;
    if (!params.has('fixe')) {
      bas = fps < 50 ? bas + 1 : 0;
      haut = fps > 58 ? haut + 1 : 0;
      if (bas >= 3 && ratio > min) { ratio = Math.max(min, ratio - 0.25); renderer.setPixelRatio(ratio); bas = 0; }
      if (haut >= 6 && ratio < maxRatio) { ratio = Math.min(maxRatio, ratio + 0.25); renderer.setPixelRatio(ratio); haut = 0; }
    }
    if (el) {
      const i = renderer.info.render;
      el.textContent = `${fps.toFixed(0)} i/s · résolution ×${ratio.toFixed(2)}\n${i.calls} appels · ${(i.triangles / 1e6).toFixed(2)} M triangles`;
    }
    window.__fps = fps;
  };
}
