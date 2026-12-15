import * as THREE from 'three';

// Membres de la famille : figurines « maquette » posées dans la visite, avec qui on peut parler.
// Tout le contenu (apparence, position, textes, étapes de la visite guidée) vient de public/famille.json.

const mat = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.85, metalness: 0, ...extra });
const mesh = (geo, material, x = 0, y = 0, z = 0) => {
  const m = new THREE.Mesh(geo, material);
  m.position.set(x, y, z);
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
};

// Haut à rayures horizontales (texture dessinée à la volée)
function stripes(colors) {
  const c = document.createElement('canvas');
  c.width = 4; c.height = 16 * colors.length;
  const g = c.getContext('2d');
  colors.forEach((col, i) => { g.fillStyle = col; g.fillRect(0, i * 16, 4, 16); });
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(1, 3);
  t.magFilter = THREE.NearestFilter;
  return t;
}

// Personnage debout, pieds à l'origine, regard vers +z. Proportions d'une figurine de maquette.
export function makePerson(a) {
  const k = (a.taille ?? 1.65) / 1.65;
  const root = new THREE.Group();
  const body = new THREE.Group();
  body.scale.setScalar(k);
  root.add(body);
  const peau = mat(a.peau ?? '#f0c9b0'), gilet = mat(a.gilet ?? '#334', { side: THREE.DoubleSide });
  const pantalon = mat(a.pantalon ?? '#333'), chaussures = mat(a.chaussures ?? '#432', { roughness: 0.5 });

  const V = (r, y) => new THREE.Vector2(r, y);
  for (const s of [-1, 1]) {
    const shoe = mesh(new THREE.CapsuleGeometry(0.052, 0.13, 4, 10), chaussures, s * 0.085, 0.048, 0.035);
    shoe.rotation.x = Math.PI / 2;
    shoe.scale.set(1.1, 1, 0.85);
    body.add(shoe);
    const jambe = mesh(new THREE.LatheGeometry([V(0.062, 0.07), V(0.07, 0.3), V(0.08, 0.6), V(0.095, 0.86), V(0.0, 0.9)], 16), pantalon, s * 0.085, 0, 0);
    body.add(jambe);
  }
  // buste galbé (haut rayé), aplati d'avant en arrière
  const haut = mat('#fff', { map: stripes(a.haut ?? ['#ddd']) });
  const buste = [V(0.0, 0.8), V(0.17, 0.82), V(0.165, 0.95), V(0.15, 1.04), V(0.165, 1.18), V(0.168, 1.3), V(0.15, 1.4), V(0.09, 1.46), V(0.05, 1.49)];
  const torse = mesh(new THREE.LatheGeometry(buste, 28), haut);
  torse.scale.z = 0.74;
  body.add(torse);
  // gilet long, ouvert devant (laisse voir le haut rayé)
  const giletPts = [V(0.188, 0.76), V(0.186, 0.95), V(0.172, 1.06), V(0.184, 1.2), V(0.186, 1.32), V(0.168, 1.41), V(0.11, 1.47), V(0.062, 1.5)];
  const g = mesh(new THREE.LatheGeometry(giletPts, 28, 0.42, Math.PI * 2 - 0.84), gilet);
  g.scale.z = 0.76;
  body.add(g);
  for (const s of [-1, 1]) {
    const bras = new THREE.Group();
    bras.position.set(s * 0.2, 1.41, -0.01);
    const haut_ = mesh(new THREE.CapsuleGeometry(0.052, 0.24, 4, 12), gilet, 0, -0.15, 0);
    const avant = new THREE.Group();
    avant.position.set(0, -0.3, 0);
    avant.rotation.x = -0.18;
    avant.add(mesh(new THREE.CapsuleGeometry(0.046, 0.2, 4, 12), gilet, 0, -0.12, 0), mesh(new THREE.SphereGeometry(0.042, 12, 10), peau, 0, -0.27, 0.0));
    bras.add(haut_, avant);
    bras.rotation.z = s * 0.07;
    body.add(bras);
    if (s > 0) root.userData.brasDroit = bras; // pour le signe de la main
  }
  // tête
  const tete = new THREE.Group();
  tete.position.set(0, 1.47, 0);
  body.add(tete);
  root.userData.tete = tete;
  tete.add(mesh(new THREE.CylinderGeometry(0.045, 0.05, 0.09, 12), peau, 0, 0.02, 0));
  const visage = mesh(new THREE.SphereGeometry(0.1, 24, 18), peau, 0, 0.13, 0.005);
  visage.scale.set(0.92, 1.1, 1);
  tete.add(visage);
  // cheveux courts (carré court) : calotte + côtés et arrière, visage dégagé
  const cheveux = mat(a.cheveux ?? '#654', { roughness: 0.95 });
  const calotte = mesh(new THREE.SphereGeometry(0.114, 24, 14, 0, Math.PI * 2, 0, Math.PI * 0.4), cheveux, 0, 0.15, -0.008);
  calotte.scale.set(1.0, 1.08, 1.06);
  const tour = mesh(new THREE.SphereGeometry(0.118, 24, 14, Math.PI * 0.82, Math.PI * 1.36, Math.PI * 0.3, Math.PI * 0.36), cheveux, 0, 0.14, -0.012);
  tour.scale.set(1.06, 1.12, 1.08);
  cheveux.side = THREE.DoubleSide;
  tete.add(calotte, tour);
  if (a.lunettes) {
    const m = mat('#8a7458', { roughness: 0.4, metalness: 0.3 });
    for (const s of [-1, 1]) {
      const v = mesh(new THREE.TorusGeometry(0.026, 0.004, 6, 18), m, s * 0.036, 0.135, 0.092);
      tete.add(v);
      const branche = mesh(new THREE.BoxGeometry(0.004, 0.004, 0.09), m, s * 0.088, 0.14, 0.05);
      branche.rotation.y = s * 0.12;
      tete.add(branche);
    }
    tete.add(mesh(new THREE.BoxGeometry(0.02, 0.004, 0.004), m, 0, 0.14, 0.096));
  }
  if (a.collier) {
    const c = mesh(new THREE.TorusGeometry(0.055, 0.003, 6, 24), mat('#c9a44c', { roughness: 0.3, metalness: 0.6 }), 0, 1.44, 0.03);
    c.rotation.x = Math.PI / 2 + 0.6;
    body.add(c);
  }
  return root;
}

