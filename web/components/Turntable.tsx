"use client";

// The 3D record player. Everything that moves reads `motion.current` once per frame, so
// scrolling drives the scene without re-rendering React.

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useMemo, useRef } from "react";
import * as THREE from "three";

import {
  ARM_LENGTH,
  armYaw,
  DISC_CENTER,
  DISC_RADIUS,
  GROOVE_INNER,
  GROOVE_OUTER,
  PIVOT,
  PROGRESS_RADIUS,
  REST_RADIUS,
} from "@/lib/geometry";

export interface TurntableMotion {
  dropped: number; // 0 = camera straight above, needle up; 1 = tilted, needle on the record
  play: number; // 0..1 from the outer to the inner groove
  side: "A" | "B";
}

const PAPER = "#f2ede3";
const INK = "#1d1b19";
const RED = "#d23a2c";
const BLUE = "#2f5d8a";

const smooth = (x: number) => x * x * (3 - 2 * x);
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

const CAM_TOP = { pos: new THREE.Vector3(-1, 15, 0.01), look: new THREE.Vector3(-1, 0, 0), fov: 34 };
const CAM_TILT = { pos: new THREE.Vector3(7.5, 9.5, 10.5), look: new THREE.Vector3(0.2, -0.2, 0.2), fov: 40 };

function Rig({ motion }: { motion: RefObject<TurntableMotion> }) {
  const { camera, size } = useThree();
  const pos = useMemo(() => new THREE.Vector3(), []);
  const look = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    const t = smooth(motion.current.dropped);
    // Narrow screens see the whole plinth from further away.
    const fit = Math.max(1, 1.25 / Math.max(0.5, size.width / size.height));
    pos.lerpVectors(CAM_TOP.pos, CAM_TILT.pos, t).sub(look.lerpVectors(CAM_TOP.look, CAM_TILT.look, t)).multiplyScalar(fit).add(look);
    camera.position.copy(pos);
    if (camera instanceof THREE.PerspectiveCamera) {
      camera.fov = lerp(CAM_TOP.fov, CAM_TILT.fov, t);
      camera.updateProjectionMatrix();
    }
    camera.up.set(0, 1, 0);
    if (t < 0.02) camera.up.set(0, 0, -1); // straight down: keep the plinth upright on screen
    camera.lookAt(look);
  });
  return null;
}

function Grooves() {
  const rings = useMemo(() => Array.from({ length: 7 }, (_, g) => DISC_RADIUS * (0.42 + g * 0.08)), []);
  return (
    <>
      {rings.map((r) => (
        <mesh key={r} rotation-x={-Math.PI / 2} position-y={0.031}>
          <ringGeometry args={[r - 0.012, r + 0.012, 96]} />
          <meshBasicMaterial color="#3a3734" />
        </mesh>
      ))}
    </>
  );
}

// 33⅓ rpm, in radians per second.
const PLAYING_SPEED = (100 / 3 / 60) * Math.PI * 2;

function Record({ motion, playing }: { motion: RefObject<TurntableMotion>; playing: boolean }) {
  const spin = useRef<THREE.Group>(null);
  const played = useRef(0);
  const label = useRef<THREE.MeshBasicMaterial>(null);
  const red = useMemo(() => new THREE.Color(RED), []);
  const blue = useMemo(() => new THREE.Color(BLUE), []);
  useFrame((_, delta) => {
    const m = motion.current;
    if (playing) played.current += delta * PLAYING_SPEED;
    if (spin.current) spin.current.rotation.y = -m.play * Math.PI * 2 * 6 - played.current;
    label.current?.color.copy(m.side === "B" ? blue : red);
  });
  return (
    <group position={[DISC_CENTER.x, 0.2, DISC_CENTER.z]}>
      <group ref={spin}>
        <mesh>
          <cylinderGeometry args={[DISC_RADIUS, DISC_RADIUS, 0.05, 96]} />
          <meshStandardMaterial color="#181716" roughness={0.45} metalness={0.1} />
        </mesh>
        <Grooves />
        <mesh rotation-x={-Math.PI / 2} position-y={0.032}>
          <circleGeometry args={[DISC_RADIUS * 0.32, 64]} />
          <meshBasicMaterial ref={label} color={RED} />
        </mesh>
        {/* A darker band on the label makes the rotation visible. */}
        <mesh rotation-x={-Math.PI / 2} position={[0, 0.033, -0.42]}>
          <planeGeometry args={[0.9, 0.09]} />
          <meshBasicMaterial color={INK} transparent opacity={0.22} />
        </mesh>
        <mesh rotation-x={-Math.PI / 2} position-y={0.034}>
          <circleGeometry args={[0.07, 24]} />
          <meshBasicMaterial color={PAPER} />
        </mesh>
      </group>
      {/* Static light reflection, as on a real record. */}
      <mesh rotation-x={-Math.PI / 2} rotation-z={0.6} position-y={0.036}>
        <ringGeometry args={[DISC_RADIUS * 0.36, DISC_RADIUS * 0.98, 48, 1, -0.9, 0.35]} />
        <meshBasicMaterial color="#ffffff" transparent opacity={0.07} />
      </mesh>
    </group>
  );
}

