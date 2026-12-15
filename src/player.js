import * as THREE from 'three';

// Déplacement à la première personne : clavier (ZQSD/WASD par touche physique, flèches),
// souris (pointer lock) et manette (API Gamepad, disposition standard).
export class Player {
  constructor(camera, dom, world) {
    this.camera = camera;
    this.dom = dom;
    this.world = world; // { groundAt(x,z,yHint), collide(pos, radius), bounds }
    this.pos = new THREE.Vector3();
    this.yaw = 0;
    this.pitch = 0;
    this.vy = 0;
    this.eye = 1.65;
    this.radius = 0.35;
    this.fly = false;
    this.keys = new Set();
    this.enabled = false;
    this.lookOnly = false; // dialogue en cours : on regarde autour sans marcher
    this.onGround = true;
    this.gpPrev = {};
    this.events = new EventTarget();
    this.mouseSens = 0.0022;

    addEventListener('keydown', (e) => {
      if (!this.enabled) return;
      this.keys.add(e.code);
      if (e.code === 'KeyV') this.toggleFly();
      if ((e.code === 'KeyE' && !this.fly) || e.code === 'Enter') this.emit('interact');
      if (e.code === 'Space') { this.jump(); e.preventDefault(); }
      if (/^Digit[0-9]$/.test(e.code)) this.emit('place', (Number(e.code.slice(5)) + 9) % 10);
    });
    addEventListener('keyup', (e) => this.keys.delete(e.code));
    addEventListener('blur', () => this.keys.clear());
    addEventListener('mousemove', (e) => {
      if (!this.enabled && !this.lookOnly) return;
      // souris verrouillée, ou glisser sur la scène avec le bouton enfoncé (souris libre, écran tactile)
      if (document.pointerLockElement === this.dom || (this.lookOnly && e.buttons & 1 && e.target === this.dom))
        this.look(-e.movementX * this.mouseSens, -e.movementY * this.mouseSens);
    });
    this.dom.addEventListener('mousedown', () => { if (this.lookOnly) this.dom.style.cursor = 'grabbing'; });
    addEventListener('mouseup', () => { this.dom.style.cursor = this.lookOnly ? 'grab' : ''; });
    let tp = null; // glisser du doigt pendant un dialogue
    this.dom.addEventListener('touchstart', (e) => { tp = e.touches[0]; }, { passive: true });
    this.dom.addEventListener('touchmove', (e) => {
      const t = e.touches[0];
      if (this.lookOnly && tp) this.look(-(t.clientX - tp.clientX) * 0.005, -(t.clientY - tp.clientY) * 0.005);
      tp = t;
    }, { passive: true });
  }

  emit(type, detail) { this.events.dispatchEvent(new CustomEvent(type, { detail })); }

  look(dyaw, dpitch) {
    this.yaw += dyaw;
    this.pitch = THREE.MathUtils.clamp(this.pitch + dpitch, -1.45, 1.45);
  }

  toggleFly() {
    if (this.world.interior) return; // pas de vue d'oiseau à l'intérieur
    this.fly = !this.fly;
    if (this.fly) this.pos.y += 25; else this.vy = 0;
    this.emit('mode', this.fly);
  }

  jump() { if (!this.fly && this.onGround) { this.vy = 4.2; this.onGround = false; } }

  teleport({ x, z, yaw = 0, pitch = 0, y }) {
    this.pos.set(x, y ?? this.world.groundAt(x, z, 1e4), z);
    this.yaw = yaw; this.pitch = pitch; this.vy = 0;
  }

  lookPad(dt) { // stick droit seul (dialogue en cours)
    const gp = [...(navigator.getGamepads?.() ?? [])].find((g) => g && g.connected);
    if (!gp) return;
    const dz = (v) => (Math.abs(v) < 0.15 ? 0 : (v - Math.sign(v) * 0.15) / 0.85);
    const rx = dz(gp.axes[2] ?? 0), ry = dz(gp.axes[3] ?? 0);
    this.look(-rx * 2.4 * dt * Math.abs(rx) ** 0.5, -ry * 1.8 * dt * Math.abs(ry) ** 0.5);
  }

