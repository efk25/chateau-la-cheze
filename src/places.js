// Lieux de la visite (touches 1 à 9 puis 0 pour les dix premiers, croix de la manette).
// Repère local : x = est, z = sud (mètres depuis le cœur du château).
// "look" = point regardé, en (x, z).
const yawTo = (x, z, [tx, tz]) => Math.atan2(-(tx - x), -(tz - z));

const raw = [
  { name: 'La cour du château', x: 32.4, z: 24.8, look: [7.7, -16.3] },
  { name: "L'allée d'arrivée", x: 62, z: 80, look: [23, 9] },
  { name: 'Le colombier', x: 14.8, z: 51.8, look: [16.5, 35.6] },
  { name: 'Dans le colombier', interieur: 'colombier' },
  { name: 'La façade sur le parc', x: -7.7, z: -42.0, look: [7.2, -17.2] },
  { name: "Le hall d'entrée", interieur: 'logis', arrivee: 'hall' },
  { name: 'La salle de billard', interieur: 'logis', arrivee: 'billard' },
  { name: 'Le salon (1er étage)', interieur: 'etage', arrivee: 'salon' },
  { name: 'Le parc, côté ouest', x: -45, z: 30, look: [10, 0] },
  { name: "L'étang", x: 32, z: -70, look: [43, -92] },
  { name: "Vue d'oiseau", x: 75, z: 90, y: 45, look: [20, 8], pitch: -0.42, fly: true },
];

// Les lieux « interieur » prennent leur point d'arrivée dans public/assets/data/interieurs.json
export const PLACES = raw.map((p) => (p.interieur ? { pitch: 0, fly: false, ...p }
  : { ...p, yaw: yawTo(p.x, p.z, p.look), pitch: p.pitch ?? 0, fly: p.fly ?? false }));
