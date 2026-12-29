"use client";

// The jukebox: a rack of month records next to the record player of the home screen.
// Choosing one lifts it out, carries it along the beam and lays it on the player; then the
// needle comes down and the record turns.

import { Canvas, type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";

import { deckAt } from "@/lib/deck";
import { DISC_CENTER, DISC_RADIUS } from "@/lib/geometry";
import { approach, CARRY_AT, HIGH, LIFT_AT, NEEDLE_AT, PLATTER, RACK_SPACING, rackPlaces, rackPose, rackX, targetFor } from "@/lib/jukebox";
import { faceTexture, LABEL_RADIUS, sheenTexture } from "@/lib/recordTexture";
import { Levels, PLAYING_SPEED, Plinth, Studio, Tonearm, type TurntableMotion } from "./Turntable";

const INK = "#1d1b19";
const SCALE = 0.5; // the home screen's player, at half its size
const RADIUS = DISC_RADIUS * SCALE;
const FLOOR = 0.435; // lifts the player's feet to the floor
const FACE_SIZE = 1024; // up to twelve labels at once, so half the resolution of the home screen

export interface JukeboxRecord {
  key: string;
  label: string; // label colour
  songs: number;
  caption: string; // printed on the label
}

export interface JukeboxState {
  chosen: number; // slot in the rack, -1 for none
  at: number; // seconds since it was chosen, counted while the scene is drawn
  instant: boolean; // reduced motion: jump to the end
}

interface SceneState {
  state: RefObject<JukeboxState>;
}

// Counts the seconds. They start with the first frame, so nothing is missed while the page loads.
function Clock({ state, motion, onPlaying }: SceneState & { motion: RefObject<TurntableMotion>; onPlaying: (playing: boolean) => void }) {
  const landing = useRef(0);
  const was = useRef(false);
  useFrame((_, dt) => {
    const s = state.current;
    if (s.chosen < 0) return;
    s.at = s.instant ? Infinity : s.at + Math.min(dt, 0.1);
    const playing = s.at >= NEEDLE_AT;
    // The arm takes its time to come over, and leaves quickly.
    landing.current = s.instant ? 1 : THREE.MathUtils.clamp(landing.current + (playing ? dt / 1.5 : -dt / LIFT_AT), 0, 1);
    motion.current.deck = deckAt(landing.current, 0.04);
    const down = playing && landing.current === 1;
    if (down !== was.current) onPlaying((was.current = down));
  });
  return null;
}

function Record({ record, slot, slots, sheen, state, playing, onPick }: SceneState & { record: JukeboxRecord; slot: number; slots: number; sheen: THREE.Texture; playing: boolean; onPick: (slot: number) => void }) {
  const group = useRef<THREE.Group>(null);
  const spin = useRef<THREE.Group>(null);
  const speed = useRef(0);
  const pose = useRef(rackPose(slot, slots));
  const { label, songs, caption } = record;
  const face = useMemo(() => faceTexture(Math.min(songs, 10), label, caption, FACE_SIZE), [songs, label, caption]);
  useEffect(() => () => face.dispose(), [face]);

  useFrame((_, delta) => {
    const s = state.current;
    const dt = Math.min(delta, 0.1);
    const p = pose.current;
    const target = s.instant && s.chosen !== slot ? rackPose(slot, slots) : targetFor(p, slot, slots, s.chosen === slot, s.at);
    for (const key of ["x", "y", "z", "face"] as const) p[key] = s.instant ? target[key] : approach(p[key], target[key], dt);
    if (!group.current || !spin.current) return;
    group.current.position.set(p.x, p.y, p.z);
    // face 0: disc axis along x (standing sideways); 1: axis towards the viewer (+z);
    // 2: axis up (lying on the player).
    group.current.rotation.set(0, 0, 0);
    group.current.rotateY((Math.PI / 2) * (1 - Math.min(1, p.face)));
    group.current.rotateX((-Math.PI / 2) * Math.max(0, p.face - 1));

    const turning = playing && s.chosen === slot && !s.instant;
    speed.current = THREE.MathUtils.damp(speed.current, turning ? PLAYING_SPEED : 0, 2.4, delta);
    spin.current.rotation.z -= speed.current * dt;
    // Off the player the label turns upright again.
    if (!turning && p.face < 1.5) spin.current.rotation.z = approach(spin.current.rotation.z % (Math.PI * 2), 0, dt);
  });

  function pick(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation();
    onPick(slot);
  }

  return (
    <group ref={group} onClick={pick} onPointerOver={() => (document.body.style.cursor = "pointer")} onPointerOut={() => (document.body.style.cursor = "")}>
      {/* The disc is modelled in the x/y plane, axis along +z. */}
      <group ref={spin}>
        <mesh rotation-x={Math.PI / 2} castShadow receiveShadow>
          <cylinderGeometry args={[RADIUS, RADIUS, 0.04, 96]} />
          <meshStandardMaterial color="#141312" roughness={0.4} />
        </mesh>
        <mesh position-z={0.021}>
          <circleGeometry args={[RADIUS, 96]} />
          <meshPhysicalMaterial map={face} roughness={0.5} clearcoat={0.35} clearcoatRoughness={0.35} envMapIntensity={0.3} />
        </mesh>
      </group>
      {/* The light stays where it is while the grooves turn under it. */}
      <mesh position-z={0.024}>
        <ringGeometry args={[LABEL_RADIUS * SCALE * 1.03, RADIUS * 0.985, 96]} />
        <meshBasicMaterial map={sheen} transparent depthWrite={false} blending={THREE.AdditiveBlending} toneMapped={false} />
      </mesh>
    </group>
  );
}

const BEAM_Y = HIGH + 2;

// The carriage runs along the beam above the record it holds.
function Gantry({ slots, state }: SceneState & { slots: number }) {
  const head = useRef<THREE.Group>(null);
  const x = useRef(rackX(0, slots));
  useFrame((_, delta) => {
    const s = state.current;
    if (!head.current || s.chosen < 0) return;
    const target = s.at < CARRY_AT ? rackX(s.chosen, slots) : PLATTER.x;
    x.current = s.instant ? target : approach(x.current, target, Math.min(delta, 0.1));
    head.current.position.x = x.current;
  });
  const left = rackX(0, slots) - 1;
  const right = PLATTER.x + 1;
  return (
    <group position-z={PLATTER.z}>
      <mesh position={[(left + right) / 2, BEAM_Y, 0]} castShadow>
        <boxGeometry args={[right - left, 0.1, 0.1]} />
        <meshStandardMaterial color="#cfc7b8" metalness={0.75} roughness={0.32} />
      </mesh>
      <group ref={head} position-y={BEAM_Y}>
        <mesh castShadow>
          <boxGeometry args={[0.6, 0.3, 0.4]} />
          <meshStandardMaterial color={INK} roughness={0.42} />
        </mesh>
        <mesh position-y={-0.4}>
          <cylinderGeometry args={[0.03, 0.03, 0.6, 12]} />
          <meshStandardMaterial color="#d6d0c4" metalness={0.9} roughness={0.2} />
        </mesh>
      </group>
    </group>
  );
}

function Rack({ slots }: { slots: number }) {
  const places = rackPlaces(slots);
  const left = rackX(0, slots) - 0.6;
  const width = places * RACK_SPACING + 0.25;
  return (
    <group position={[left + width / 2, 0, 0]}>
      <mesh position-y={0.15} castShadow receiveShadow>
        <boxGeometry args={[width, 0.3, 3]} />
        <meshPhysicalMaterial color="#e3dacb" roughness={0.5} clearcoat={0.35} clearcoatRoughness={0.4} />
      </mesh>
      {Array.from({ length: places }, (_, i) => (
        <mesh key={i} position={[(i - (places - 1) / 2) * RACK_SPACING, 0.301, 0]} rotation-x={-Math.PI / 2}>
          <planeGeometry args={[0.1, 2.4]} />
          <meshBasicMaterial color={INK} transparent opacity={0.55} />
        </mesh>
      ))}
    </group>
  );
}

const FOV = 32;
const VIEW = new THREE.Vector3(0.3, 0.3, 1).normalize(); // from the scene towards the camera

// Everything from the rack to the player in view, on wide and narrow screens.
function Fit({ slots }: { slots: number }) {
  const { camera, size } = useThree();
  useLayoutEffect(() => {
    const left = rackX(0, slots) - 1.2;
    const right = PLATTER.x + 3;
    const tall = Math.tan(THREE.MathUtils.degToRad(FOV / 2));
    const wide = (tall * size.width) / Math.max(1, size.height);
    const distance = Math.max((right - left) / 2 / wide, 4 / tall) + 1.8;
    const center = new THREE.Vector3((left + right) / 2, 2.5, 0);
    camera.position.copy(center).addScaledVector(VIEW, distance);
    camera.lookAt(center);
  }, [camera, size, slots]);
  return null;
}

export default function Jukebox({ records, state, onPick }: SceneState & { records: JukeboxRecord[]; onPick: (slot: number) => void }) {
  const motion = useRef<TurntableMotion>({ deck: deckAt(0, 0.04), song: 0 });
  const [playing, setPlaying] = useState(false);
  const sheen = useMemo(() => sheenTexture(), []);
  useEffect(() => () => sheen.dispose(), [sheen]);
  const still = state.current.instant;
  return (
    <Canvas camera={{ fov: FOV, near: 1, far: 120 }} dpr={[1, 2]} shadows="percentage" gl={{ antialias: true, alpha: true, toneMapping: THREE.NeutralToneMapping }} role="img" aria-label="月ごとのレコードが並ぶジュークボックス">
      <Studio />
      <ambientLight intensity={0.4} />
      <directionalLight
        position={[-3, 13, 5]}
        intensity={2}
        color="#fff9f0"
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-radius={7}
        shadow-bias={-0.0004}
        shadow-normalBias={0.03}
        shadow-camera-left={-12}
        shadow-camera-right={12}
        shadow-camera-top={10}
        shadow-camera-bottom={-8}
      />
      <Clock state={state} motion={motion} onPlaying={setPlaying} />
      <Fit slots={records.length} />
      <Rack slots={records.length} />
      <group position={[PLATTER.x - DISC_CENTER.x * SCALE, FLOOR, PLATTER.z - DISC_CENTER.z * SCALE]} scale={SCALE}>
        <Plinth playing={playing} />
        <Levels motion={motion} count={1} playing={playing} still={still} />
        <Tonearm motion={motion} count={1} playing={playing} lifted={false} still={still} onArm={() => onPick(state.current.chosen)} />
      </group>
      <Gantry slots={records.length} state={state} />
      {records.map((r, i) => (
        <Record key={r.key} record={r} slot={i} slots={records.length} sheen={sheen} state={state} playing={playing} onPick={onPick} />
      ))}
    </Canvas>
  );
}