function Progress({ motion }: { motion: RefObject<TurntableMotion> }) {
  const arc = useRef<THREE.Mesh>(null);
  const last = useRef(-1);
  useFrame(() => {
    const p = Math.round(motion.current.play * 200) / 200;
    if (!arc.current || p === last.current) return;
    last.current = p;
    arc.current.geometry.dispose();
    arc.current.geometry = new THREE.RingGeometry(PROGRESS_RADIUS - 0.035, PROGRESS_RADIUS + 0.035, 128, 1, Math.PI / 2, -Math.max(0.0001, p) * Math.PI * 2);
  });
  return (
    <group position={[DISC_CENTER.x, 0.011, DISC_CENTER.z]} rotation-x={-Math.PI / 2}>
      <mesh>
        <ringGeometry args={[PROGRESS_RADIUS - 0.015, PROGRESS_RADIUS + 0.015, 128]} />
        <meshBasicMaterial color="#cfc6b6" />
      </mesh>
      <mesh ref={arc} position-z={0.001}>
        <ringGeometry args={[PROGRESS_RADIUS - 0.035, PROGRESS_RADIUS + 0.035, 8]} />
        <meshBasicMaterial color={RED} side={THREE.DoubleSide} />
      </mesh>
    </group>
  );
}

function Tonearm({ motion, playing }: { motion: RefObject<TurntableMotion>; playing: boolean }) {
  const arm = useRef<THREE.Group>(null);
  const dropForSound = useRef(0);
  useFrame((_, delta) => {
    const m = motion.current;
    // Playing music drops the needle even before the page is scrolled.
    dropForSound.current = THREE.MathUtils.damp(dropForSound.current, playing ? 1 : 0, 6, delta);
    const d = Math.max(smooth(m.dropped), dropForSound.current > 0.999 ? 1 : dropForSound.current);
    const radius = d < 1 ? lerp(REST_RADIUS, GROOVE_OUTER, d) : lerp(GROOVE_OUTER, GROOVE_INNER, m.play);
    if (!arm.current) return;
    arm.current.rotation.y = armYaw(radius);
    arm.current.position.y = 0.62 + (1 - d) * 0.18; // lifted until it drops
  });
  return (
    <group position={[PIVOT.x, 0, PIVOT.z]}>
      <mesh position-y={0.3}>
        <cylinderGeometry args={[0.42, 0.42, 0.6, 32]} />
        <meshStandardMaterial color="#d8d1c4" roughness={0.6} />
      </mesh>
      <group ref={arm} position-y={0.62}>
        <mesh position-x={ARM_LENGTH / 2} rotation-z={Math.PI / 2}>
          <cylinderGeometry args={[0.045, 0.045, ARM_LENGTH, 12]} />
          <meshStandardMaterial color="#a59d90" metalness={0.5} roughness={0.35} />
        </mesh>
        <mesh position={[ARM_LENGTH, -0.12, 0]}>
          <boxGeometry args={[0.42, 0.14, 0.28]} />
          <meshStandardMaterial color={INK} roughness={0.5} />
        </mesh>
        <mesh position-x={-0.55}>
          <cylinderGeometry args={[0.16, 0.16, 0.34, 20]} />
          <meshStandardMaterial color="#8d867b" metalness={0.4} roughness={0.4} />
        </mesh>
      </group>
    </group>
  );
}

function Plinth() {
  const edges = useMemo(() => new THREE.EdgesGeometry(new THREE.BoxGeometry(9, 0.7, 6.6)), []);
  return (
    <>
      <mesh position-y={-0.35}>
        <boxGeometry args={[9, 0.7, 6.6]} />
        <meshStandardMaterial color="#e4dccd" roughness={0.9} />
      </mesh>
      <lineSegments geometry={edges} position-y={-0.35}>
        <lineBasicMaterial color={INK} />
      </lineSegments>
      <mesh position-y={-0.72}>
        <boxGeometry args={[9.2, 0.06, 6.8]} />
        <meshStandardMaterial color="#c9bfae" roughness={0.9} />
      </mesh>
      <mesh position={[DISC_CENTER.x, 0.08, DISC_CENTER.z]}>
        <cylinderGeometry args={[2.85, 2.85, 0.16, 96]} />
        <meshStandardMaterial color="#b9b1a4" roughness={0.7} />
      </mesh>
      {[
        [2.6, INK],
        [3.4, RED],
      ].map(([x, color]) => (
        <mesh key={x} position={[x as number, 0.05, 2.4]}>
          <cylinderGeometry args={[0.28, 0.28, 0.1, 32]} />
          <meshStandardMaterial color={color as string} roughness={0.6} />
        </mesh>
      ))}
    </>
  );
}

export default function Turntable({ motion, playing }: { motion: RefObject<TurntableMotion>; playing: boolean }) {
  return (
    <Canvas
      camera={{ position: CAM_TOP.pos.toArray(), fov: CAM_TOP.fov, near: 0.1, far: 100 }}
      dpr={[1, 2]}
      gl={{ antialias: true }}
      aria-label="レコードプレーヤー。スクロールすると針が進み、曲目が切り替わります。"
      role="img"
    >
      <ambientLight intensity={1.1} />
      <directionalLight position={[-4, 9, 5]} intensity={1.6} />
      <Rig motion={motion} />
      <Plinth />
      <Record motion={motion} playing={playing} />
      <Progress motion={motion} />
      <Tonearm motion={motion} playing={playing} />
    </Canvas>
  );
}
