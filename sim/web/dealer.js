// The robot dealer: a plain figure built from three.js shapes (no outside models or artwork).
// It stands behind the dealer's edge, reaches from the shoe towards each card as it is dealt,
// and shuffles when the cut card has come out (collect the tray, riffle, load the shoe).
// It stays out of what Recognition reads: while cards are dealt its hand moves only between the
// shoe and the middle of the table, clear of every bubble, and it uses none of the bubble colours
// (grey, green, dark red, black).
import * as THREE from "/vendor/three.module.min.js";

const STEEL = new THREE.MeshStandardMaterial({ color: 0x5a78b4, metalness: 0.25, roughness: 0.38 });
const PLATE = new THREE.MeshStandardMaterial({ color: 0x1f3463, metalness: 0.2, roughness: 0.5 });
const JOINT = new THREE.MeshStandardMaterial({ color: 0x7d97cc, metalness: 0.3, roughness: 0.3 });
const GLOW = new THREE.MeshStandardMaterial({ color: 0x5fe3ff, emissive: 0x29c4ff, emissiveIntensity: 1.6 });
const VISOR = new THREE.MeshPhysicalMaterial({ color: 0x08142c, metalness: 0.3, roughness: 0.08, clearcoat: 1 });

const UP = new THREE.Vector3(0, 1, 0);
const UPPER = 38, FORE = 36;           // arm lengths (cm): long enough to reach the shoe's mouth
const v3 = (x, y, z) => new THREE.Vector3(x, y, z);

let robot = null;      // everything the update needs, built once
const deals = [];      // queued deal gestures: { to, start }

function box(w, h, d, mat, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  m.position.set(x, y, z);
  m.castShadow = true;
  return m;
}

function limb(radius, mat) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius * 0.9, 1, 16), mat);
  m.castShadow = true;
  return m;
}

// Stretch a unit-length cylinder from a to b.
function span(mesh, a, b) {
  const d = b.clone().sub(a);
  mesh.position.copy(a).addScaledVector(d, 0.5);
  mesh.scale.set(1, d.length(), 1);
  mesh.quaternion.setFromUnitVectors(UP, d.normalize());
}

// Two-bone arm: put the hand at `target` (pulled in if out of reach), elbow bent down and out.
function poseArm(arm, target) {
  const s = arm.shoulder;
  const dir = target.clone().sub(s);
  const reach = UPPER + FORE - 1;
  const dist = Math.min(dir.length(), reach);
  dir.normalize();
  const hand = s.clone().addScaledVector(dir, dist);
  // law of cosines: distance from the shoulder to the elbow's foot along the arm
  const a = (UPPER * UPPER - FORE * FORE + dist * dist) / (2 * dist);
  const h = Math.sqrt(Math.max(UPPER * UPPER - a * a, 0));
  const pole = v3(arm.side * 0.8, -1, 0.5);
  pole.addScaledVector(dir, -pole.dot(dir)).normalize();
  const elbow = s.clone().addScaledVector(dir, a).addScaledVector(pole, h);
  span(arm.upper, s, elbow);
  span(arm.fore, elbow, hand);
  arm.elbow.position.copy(elbow);
  arm.hand.position.copy(hand);
  arm.hand.lookAt(hand.clone().add(dir));
}

