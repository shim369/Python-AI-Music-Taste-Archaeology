"use client";

// The jukebox: a rack of month records. Clicking one (or choosing it in the list) lifts
// it on the gantry, turns it to face you, then lays it on the player.

import { Canvas, type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useMemo, useRef } from "react";
import * as THREE from "three";

import { approach, PLATTER, poseFor, rackX, type Stage } from "@/lib/jukebox";

const INK = "#1d1b19";
const PAPER = "#f2ede3";
const RADIUS = 1.35;

export interface JukeboxRecord {
  key: string;
  label: string; // label colour
}

export interface JukeboxState {
  chosen: number; // slot in the rack, -1 for none
  stage: Stage;
  instant: boolean; // reduced motion: jump to the target pose
}

function Record({
  slot,
  slots,
  color,
  state,
  onPick,
}: {
  slot: number;
  slots: number;
  color: string;
  state: RefObject<JukeboxState>;
  onPick: (slot: number) => void;
}) {
  const group = useRef<THREE.Group>(null);
  const pose = useRef(poseFor(slot, slots, false, "rack"));
  const spin = useRef<THREE.Group>(null);

  useFrame((_, dt) => {
    const s = state.current;
    const target = poseFor(slot, slots, s.chosen === slot, s.stage);
    const p = pose.current;
    const step = (a: number, b: number) => (s.instant ? b : approach(a, b, Math.min(dt, 0.1)));
    p.x = step(p.x, target.x);
    p.y = step(p.y, target.y);
    p.z = step(p.z, target.z);
    p.face = step(p.face, target.face);
    const g = group.current;
    if (!g) return;
    g.position.set(p.x, p.y, p.z);
    // face 0: disc axis along x (standing sideways); 1: axis towards the viewer (+z);
    // 2: axis up (lying on the player).
    const toViewer = Math.min(1, p.face);
    const toFlat = Math.max(0, p.face - 1);
    g.rotation.set(0, 0, 0);
    g.rotateY((-Math.PI / 2) * (1 - toViewer));
    g.rotateX((-Math.PI / 2) * toFlat);
    if (spin.current && s.chosen === slot && s.stage === "playing" && !s.instant) spin.current.rotation.z -= dt * 1.2;
  });

  function pick(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation();
    onPick(slot);
  }

  return (
    <group ref={group} onClick={pick} onPointerOver={() => (document.body.style.cursor = "pointer")} onPointerOut={() => (document.body.style.cursor = "")}>
      {/* The disc is modelled in the x/y plane, axis along +z. */}
      <group ref={spin}>
        <mesh rotation-x={Math.PI / 2}>
          <cylinderGeometry args={[RADIUS, RADIUS, 0.05, 72]} />
          <meshStandardMaterial color="#181716" roughness={0.45} metalness={0.1} />
        </mesh>
        {[0.55, 0.68, 0.81, 0.92].map((r) => (
          <mesh key={r} position-z={0.027}>
            <ringGeometry args={[RADIUS * r - 0.008, RADIUS * r + 0.008, 72]} />
            <meshBasicMaterial color="#3a3734" />
          </mesh>
        ))}
        {[1, -1].map((side) => (
          <mesh key={side} position-z={side * 0.028} rotation-y={side < 0 ? Math.PI : 0}>
            <circleGeometry args={[RADIUS * 0.34, 48]} />
            <meshBasicMaterial color={color} />
          </mesh>
        ))}
        <mesh position={[0, RADIUS * 0.14, 0.029]}>
          <planeGeometry args={[RADIUS * 0.4, 0.05]} />
          <meshBasicMaterial color={INK} transparent opacity={0.2} />
        </mesh>
        <mesh position-z={0.03}>
          <circleGeometry args={[0.04, 16]} />
          <meshBasicMaterial color={PAPER} />
        </mesh>
      </group>
    </group>
  );
}