// Chien assis (berger), pattes à l'origine, regard vers +z
export function makeDog(a) {
  const root = new THREE.Group();
  const pel = mat(a.pelage ?? '#b8844a'), masque = mat(a.masque ?? '#2a1d15'), clair = mat(new THREE.Color(a.pelage ?? '#b8844a').lerp(new THREE.Color('#f3e2c4'), 0.45));
  const cuisses = mesh(new THREE.SphereGeometry(0.15, 18, 12), pel, 0, 0.13, -0.1);
  cuisses.scale.set(1.25, 0.85, 1.35);
  root.add(cuisses);
  const torse = mesh(new THREE.CapsuleGeometry(0.11, 0.24, 6, 14), pel, 0, 0.34, 0.0);
  torse.rotation.x = -0.45;
  root.add(torse);
  const poitrail = mesh(new THREE.SphereGeometry(0.085, 14, 10), clair, 0, 0.42, 0.085);
  poitrail.scale.set(0.9, 1.25, 0.6);
  root.add(poitrail);
  for (const s of [-1, 1]) {
    root.add(mesh(new THREE.CylinderGeometry(0.028, 0.026, 0.36, 10), pel, s * 0.06, 0.18, 0.1));
    root.add(mesh(new THREE.SphereGeometry(0.034, 10, 8), clair, s * 0.06, 0.02, 0.12));
    const patteArr = mesh(new THREE.CapsuleGeometry(0.035, 0.12, 4, 8), pel, s * 0.12, 0.035, 0.0);
    patteArr.rotation.x = Math.PI / 2;
    root.add(patteArr);
  }
  const tete = new THREE.Group();
  tete.position.set(0, 0.58, 0.1);
  tete.scale.setScalar(1.25);
  root.add(tete);
  root.userData.tete = tete;
  const crane = mesh(new THREE.SphereGeometry(0.08, 18, 14), pel, 0, 0.03, 0);
  crane.scale.set(1, 0.95, 1.05);
  const museau = mesh(new THREE.CylinderGeometry(0.026, 0.05, 0.16, 12), masque, 0, -0.005, 0.11);
  museau.rotation.x = Math.PI / 2;
  const masqueYeux = mesh(new THREE.SphereGeometry(0.062, 14, 10), masque, 0, 0.02, 0.04);
  masqueYeux.scale.set(1, 0.8, 1);
  tete.add(crane, museau, masqueYeux, mesh(new THREE.SphereGeometry(0.02, 8, 6), mat('#111', { roughness: 0.3 }), 0, 0.0, 0.19));
  for (const s of [-1, 1]) {
    const oreille = mesh(new THREE.ConeGeometry(0.04, 0.13, 4), masque, s * 0.05, 0.14, -0.01);
    oreille.rotation.z = -s * 0.3;
    oreille.scale.z = 0.45;
    tete.add(oreille);
  }
  const collier = mesh(new THREE.TorusGeometry(0.075, 0.012, 6, 18), mat(a.collier ?? '#933'), 0, 0.5, 0.06);
  collier.rotation.x = Math.PI / 2 - 0.4;
  root.add(collier);
  // queue posée au sol, qui remue
  const queue = new THREE.Group();
  queue.position.set(0, 0.04, -0.22);
  const courbe = new THREE.CatmullRomCurve3([new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.08, -0.02, -0.12), new THREE.Vector3(0.2, -0.02, -0.16), new THREE.Vector3(0.3, -0.01, -0.1)]);
  queue.add(mesh(new THREE.TubeGeometry(courbe, 12, 0.025, 8), pel));
  root.add(queue);
  root.userData.queue = queue;
  return root;
}