export function buildDealer(world, L, cardSideMat, backMat) {
  const z = (L.world.dealer_edge_z || 4) + 34;   // stands just behind the dealer's ledge
  const g = new THREE.Group();
  g.position.set(0, 0, z);
  // pedestal to the floor, torso, chest light, collar
  const ped = new THREE.Mesh(new THREE.CylinderGeometry(12, 16, 88, 24), PLATE);
  ped.position.y = -46;
  g.add(ped);
  g.add(box(46, 48, 24, STEEL, 0, 22, 0));
  g.add(box(34, 30, 1, PLATE, 0, 20, -12.4));                 // front plate, like a dealer's vest
  g.add(box(26, 1.6, 0.6, GLOW, 0, 38, -12.9));               // chest light strip
  g.add(box(5, 5, 1, GLOW, 0, 27, -13));                      // status light
  const tieL = new THREE.Mesh(new THREE.ConeGeometry(2.6, 6, 4), GLOW);
  tieL.rotation.z = Math.PI / 2; tieL.position.set(-3, 44.5, -12.6); g.add(tieL);
  const tieR = tieL.clone(); tieR.rotation.z = -Math.PI / 2; tieR.position.x = 3; g.add(tieR);
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(4.5, 5.5, 9, 16), JOINT);
  neck.position.y = 50; g.add(neck);
  // head with visor, two eyes and an antenna; it turns towards the hand being played
  const head = new THREE.Group();
  head.position.set(0, 64, 0);
  head.add(box(26, 21, 22, STEEL));
  head.add(box(23, 9, 1, VISOR, 0, 2, -11.2));
  const eyes = [];
  for (const x of [-5.5, 5.5]) {
    const e = new THREE.Mesh(new THREE.SphereGeometry(1.8, 16, 12), GLOW);
    e.position.set(x, 2, -11.9); head.add(e); eyes.push(e);
  }
  head.add(box(12, 1.2, 0.6, GLOW, 0, -5.5, -11.3));          // mouth light
  for (const x of [-13.6, 13.6]) head.add(box(1.6, 8, 8, JOINT, x, 0, 0));   // ear plates
  const ant = limb(0.6, JOINT); ant.scale.y = 9; ant.position.set(0, 15, 0); head.add(ant);
  const tip = new THREE.Mesh(new THREE.SphereGeometry(1.5, 12, 10), GLOW);
  tip.position.set(0, 20, 0); head.add(tip);
  g.add(head);
  world.add(g);
  // a soft light from the players' side, as a studio lights its dealer
  const lamp = new THREE.SpotLight(0xdfe8ff, 9000, 0, Math.PI / 7, 0.7, 2);
  lamp.position.set(0, 120, z - 140);
  lamp.target.position.set(0, 40, z);
  world.add(lamp, lamp.target);

  // arms live in `world` coordinates so a hand can be put at any table position
  const arms = {};
  for (const [name, side] of [["left", -1], ["right", 1]]) {
    const shoulder = v3(side * 28, 42, z - 2);
    const ball = new THREE.Mesh(new THREE.SphereGeometry(7, 20, 14), JOINT);
    ball.position.copy(shoulder); ball.castShadow = true; world.add(ball);
    const upper = limb(3.6, STEEL), fore = limb(3.1, STEEL);
    const elbow = new THREE.Mesh(new THREE.SphereGeometry(4, 16, 12), JOINT);
    const hand = new THREE.Group();
    hand.add(box(7, 3, 9, JOINT));
    hand.add(box(6, 1.4, 1.2, GLOW, 0, 1.6, 4.2));            // knuckle light
    world.add(upper, fore, elbow, hand);
    arms[name] = { side, shoulder, upper, fore, elbow, hand, rest: v3(side * 17, 7, z - 22) };
  }

  // the stack of cards the robot shuffles, and the two halves it riffles
  const total = 13;                         // cm: a full 8-deck stack, as the discard tray draws it
  const deckMats = [cardSideMat, cardSideMat, backMat, cardSideMat, cardSideMat, cardSideMat];
  const [cw, ch] = L.world.card;
  const deck = new THREE.Mesh(new THREE.BoxGeometry(cw, 1, ch * 0.75), deckMats);
  const halfL = deck.clone(), halfR = deck.clone();
  const bridge = new THREE.Mesh(new THREE.BoxGeometry(cw * 2.1, 0.15, ch * 0.75), cardSideMat);
  for (const m of [deck, halfL, halfR, bridge]) { m.castShadow = true; m.visible = false; world.add(m); }

  robot = {
    z, head, eyes, arms, deck, halfL, halfR, bridge, total,
    tray: v3(L.world.discard_tray.centre[0], 3, L.world.discard_tray.centre[1]),
    mouth: v3(L.world.shoe.mouth[0], 9, L.world.shoe.mouth[1] + 4),
    work: v3(0, 6, (L.world.dealer_edge_z || 4) + 4),   // where it holds the cards to shuffle
    blink: 0,
  };
  return robot;
}

// A card has just been dealt to `to` (a position on the table, in world coordinates).
export function dealtTo(to, now) {
  deals.push({ to: to.clone(), start: now });
  if (deals.length > 3) deals.shift();
}

const ease = (t) => t * t * (3 - 2 * t);
const lerp = (a, b, t) => a.clone().lerp(b, ease(Math.min(Math.max(t, 0), 1)));

// The hand's path for one deal: from rest to the shoe's mouth, a short push towards the card
// (never past the dealer's side of the felt), then back to rest.
function dealPose(r, d, now) {
  const t = (now - d.start) / 0.75;
  const rest = r.arms.right.rest;
  if (t >= 1) return null;
  const push = r.mouth.clone().lerp(d.to, 0.3);
  push.y = 7;
  push.z = Math.max(push.z, r.work.z - 14);
  if (t < 0.3) return lerp(rest, r.mouth, t / 0.3);
  if (t < 0.6) return lerp(r.mouth, push, (t - 0.3) / 0.3);
  return lerp(push, rest, (t - 0.6) / 0.4);
}

