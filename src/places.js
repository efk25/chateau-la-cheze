// Lieux de la visite (touches 1 à 9, croix de la manette).
// Repère local : x = est, z = sud (mètres depuis le cœur du château).
// "look" = point regardé, en (x, z).
const yawTo = (x, z, [tx, tz]) => Math.atan2(-(tx - x), -(tz - z));

const raw = [
  { name: 'La cour du château', x: 32.4, z: 24.8, look: [7.7, -16.3] },
  { name: "L'allée d'arrivée", x: 62, z: 80, look: [23, 9] },
  { name: 'Le puits', x: 8, z: 73, look: [-0.4, 64.4] },
  { name: 'Le parc, côté ouest', x: -45, z: 30, look: [10, 0] },
  { name: "L'étang", x: 32, z: -70, look: [43, -92] },
  { name: "Vue d'oiseau", x: 75, z: 90, y: 45, look: [20, 8], pitch: -0.42, fly: true },
];

export const PLACES = raw.map((p) => ({ ...p, yaw: yawTo(p.x, p.z, p.look), pitch: p.pitch ?? 0, fly: p.fly ?? false }));
