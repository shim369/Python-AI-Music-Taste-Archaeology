"use client";

// The window of the jukebox: this year's records in front of a lit, fluted back wall. The
// cabinet, the title cards and the keys around it are ordinary HTML (app/months/page.tsx).

import { Canvas, type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useEffect, useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";

import { DISC_RADIUS } from "@/lib/geometry";
import { poseAt, RADIUS, type Rack, rackFor, travel, travelTime, WINDOW_CORNER, WINDOW_HEIGHT } from "@/lib/jukebox";
import { faceTexture, LABEL_RADIUS, sheenTexture } from "@/lib/recordTexture";
import { PLAYING_SPEED, Studio } from "./Turntable";

const RED = "#d23a2c";
const PAPER = "#f2ede3";
const DEPTH = 2.2;
const CAMERA = 18;
const HALF = WINDOW_HEIGHT / 2;
const RECORD_Y = -HALF + 0.1 + RADIUS;
const FACE_SIZE = 1024; // up to twelve labels at once, so half the resolution of the home screen

export interface JukeboxRecord {
  key: string;
  month: number;
  year: string;
  songs: number;
}

// Where the flipping through the records has come to; read once per frame.
interface Flip {
  from: number;
  to: number;
  at: number; // seconds since the choice
  now: number; // the place in the middle, between two records while they move
  settled: boolean;
}

function Mover({ flip, chosen, still }: { flip: RefObject<Flip>; chosen: number; still: boolean }) {
  useFrame((_, delta) => {
    const f = flip.current;
    if (f.to !== chosen) Object.assign(f, { from: f.now, to: chosen, at: 0 });
    // Long frames (while the page loads) must not swallow the movement.
    f.at = still ? Infinity : f.at + Math.min(delta, 0.05);
    f.now = travel(f.from, f.to, f.at);
    f.settled = f.at >= travelTime(f.from, f.to);
  });
  return null;
}

interface RecordProps {
  record: JukeboxRecord;
  index: number;
  rack: Rack;
  flip: RefObject<Flip>;
  sheen: THREE.Texture;
  still: boolean;
  onPick: (key: string) => void;
}

function Record({ record, index, rack, flip, sheen, still, onPick }: RecordProps) {
  const group = useRef<THREE.Group>(null);
  const spin = useRef<THREE.Group>(null);
  const speed = useRef(0);
  const { key, month, year, songs } = record;
  const face = useMemo(() => {
    const red = month % 2 === 0;
    return faceTexture(Math.min(songs, 10), red ? RED : PAPER, year, FACE_SIZE, { text: String(month), ink: red ? PAPER : "#1d1b19" });
  }, [month, year, songs]);
  useEffect(() => () => face.dispose(), [face]);

  useFrame((_, delta) => {
    if (!group.current || !spin.current) return;
    const { now, settled } = flip.current;
    const pose = poseAt(index - now, rack);
    group.current.position.set(pose.x, RECORD_Y, pose.z);
    group.current.rotation.y = pose.yaw;

    const turning = settled && index === now && !still;
    const dt = Math.min(delta, 0.1);
    speed.current = THREE.MathUtils.damp(speed.current, turning ? PLAYING_SPEED : 0, turning ? 2.4 : 9, dt);
    spin.current.rotation.z = (spin.current.rotation.z - speed.current * dt) % (Math.PI * 2);
    // Back in the rack the number stands upright again.
    if (Math.abs(index - now) >= 1) {
      speed.current = 0;
      spin.current.rotation.z = 0;
    }
  });

  function pick(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation();
    onPick(key);
  }

  return (
    <group ref={group} onClick={pick} onPointerOver={() => (document.body.style.cursor = "pointer")} onPointerOut={() => (document.body.style.cursor = "")}>
      {/* The disc is modelled in the x/y plane, axis along +z. */}
      <group ref={spin}>
        <mesh rotation-x={Math.PI / 2} castShadow>
          <cylinderGeometry args={[RADIUS, RADIUS, 0.045, 96]} />
          <meshStandardMaterial color="#141211" roughness={0.35} metalness={0.1} />
        </mesh>
        {[1, -1].map((side) => (
          <mesh key={side} position-z={side * 0.024} rotation-y={side > 0 ? 0 : Math.PI} receiveShadow>
            <circleGeometry args={[RADIUS * 0.995, 96]} />
            <meshPhysicalMaterial map={face} roughness={0.55} specularIntensity={0.22} clearcoat={0.08} clearcoatRoughness={0.3} envMapIntensity={0.2} />
          </mesh>
        ))}
      </group>
      {/* The light stays where it is while the grooves turn under it. */}
      <mesh position-z={0.027}>
        <ringGeometry args={[((LABEL_RADIUS * RADIUS) / DISC_RADIUS) * 1.03, RADIUS * 0.985, 96]} />
        <meshBasicMaterial map={sheen} transparent depthWrite={false} blending={THREE.AdditiveBlending} toneMapped={false} />
      </mesh>
    </group>
  );
}

function wallTexture(): THREE.CanvasTexture {
  const element = document.createElement("canvas");
  const [w, h] = [(element.width = 2048), (element.height = 600)];
  const ctx = element.getContext("2d");
  if (!ctx) throw new Error("2D canvas is not available");
  const flutes = 46;
  for (let i = 0; i < flutes; i++) {
    const x = (i * w) / flutes;
    const shade = ctx.createLinearGradient(x, 0, x + w / flutes, 0);
    for (const [at, color] of [[0, "#3d0d08"], [0.45, "#c93325"], [0.6, "#e04a37"], [1, "#4d110b"]] as const) shade.addColorStop(at, color);
    ctx.fillStyle = shade;
    ctx.fillRect(x, 0, w / flutes + 1, h);
  }
  // Lamps along the floor, and one behind the chosen record.
  const floor = ctx.createLinearGradient(0, 0, 0, h);
  for (const [at, color] of [[0, "rgba(18,8,6,.93)"], [0.55, "rgba(18,8,6,.45)"], [1, "rgba(255,160,90,.42)"]] as const) floor.addColorStop(at, color);
  ctx.fillStyle = floor;
  ctx.fillRect(0, 0, w, h);
  const lamp = ctx.createRadialGradient(w / 2, h * 0.55, 20, w / 2, h * 0.55, w * 0.32);
  lamp.addColorStop(0, "rgba(255,190,130,.55)");
  lamp.addColorStop(1, "rgba(255,170,110,0)");
  ctx.fillStyle = lamp;
  ctx.fillRect(0, 0, w, h);
  const texture = new THREE.CanvasTexture(element);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// The lamps dim while the records move and come up when one has arrived.
function Wall({ halfWidth, flip, still }: { halfWidth: number; flip: RefObject<Flip>; still: boolean }) {
  const texture = useMemo(wallTexture, []);
  useEffect(() => () => texture.dispose(), [texture]);
  const material = useRef<THREE.MeshBasicMaterial>(null);
  const level = useRef(still ? 1 : 0.35);
  useFrame(({ clock }, delta) => {
    const on = flip.current.settled ? 1 + (still ? 0 : 0.06 * Math.sin(clock.elapsedTime * 2.1)) : 0.5;
    level.current = still ? on : THREE.MathUtils.damp(level.current, on, 5, Math.min(delta, 0.1));
    material.current?.color.setScalar(level.current);
  });
  return (
    <mesh position-z={-DEPTH}>
      <planeGeometry args={[halfWidth * 2 + 1, WINDOW_HEIGHT + 0.9]} />
      <meshBasicMaterial ref={material} map={texture} toneMapped={false} />
    </mesh>
  );
}

// The thickness of the cabinet around the opening, with the same corners as its CSS frame.
function Opening({ halfWidth }: { halfWidth: number }) {
  const geometry = useMemo(() => {
    const [w, top, bottom] = [halfWidth, WINDOW_CORNER, 0.22];
    const hole = new THREE.Path();
    hole.moveTo(-w + bottom, -HALF);
    hole.lineTo(w - bottom, -HALF);
    hole.absarc(w - bottom, -HALF + bottom, bottom, -Math.PI / 2, 0, false);
    hole.lineTo(w, HALF - top);
    hole.absarc(w - top, HALF - top, top, 0, Math.PI / 2, false);
    hole.lineTo(-w + top, HALF);
    hole.absarc(-w + top, HALF - top, top, Math.PI / 2, Math.PI, false);
    hole.lineTo(-w, -HALF + bottom);
    hole.absarc(-w + bottom, -HALF + bottom, bottom, Math.PI, Math.PI * 1.5, false);
    const shape = new THREE.Shape();
    shape.moveTo(-w - 1, -HALF - 1);
    shape.lineTo(w + 1, -HALF - 1);
    shape.lineTo(w + 1, HALF + 1);
    shape.lineTo(-w - 1, HALF + 1);
    shape.closePath();
    shape.holes.push(hole);
    return new THREE.ExtrudeGeometry(shape, { depth: DEPTH, bevelEnabled: false, curveSegments: 32 });
  }, [halfWidth]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  return (
    <mesh geometry={geometry} position-z={-DEPTH} castShadow receiveShadow>
      <meshStandardMaterial color="#e2d6c2" roughness={0.6} />
    </mesh>
  );
}

function Rails({ halfWidth, rack }: { halfWidth: number; rack: Rack }) {
  const places = 1 + Math.floor((halfWidth - 0.6 - rack.first) / rack.gap + 0.01);
  return (
    <>
      <mesh position={[0, -HALF, -1.15]} receiveShadow>
        <boxGeometry args={[halfWidth * 2 + 0.4, 0.12, 1.9]} />
        <meshStandardMaterial color="#cfc8bd" metalness={0.9} roughness={0.25} envMapIntensity={2.4} />
      </mesh>
      {[-1, 1].flatMap((side) =>
        Array.from({ length: places }, (_, k) => (
          <mesh key={`${side}${k}`} position={[side * (rack.first + k * rack.gap), -HALF + 0.06, -1.05]} rotation-y={-side * 1.17}>
            <torusGeometry args={[0.62, 0.018, 12, 64, Math.PI]} />
            <meshStandardMaterial color="#cfc8bd" metalness={0.95} roughness={0.22} envMapIntensity={3.2} />
          </mesh>
        )),
      )}
    </>
  );
}

function Scene({ records, chosen, still, onPick }: Props) {
  const { camera, size } = useThree();
  // The opening is always as high as the canvas; its width follows the page.
  const halfWidth = (HALF * size.width) / Math.max(1, size.height);
  const rack = useMemo(() => rackFor(halfWidth, records.length), [halfWidth, records.length]);
  // The first record comes out of the rack too, also when it is the only one.
  const flip = useRef<Flip>({ from: -1, to: chosen, at: 0, now: -1, settled: false });
  const sheen = useMemo(() => sheenTexture(), []);
  useEffect(() => () => sheen.dispose(), [sheen]);
  useEffect(() => () => void (document.body.style.cursor = ""), []);
  useLayoutEffect(() => {
    camera.position.set(0, 0, CAMERA);
    camera.lookAt(0, 0, 0);
  }, [camera]);

  return (
    <>
      <Studio intensity={0.3} />
      <hemisphereLight args={["#fff8ec", "#cdbfa8", 0.62]} />
      <directionalLight
        position={[-5, 8, 13]}
        intensity={1.35}
        color="#fff4e2"
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-radius={6}
        shadow-bias={-0.0004}
        shadow-normalBias={0.03}
        shadow-camera-left={-7}
        shadow-camera-right={7}
        shadow-camera-top={4}
        shadow-camera-bottom={-4}
        shadow-camera-far={40}
      />
      <pointLight position={[0, -0.4, 1.2]} color="#ffd9b0" intensity={2.2} distance={6} decay={1.6} />
      <Mover flip={flip} chosen={chosen} still={still} />
      <Wall halfWidth={halfWidth} flip={flip} still={still} />
      <Opening halfWidth={halfWidth} />
      <Rails halfWidth={halfWidth} rack={rack} />
      {records.map((record, index) => (
        <Record key={record.key} record={record} index={index} rack={rack} flip={flip} sheen={sheen} still={still} onPick={onPick} />
      ))}
    </>
  );
}

interface Props {
  records: JukeboxRecord[];
  chosen: number; // index into records
  still: boolean; // prefers-reduced-motion
  onPick: (key: string) => void;
}

export default function Jukebox(props: Props) {
  const fov = THREE.MathUtils.radToDeg(2 * Math.atan(HALF / CAMERA));
  return (
    <Canvas camera={{ fov, near: 1, far: 40, position: [0, 0, CAMERA] }} dpr={[1, 2]} shadows="percentage" flat gl={{ antialias: true }} role="img" aria-label="月ごとのレコード">
      <Scene {...props} />
    </Canvas>
  );
}