// Le personnage et ses chiens forment un groupe que la visite guidée peut déplacer
function makeGroup(p) {
  const g = new THREE.Group();
  const perso = makePerson(p.apparence ?? {});
  g.add(perso);
  const chiens = (p.chiens ?? []).map((c, i) => {
    const d = makeDog(c);
    const s = i % 2 ? 1 : -1;
    d.position.set(s * 0.5, 0, 0.32);
    d.rotation.y = s * 0.35;
    g.add(d);
    return d;
  });
  return { g, perso, chiens };
}

export async function setupFamille(ctx) {
  const { scene, world, player, camera, asset } = ctx;
  let data;
  try { data = await (await fetch(asset('/famille.json'))).json(); } catch { return null; }
  const $ = (id) => document.getElementById(id);
  const box = $('dialogue'), qui = box.querySelector('.qui'), texte = box.querySelector('.texte'), choix = box.querySelector('.choix'), etape = box.querySelector('.etape');

  const gens = (data.personnages ?? []).map((p) => {
    const o = makeGroup(p);
    o.p = p;
    o.home = () => {
      const { x, z, regard = 0 } = p.position;
      o.g.position.set(x, world.groundAt(x, z), z);
      o.g.rotation.y = regard;
      o.perso.rotation.y = 0;
      o.inside = null;
    };
    o.home();
    scene.add(o.g);
    // on ne traverse pas le personnage (dans la cour)
    const { x, z } = p.position;
    world.insert({ type: 'c', x, z, r: 0.7 }, x - 1, z - 1, x + 1, z + 1);
    return o;
  });

  // ---------- Dialogue ----------
  let open = null, ignoreUntil = 0, gpPrev = null, t = 0, wave = 0;
  const say = (o, text, buttons, step = '') => {
    qui.textContent = o.p.nom;
    texte.textContent = text;
    etape.textContent = step;
    choix.replaceChildren(...buttons.map(([label, fn]) => {
      const b = document.createElement('button');
      b.textContent = label;
      b.onclick = () => fn();
      return b;
    }));
    box.classList.remove('hidden');
    choix.firstChild?.focus({ focusVisible: true });
  };
  const close = () => {
    box.classList.add('hidden');
    open = null;
    player.gpPrev[0] = player.gpPrev[2] = true; // le bouton qui ferme ne fait pas sauter
    player.enabled = true;
    if (!navigator.getGamepads?.()?.some((g) => g)) player.dom.requestPointerLock?.();
  };
  const begin = (o) => {
    open = o;
    gpPrev = null;
    ignoreUntil = performance.now() + 250; // la touche qui ouvre ne valide pas aussi
    player.enabled = false;
    document.exitPointerLock?.(); // la souris peut cliquer les réponses
  };

  // ---------- Visite guidée ----------
  const faceCam = (o) => { o.g.rotation.y = Math.atan2(camera.position.x - o.g.position.x, camera.position.z - o.g.position.z); o.perso.rotation.y = 0; };
  const placeInView = (o, st) => { // le guide se place dans le champ, un peu de côté
    const { devant = 3.0, cote = 1.0 } = st.guide ?? {};
    const yaw = player.yaw, fx = -Math.sin(yaw), fz = -Math.cos(yaw), rx = Math.cos(yaw), rz = -Math.sin(yaw);
    const x = player.pos.x + fx * devant + rx * cote, z = player.pos.z + fz * devant + rz * cote;
    o.g.position.set(x, world.groundAt(x, z, player.pos.y + 1), z);
    faceCam(o);
  };
  const stop = (o, i) => {
    const st = o.p.visite[i], last = i === o.p.visite.length - 1, d = o.p.dialogue;
    ctx.fade(() => {
      if (st.vue) ctx.goVue(...st.vue.split(':'));
      else ctx.goPlace(st.lieu);
      player.pitch = 0;
      player.applyCamera();
      placeInView(o, st);
    });
    setTimeout(() => say(o, st.texte, [
      [last ? d.fin_bouton ?? 'Terminer' : d.suivant, () => (last ? finish(o, d.fin) : stop(o, i + 1))],
      [d.arreter, () => finish(o, d.arret)],
    ], `${i + 1} / ${o.p.visite.length}`), 380);
  };
  const finish = (o, text) => {
    box.classList.add('hidden');
    ctx.fade(() => {
      o.home();
      const yaw = o.g.rotation.y, d = 2.6;
      const x = o.g.position.x + Math.sin(yaw) * d, z = o.g.position.z + Math.cos(yaw) * d;
      ctx.goOutside({ x, z, yaw });
    });
    setTimeout(() => say(o, text, [['OK', close]]), 380);
  };
  const talk = (o) => {
    begin(o);
    wave = 1.6;
    const d = o.p.dialogue;
    say(o, d.bonjour, [
      [d.oui, () => (o.p.visite?.length ? stop(o, 0) : close())],
      [d.non, () => say(o, d.plus_tard, [['OK', close]])],
    ]);
  };

  // déplacement au clavier et à la manette entre les réponses
  const move = (dir) => {
    const bs = [...choix.children], i = bs.indexOf(document.activeElement);
    bs[(i + dir + bs.length) % bs.length]?.focus({ focusVisible: true });
  };
  const cancel = () => choix.lastChild?.click(); // Échap / B = dernière réponse (non, arrêter, OK)
  addEventListener('keydown', (e) => {
    if (!open || box.classList.contains('hidden') || performance.now() < ignoreUntil) return;
    if (['ArrowLeft', 'ArrowUp'].includes(e.code)) { e.preventDefault(); move(-1); }
    else if (['ArrowRight', 'ArrowDown', 'Tab'].includes(e.code)) { e.preventDefault(); move(1); }
    else if (e.code === 'Escape') cancel();
    else if (['KeyE', 'Space', 'Enter', 'NumpadEnter'].includes(e.code)) {
      e.preventDefault();
      (choix.contains(document.activeElement) ? document.activeElement : choix.firstChild)?.click();
    }
  });

  return {
    // interaction proposée quand on est près d'un personnage (même système que les portes)
    near() {
      if (player.fly || world.interior) return null;
      for (const o of gens) {
        if (o.inside) continue;
        if (Math.hypot(player.pos.x - o.g.position.x, player.pos.z - o.g.position.z) < 2.4)
          return { label: `E : parler à ${o.p.nom}`, go: () => talk(o), direct: true };
      }
      return null;
    },
    busy: () => !!open,
    update(dt) {
      t += dt;
      for (const o of gens) {
        const dx = camera.position.x - o.g.position.x, dz = camera.position.z - o.g.position.z, dist = Math.hypot(dx, dz);
        // le personnage se tourne vers le visiteur quand il approche, les chiens le regardent
        const want = dist < 8 ? Math.atan2(dx, dz) - o.g.rotation.y : 0;
        let diff = ((want - o.perso.rotation.y + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI;
        o.perso.rotation.y += diff * Math.min(1, dt * 3);
        for (const [i, c] of o.chiens.entries()) {
          c.userData.queue.rotation.y = Math.sin(t * (dist < 5 ? 9 : 2.5) + i * 2) * (dist < 5 ? 0.45 : 0.15);
          const h = dist < 8 ? Math.atan2(dx, dz) - o.g.rotation.y - c.rotation.y : 0;
          c.userData.tete.rotation.y += (THREE.MathUtils.clamp(h, -0.9, 0.9) - c.userData.tete.rotation.y) * Math.min(1, dt * 4);
        }
        // signe de la main en disant bonjour
        const bras = o.perso.userData.brasDroit;
        if (wave > 0) {
          wave -= dt;
          bras.rotation.z = 2.7 + Math.sin(t * 10) * 0.25;
          if (wave <= 0) bras.rotation.z = 0.07;
        }
      }
      // manette dans le dialogue
      const gp = [...(navigator.getGamepads?.() ?? [])].find((g) => g && g.connected);
      if (!open || !gp || box.classList.contains('hidden')) return;
      const pr = gp.buttons.map((b) => b.pressed);
      if (!gpPrev) { gpPrev = pr; return; }
      const edge = (i) => pr[i] && !gpPrev[i];
      if (edge(14) || edge(12)) move(-1);
      if (edge(15) || edge(13)) move(1);
      if (edge(0) || edge(2)) (choix.contains(document.activeElement) ? document.activeElement : choix.firstChild)?.click();
      else if (edge(1)) cancel();
      gpPrev = pr;
    },
  };
}
