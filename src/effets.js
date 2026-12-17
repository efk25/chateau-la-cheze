import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { Pass } from 'three/addons/postprocessing/Pass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

// Effets de lumière après le rendu : léger halo autour des ampoules et des bougies des lustres (dedans seulement :
// dehors, le halo du ciel voilait les arbres). La scène est rendue en haute dynamique (demi-flottants,
// anticrénelage ×4) puis le tone mapping et la conversion sRGB sont faits à la fin (OutputPass).
// ?sans_effets : rendu direct, comme avant.
export const EFFETS = !new URLSearchParams(location.search).has('sans_effets');

// halo : seuil (luminance linéaire au-delà de laquelle ça « bave »), force, étalement
const HALO = {
  dehors: null,
  dedans: { seuil: 8, force: 0.25, rayon: 0.4 },   // seulement les ampoules (cf. rendu.js), pas le ciel vu par les fenêtres
};

// Dessin de la scène dans le rendu intermédiaire : fait par main.js (dedans, en deux passes : le dehors vu par
// les fenêtres avec sa lumière, puis les pièces avec la leur).
class Dessin extends Pass {
  constructor(fn) { super(); this.fn = fn; this.needsSwap = false; }
  render(renderer, writeBuffer, readBuffer) {
    renderer.setRenderTarget(this.renderToScreen ? null : readBuffer);
    renderer.clear();
    this.fn();
  }
}

export function effets(renderer, scene, camera, dessiner = () => renderer.render(scene, camera)) {
  if (!EFFETS) return { render: () => { renderer.setRenderTarget(null); dessiner(); }, ambiance() {} };
  const rt = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 });
  const composer = new EffectComposer(renderer, rt);
  composer.addPass(new Dessin(dessiner));
  const halo = new UnrealBloomPass(new THREE.Vector2(256, 256), HALO.dedans.force, HALO.dedans.rayon, HALO.dedans.seuil);
  halo.enabled = false;
  // halo calculé en quart de définition : flou de toute façon, et bien moins coûteux
  const setSizeHalo = halo.setSize.bind(halo);
  halo.setSize = (w, h) => setSizeHalo(Math.max(1, w / 2), Math.max(1, h / 2));
  composer.addPass(halo);
  composer.addPass(new OutputPass());

  let ratio = 0, w = 0, h = 0;
  return {
    render() {
      // suit la résolution adaptative (cadence) et le rendu allégé derrière le menu
      const r = renderer.getPixelRatio();
      if (r !== ratio || w !== innerWidth || h !== innerHeight) {
        ratio = r; w = innerWidth; h = innerHeight;
        composer.setPixelRatio(r);
        composer.setSize(w, h);
      }
      composer.render();
    },
    ambiance(dedans) {
      const p = dedans ? HALO.dedans : HALO.dehors;
      halo.enabled = !!p;
      if (p) { halo.threshold = p.seuil; halo.strength = p.force; halo.radius = p.rayon; }
    },
  };
}

// Le ciel est une photo déjà « développée » : comme il passe maintenant par le tone mapping ACES de la fin,
// on lui applique l'inverse exact d'ACES (three.js) pour qu'il garde exactement ses couleurs.
export const ACES_INVERSE = /* glsl */`
  vec3 acesInverse(vec3 c) {
    const mat3 entree = mat3(vec3(0.59719, 0.07600, 0.02840), vec3(0.35458, 0.90834, 0.13383), vec3(0.04823, 0.01566, 0.83777));
    const mat3 sortie = mat3(vec3(1.60475, -0.10208, -0.00327), vec3(-0.53108, 1.10813, -0.07276), vec3(-0.07367, -0.00605, 1.07602));
    vec3 y = clamp(inverse(sortie) * clamp(c, 0.0, 0.98), 0.0, 0.98);
    vec3 a = 1.0 - 0.983729 * y, b = 0.0245786 - 0.432951 * y, k = -(0.000090537 + 0.238081 * y);
    vec3 v = (-b + sqrt(b * b - 4.0 * a * k)) / (2.0 * a);
    return max(inverse(entree) * v, 0.0) * 0.6;
  }
`;