  readGamepad(dt, move) {
    const gp = [...(navigator.getGamepads?.() ?? [])].find((g) => g && g.connected);
    if (!gp) return { run: false };
    const dz = (v) => (Math.abs(v) < 0.15 ? 0 : (v - Math.sign(v) * 0.15) / 0.85);
    const [lx, ly, rx, ry] = [dz(gp.axes[0] ?? 0), dz(gp.axes[1] ?? 0), dz(gp.axes[2] ?? 0), dz(gp.axes[3] ?? 0)];
    move.x += lx; move.y += -ly;
    this.look(-rx * 2.4 * dt * Math.abs(rx) ** 0.5, -ry * 1.8 * dt * Math.abs(ry) ** 0.5);
    const pressed = (i) => !!gp.buttons[i]?.pressed;
    const edge = (i) => { const p = pressed(i), was = this.gpPrev[i]; this.gpPrev[i] = p; return p && !was; };
    if (edge(3)) this.toggleFly();          // Y
    if (edge(0)) this.jump();               // A
    if (edge(2)) this.emit('interact');     // X : entrer / sortir
    if (edge(15)) this.emit('nextPlace', 1); // croix →
    if (edge(14)) this.emit('nextPlace', -1); // croix ←
    if (edge(9)) this.emit('menu');         // Start
    if (this.fly) {                          // monter / descendre en vol : gâchettes
      this.pos.y += ((gp.buttons[7]?.value ?? 0) - (gp.buttons[6]?.value ?? 0)) * 12 * dt;
    }
    return { run: pressed(5) || (!this.fly && (gp.buttons[7]?.value ?? 0) > 0.3) || pressed(10) };
  }

  update(dt) {
    if (!this.enabled) {
      if (this.lookOnly) this.lookPad(dt);
      this.applyCamera();
      return;
    }
    const move = new THREE.Vector2();
    const k = this.keys;
    if (k.has('KeyW') || k.has('ArrowUp')) move.y += 1;
    if (k.has('KeyS') || k.has('ArrowDown')) move.y -= 1;
    if (k.has('KeyA')) move.x -= 1;
    if (k.has('KeyD')) move.x += 1;
    if (k.has('ArrowLeft')) this.yaw += 1.8 * dt;
    if (k.has('ArrowRight')) this.yaw -= 1.8 * dt;
    const gp = this.readGamepad(dt, move);
    const run = k.has('ShiftLeft') || k.has('ShiftRight') || gp.run;
    if (move.lengthSq() > 1) move.normalize();

    const speed = this.fly ? (run ? 45 : 18) : run ? 7 : 2.8;
    const sin = Math.sin(this.yaw), cos = Math.cos(this.yaw);
    const dx = (move.x * cos - move.y * sin) * speed * dt;
    const dz = (-move.x * sin - move.y * cos) * speed * dt;

    if (this.fly) {
      if (k.has('KeyE') || k.has('PageUp')) this.pos.y += 12 * dt;
      if (k.has('KeyQ') || k.has('PageDown')) this.pos.y -= 12 * dt;
      this.pos.x += dx; this.pos.z += dz;
      const g = this.world.groundAt(this.pos.x, this.pos.z, this.pos.y + 50);
      this.pos.y = Math.max(this.pos.y, g + 2);
    } else {
      // pas en deux temps (x puis z) pour glisser le long des murs
      const tryMove = (nx, nz) => {
        const p = { x: nx, z: nz, y: this.pos.y };
        const res = this.world.collide(p, this.radius);
        // marche maximale franchissable : 0,45 m
        const g = this.world.groundAt(res.x, res.z, this.pos.y + 0.45);
        if (g - this.pos.y > 0.45) return;
        this.pos.x = res.x; this.pos.z = res.z;
      };
      tryMove(this.pos.x + dx, this.pos.z);
      tryMove(this.pos.x, this.pos.z + dz);

      const g = this.world.groundAt(this.pos.x, this.pos.z, this.pos.y + 0.45);
      this.vy -= 12 * dt;
      this.pos.y += this.vy * dt;
      if (this.pos.y <= g) { this.pos.y = THREE.MathUtils.lerp(this.pos.y, g, 1); this.vy = 0; this.onGround = true; }
      else if (this.pos.y - g < 0.05) this.onGround = true;
      else this.onGround = false;
      // descente des pentes : coller au sol si l'écart est faible
      if (this.onGround === false && this.vy <= 0 && this.pos.y - g < 0.5) { this.pos.y = g; this.vy = 0; this.onGround = true; }
    }
    const b = this.world.bounds;
    this.pos.x = THREE.MathUtils.clamp(this.pos.x, -b, b);
    this.pos.z = THREE.MathUtils.clamp(this.pos.z, -b, b);
    this.applyCamera();
  }

  applyCamera() {
    this.camera.position.set(this.pos.x, this.pos.y + (this.fly ? 0 : this.eye), this.pos.z);
    this.camera.rotation.set(this.pitch, this.yaw, 0, 'YXZ');
  }
}