function Gantry({ slots, state }: { slots: number; state: RefObject<JukeboxState> }) {
  const head = useRef<THREE.Group>(null);
  const x = useRef(rackX(0, slots));
  useFrame((_, dt) => {
    const s = state.current;
    const target = s.chosen >= 0 ? rackX(s.chosen, slots) + 0.4 : rackX(0, slots);
    x.current = s.instant ? target : approach(x.current, target, Math.min(dt, 0.1), 4);
    if (head.current) {
      head.current.position.x = x.current;
      head.current.visible = s.chosen >= 0 && s.stage === "lifted";
    }
  });
  const width = slots * 0.95 + 1.2;
  return (
    <group>
      <mesh position={[-1.2, 6.05, 0.6]}>
        <boxGeometry args={[width, 0.12, 0.12]} />
        <meshStandardMaterial color="#a59d90" metalness={0.4} roughness={0.4} />
      </mesh>
      <group ref={head} position={[0, 5.8, 0.6]}>
        <mesh>
          <boxGeometry args={[0.5, 0.4, 0.5]} />
          <meshStandardMaterial color={INK} />
        </mesh>
        <mesh position={[0, -0.25, 0.6]}>
          <boxGeometry args={[0.04, 0.6, 0.04]} />
          <meshStandardMaterial color={INK} />
        </mesh>
      </group>
    </group>
  );
}

function Furniture({ slots }: { slots: number }) {
  const rackWidth = slots * 0.95 + 1;
  const rackEdges = useMemo(() => new THREE.EdgesGeometry(new THREE.BoxGeometry(rackWidth, 0.3, 3.4)), [rackWidth]);
  const deckEdges = useMemo(() => new THREE.EdgesGeometry(new THREE.BoxGeometry(3.6, 0.3, 3.6)), []);
  return (
    <>
      <mesh position={[-1.2, 0.15, 0]}>
        <boxGeometry args={[rackWidth, 0.3, 3.4]} />
        <meshStandardMaterial color="#d6ccba" roughness={0.9} />
      </mesh>
      <lineSegments geometry={rackEdges} position={[-1.2, 0.15, 0]}>
        <lineBasicMaterial color={INK} />
      </lineSegments>
      <mesh position={[PLATTER.x, 0.15, PLATTER.z]}>
        <boxGeometry args={[3.6, 0.3, 3.6]} />
        <meshStandardMaterial color="#d6ccba" roughness={0.9} />
      </mesh>
      <lineSegments geometry={deckEdges} position={[PLATTER.x, 0.15, PLATTER.z]}>
        <lineBasicMaterial color={INK} />
      </lineSegments>
      <mesh position={[PLATTER.x, 0.38, PLATTER.z]}>
        <cylinderGeometry args={[1.5, 1.5, 0.12, 64]} />
        <meshStandardMaterial color="#b9b1a4" roughness={0.7} />
      </mesh>
    </>
  );
}

function Fit({ slots }: { slots: number }) {
  const { camera, size } = useThree();
  useFrame(() => {
    // Keep the rack and the player in view on narrow screens.
    const aspect = size.width / Math.max(1, size.height);
    const spread = (slots * 0.95 + 10) / 15;
    const back = Math.max(1, (1.6 / Math.max(0.5, aspect)) * spread);
    camera.position.set(5.5 * back, 5.4 + (back - 1) * 2, 15.5 * back);
    camera.lookAt(0.6, 2.2, 0);
  });
  return null;
}

export default function Jukebox({
  records,
  state,
  onPick,
}: {
  records: JukeboxRecord[];
  state: RefObject<JukeboxState>;
  onPick: (slot: number) => void;
}) {
  return (
    <Canvas camera={{ position: [5.5, 5.4, 15.5], fov: 42 }} dpr={[1, 2]} role="img" aria-label="月ごとのレコードが並ぶジュークボックス">
      <ambientLight intensity={1.1} />
      <directionalLight position={[-4, 9, 5]} intensity={1.6} />
      <Fit slots={records.length} />
      <Furniture slots={records.length} />
      <Gantry slots={records.length} state={state} />
      {records.map((r, i) => (
        <Record key={r.key} slot={i} slots={records.length} color={r.label} state={state} onPick={onPick} />
      ))}
    </Canvas>
  );
}