function showDeck(m, at, height) {
  m.visible = true;
  m.position.copy(at);
  m.scale.y = Math.max(height, 0.05);
  m.position.y = at.y + m.scale.y / 2;
}

function shuffle(r, sh, now) {
  const { arms, work, deck, halfL, halfR, bridge } = r;
  const p = sh.progress;
  const left = arms.left, right = arms.right;
  for (const m of [deck, halfL, halfR, bridge]) m.visible = false;
  if (sh.stage === "collect") {
    // reach for the tray, then bring the stack to the middle
    const t = p / 0.25;
    const from = r.tray.clone(), held = lerp(from, work, (t - 0.35) / 0.65);
    showDeck(deck, held, r.total);
    poseArm(left, t < 0.35 ? lerp(left.rest, from, t / 0.35) : held.clone().add(v3(-7, 3, 0)));
    poseArm(right, t < 0.35 ? lerp(right.rest, work, t / 0.35) : held.clone().add(v3(7, 3, 0)));
  } else if (sh.stage === "riffle") {
    // split the stack, riffle the halves together, square it up; about three riffles
    const t = (p - 0.25) / 0.6, k = (t * 3) % 1;
    const apart = k < 0.5 ? ease(k / 0.5) : 1 - ease((k - 0.5) / 0.5);
    const gap = 6 + apart * 6, lift = Math.sin(k * Math.PI) * 4;
    const cL = work.clone().add(v3(-gap, 0, 0)), cR = work.clone().add(v3(gap, 0, 0));
    showDeck(halfL, cL, r.total / 2);
    showDeck(halfR, cR, r.total / 2);
    halfL.rotation.z = -lift * 0.04; halfR.rotation.z = lift * 0.04;
    if (k > 0.35 && k < 0.65) {               // cards falling together between the halves
      bridge.visible = true;
      bridge.position.copy(work).add(v3(0, r.total / 2 + 1 + lift * 0.3, 0));
      bridge.rotation.z = 0;
    }
    poseArm(left, cL.clone().add(v3(-5, r.total / 2 + 2 + lift, 0)));
    poseArm(right, cR.clone().add(v3(5, r.total / 2 + 2 + lift, 0)));
  } else {
    // load the shuffled stack into the shoe; the shoe fills as this stage runs
    const t = (p - 0.85) / 0.15;
    const at = lerp(work, r.mouth, t);
    if (t < 0.9) showDeck(deck, at, r.total * (1 - t));
    poseArm(left, at.clone().add(v3(-7, 3, 0)));
    poseArm(right, at.clone().add(v3(7, 3, 0)));
  }
}

// Called every frame with the table state and the time in seconds.
export function updateDealer(S, now) {
  const r = robot;
  if (!r) return;
  // idle: a slow breathing bob and blinking eyes; the head turns to the hand being played
  r.head.position.y = 64 + Math.sin(now * 1.3) * 0.4;
  const blink = (now % 4.2) < 0.12;
  for (const e of r.eyes) e.scale.y = blink ? 0.15 : 1;
  let look = 0;
  if (S && S.active) look = (S.active[0] - 4) * -0.09;
  r.head.rotation.y += (look - r.head.rotation.y) * 0.08;

  if (S && S.shuffle) {
    deals.length = 0;
    shuffle(r, S.shuffle, now);
    return;
  }
  for (const m of [r.deck, r.halfL, r.halfR, r.bridge]) m.visible = false;
  while (deals.length && now - deals[0].start > 0.75) deals.shift();
  const d = deals[0];
  poseArm(r.arms.right, (d && dealPose(r, d, now)) || r.arms.right.rest);
  // the left hand rests, or points at the shoe's mouth while the right one deals
  const left = r.arms.left.rest.clone();
  left.y += Math.sin(now * 1.3 + 1) * 0.3;
  poseArm(r.arms.left, left);
}

// While the robot shuffles, how full the shoe looks (0-1), or null when not shuffling.
export function shoeFill(S) {
  if (!S || !S.shuffle) return null;
  return S.shuffle.stage === "load" ? Math.min(Math.max((S.shuffle.progress - 0.85) / 0.15, 0), 1) : 0;
}
