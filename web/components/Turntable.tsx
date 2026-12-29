"use client";

// The 3D record player. Everything that moves reads `motion.current` once per frame, so
// scrolling drives the scene without re-rendering React.

import { Canvas, type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useEffect, useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

import type { DeckState, Side, Sides } from "@/lib/deck";
import { ARM_LENGTH, armYaw, DISC_CENTER, DISC_RADIUS, GROOVE_OUTER, grooveRadius, PIVOT, PROGRESS_RADIUS, REST_RADIUS, stylus } from "@/lib/geometry";
import { faceTexture, LABEL_RADIUS, sheenTexture } from "@/lib/recordTexture";

export interface TurntableMotion {
  deck: DeckState;
  song: number; // 0..1 within the song that is playing
}

interface SceneProps {
  motion: RefObject<TurntableMotion>;
  sides: Sides;
  playing: boolean;
  lifted: boolean;
  inviting: boolean; // nothing has happened yet: the arm beckons
  waiting: boolean; // the needle is down but the browser holds the sound back
  still: boolean; // prefers-reduced-motion
}

interface Props extends SceneProps {
  caption: string; // printed on the label
  onRecord: (radius: number) => void;
  onArm: () => void;
}

const INK = "#1d1b19";
const RED = "#d23a2c";
const BLUE = "#2f5d8a";
const SIDE_COLOR: Record<Side, string> = { A: RED, B: BLUE };

const PLATTER_TOP = 0.17;
const DISC_Y = 0.2;
const DISC_TOP = DISC_Y + 0.026;
const ARM_Y = 0.66;

const lerp = THREE.MathUtils.lerp;
const damp = THREE.MathUtils.damp;

const pointAt = (style: string) => () => {
  document.body.style.cursor = style;
};
const HAND = { onPointerOver: pointAt("pointer"), onPointerOut: pointAt("") };

const CAM_TOP = { pos: new THREE.Vector3(0, 15.4, 0.01), look: new THREE.Vector3(0, 0, 0), fov: 34 };
const CAM_TILT = { pos: new THREE.Vector3(5.6, 9.4, 11), look: new THREE.Vector3(-0.1, -0.4, 0.1), fov: 36 };

function Rig({ motion }: Pick<SceneProps, "motion">) {
  const { camera, size } = useThree();
  const pos = useMemo(() => new THREE.Vector3(), []);
  const look = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    const t = motion.current.deck.tilt;
    // Narrow screens see the whole plinth from further away.
    const fit = Math.max(1, 1.25 / Math.max(0.4, size.width / size.height));
    pos.lerpVectors(CAM_TOP.pos, CAM_TILT.pos, t).sub(look.lerpVectors(CAM_TOP.look, CAM_TILT.look, t)).multiplyScalar(fit).add(look);
    camera.position.copy(pos);
    if (camera instanceof THREE.PerspectiveCamera) {
      camera.fov = lerp(CAM_TOP.fov, CAM_TILT.fov, t);
      camera.updateProjectionMatrix();
    }
    // Straight down there is no "up" to look from, so turn towards it as the camera tilts.
    camera.up.set(0, Math.min(1, t * 4), -1 + Math.min(1, t * 4)).normalize();
    camera.lookAt(look);
  });
  return null;
}

// Soft studio reflections for the metal and the lacquer, without loading an image.
function Studio() {
  const { gl, scene } = useThree();
  useEffect(() => {
    const generator = new THREE.PMREMGenerator(gl);
    const room = new RoomEnvironment();
    const target = generator.fromScene(room, 0.04);
    scene.environment = target.texture;
    scene.environmentIntensity = 0.42;
    return () => {
      scene.environment = null;
      target.dispose();
      room.dispose();
      generator.dispose();
    };
  }, [gl, scene]);
  return null;
}

function Face({ side, count, caption, up }: { side: Side; count: number; caption: string; up: boolean }) {
  const texture = useMemo(() => faceTexture(side, count, SIDE_COLOR[side], caption), [side, count, caption]);
  useEffect(() => () => texture.dispose(), [texture]);
  return (
    <mesh rotation-x={up ? -Math.PI / 2 : Math.PI / 2} position-y={up ? 0.026 : -0.026}>
      <circleGeometry args={[DISC_RADIUS, 128]} />
      <meshPhysicalMaterial map={texture} roughness={0.5} clearcoat={0.35} clearcoatRoughness={0.35} envMapIntensity={0.3} />
    </mesh>
  );
}

// 33⅓ rpm, in radians per second.
const PLAYING_SPEED = (100 / 3 / 60) * Math.PI * 2;

function Record({ motion, sides, playing, still, caption, onRecord }: Pick<Props, "motion" | "sides" | "playing" | "still" | "caption" | "onRecord">) {
  const body = useRef<THREE.Group>(null);
  const spin = useRef<THREE.Group>(null);
  const speed = useRef(0);
  const lastGroove = useRef(0);
  const sheen = useMemo(() => sheenTexture(), []);
  useEffect(() => () => sheen.dispose(), [sheen]);

  useFrame((_, delta) => {
    const { groove, over, flip } = motion.current.deck;
    if (!body.current || !spin.current) return;
    body.current.rotation.x = flip * Math.PI;
    body.current.position.y = DISC_Y + Math.sin(flip * Math.PI) * 3.1;
    // The motor takes a moment to reach its speed and to stop, like a real one.
    speed.current = damp(speed.current, playing && !still ? PLAYING_SPEED : 0, 2.4, delta);
    const travel = groove + over * 0.12;
    const turn = still ? 0 : (travel - lastGroove.current) * Math.PI * 9; // scrolling turns the record too
    lastGroove.current = travel;
    const facing = flip > 0.5 ? -1 : 1; // clockwise on the side that faces up
    if (Math.abs(turn) < 3) spin.current.rotation.y -= facing * (speed.current * Math.min(delta, 0.1) + turn);
  });

  function onClick(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation();
    onRecord(Math.hypot(event.point.x - DISC_CENTER.x, event.point.z - DISC_CENTER.z));
  }

  return (
    <group ref={body} position={[DISC_CENTER.x, DISC_Y, DISC_CENTER.z]}>
      <group ref={spin}>
        <mesh castShadow receiveShadow onClick={onClick} {...HAND}>
          <cylinderGeometry args={[DISC_RADIUS, DISC_RADIUS, 0.05, 128]} />
          <meshStandardMaterial color="#141312" roughness={0.4} />
        </mesh>
        <Face side="A" count={sides.a} caption={caption} up />
        <Face side="B" count={sides.b} caption={caption} up={false} />
      </group>
      {/* The light stays where it is while the grooves turn under it. */}
      {[0.03, -0.03].map((y) => (
        <mesh key={y} rotation-x={y > 0 ? -Math.PI / 2 : Math.PI / 2} position-y={y}>
          <ringGeometry args={[LABEL_RADIUS * 1.03, DISC_RADIUS * 0.985, 128]} />
          <meshBasicMaterial map={sheen} transparent depthWrite={false} blending={THREE.AdditiveBlending} toneMapped={false} />
        </mesh>
      ))}
    </group>
  );
}

const LEVELS = 120;

// A ring of small bars around the platter: how far the needle has come on this side is
// shown in colour, and the bars dance while a song plays. (The player gives no access to
// the sound itself, so the dance follows the beat of a clock, not the music.)
function Levels({ motion, playing, still }: Pick<SceneProps, "motion" | "playing" | "still">) {
  const mesh = useRef<THREE.InstancedMesh>(null);
  const energy = useRef(0);
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const colors = useMemo(() => ({ rest: new THREE.Color("#a99c86"), A: new THREE.Color(RED), B: new THREE.Color(BLUE) }), []);

  useFrame(({ clock }, delta) => {
    if (!mesh.current) return;
    const { groove, side, flip, index } = motion.current.deck;
    energy.current = damp(energy.current, playing && !still ? 1 : 0, 4, delta);
    const time = clock.elapsedTime;
    const done = index < 0 && (flip === 0 || flip === 1) && groove === 0 ? 0 : groove;
    for (let i = 0; i < LEVELS; i++) {
      const angle = (i / LEVELS) * Math.PI * 2 - Math.PI / 2;
      const wave = Math.abs(Math.sin(time * 3.1 + i * 0.55) * Math.sin(time * 1.7 - i * 0.23) + 0.35 * Math.sin(time * 6.3 + i * 1.9));
      const height = 0.025 + energy.current * wave * 0.42;
      dummy.position.set(Math.cos(angle) * PROGRESS_RADIUS, height / 2, Math.sin(angle) * PROGRESS_RADIUS);
      dummy.rotation.y = -angle;
      dummy.scale.set(0.13, height, 0.045);
      dummy.updateMatrix();
      mesh.current.setMatrixAt(i, dummy.matrix);
      mesh.current.setColorAt(i, i / LEVELS < done ? colors[side] : colors.rest);
    }
    mesh.current.instanceMatrix.needsUpdate = true;
    if (mesh.current.instanceColor) mesh.current.instanceColor.needsUpdate = true;
  });

  return (
    <instancedMesh ref={mesh} args={[undefined, undefined, LEVELS]} position={[DISC_CENTER.x, 0.005, DISC_CENTER.z]} frustumCulled={false}>
      <boxGeometry />
      <meshStandardMaterial roughness={0.6} />
    </instancedMesh>
  );
}

const DOTS = 7;

// While nothing has played yet, a trail of dots runs from the needle to the first groove
// and a ring spreads where it will land: "put the needle here".
function Invitation({ inviting, waiting, still }: Pick<SceneProps, "inviting" | "waiting" | "still">) {
  const group = useRef<THREE.Group>(null);
  const ring = useRef<THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>>(null);
  const dots = useRef<(THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial> | null)[]>([]);
  const shown = useRef(0);
  const path = useMemo(
    () =>
      Array.from({ length: DOTS }, (_, i) => {
        const p = stylus(armYaw(lerp(REST_RADIUS - 0.3, GROOVE_OUTER, i / (DOTS - 1))));
        return [p.x, DISC_TOP + 0.02, p.z] as const;
      }),
    [],
  );
  const target = path[DOTS - 1];

  useFrame(({ clock }, delta) => {
    shown.current = damp(shown.current, inviting || waiting ? 1 : 0, 5, delta);
    if (!group.current) return;
    group.current.visible = shown.current > 0.01;
    const t = still ? 0.55 : (clock.elapsedTime % 2.6) / 2.6;
    if (ring.current) {
      const grow = Math.min(1, Math.max(0, (t - 0.45) / 0.55));
      ring.current.scale.setScalar(0.12 + grow * 0.55);
      ring.current.material.opacity = shown.current * (still ? 0.8 : grow > 0 ? 1 - grow : 0);
    }
    dots.current.forEach((dot, i) => {
      const near = 1 - Math.min(1, Math.abs(t / 0.5 - i / (DOTS - 1)) * 3);
      if (dot) dot.material.opacity = shown.current * (waiting ? 0 : still ? 0.6 : 0.18 + 0.82 * Math.max(0, near));
    });
  });

  return (
    <group ref={group}>
      {path.map((p, i) => (
        <mesh key={i} ref={(m) => void (dots.current[i] = m as (typeof dots.current)[number])} position={[p[0], p[1], p[2]]} rotation-x={-Math.PI / 2}>
          <circleGeometry args={[0.045, 20]} />
          <meshBasicMaterial color={RED} transparent depthTest={false} toneMapped={false} />
        </mesh>
      ))}
      <mesh ref={ring} position={[target[0], target[1] + 0.01, target[2]]} rotation-x={-Math.PI / 2}>
        <ringGeometry args={[0.86, 1, 48]} />
        <meshBasicMaterial color="#ff5a48" transparent depthTest={false} toneMapped={false} />
      </mesh>
    </group>
  );
}

function Tonearm({ motion, playing, lifted, inviting, still, sides, onArm }: Pick<Props, "motion" | "playing" | "lifted" | "inviting" | "still" | "sides" | "onArm">) {
  const arm = useRef<THREE.Group>(null);
  const lamp = useRef<THREE.MeshStandardMaterial>(null);
  const cue = useRef(0);
  const beckon = useRef(0);
  const tube = useMemo(() => {
    const curve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(-0.2, 0, 0),
      new THREE.Vector3(0.9, 0, 0),
      new THREE.Vector3(2, 0, -0.16),
      new THREE.Vector3(3, 0, -0.2),
      new THREE.Vector3(ARM_LENGTH - 0.3, 0, -0.03),
    ]);
    return new THREE.TubeGeometry(curve, 48, 0.055, 14);
  }, []);
  useEffect(() => () => tube.dispose(), [tube]);

  useFrame(({ clock }, delta) => {
    const { deck, song } = motion.current;
    if (!arm.current) return;
    cue.current = damp(cue.current, lifted ? 1 : 0, 9, delta);
    beckon.current = damp(beckon.current, inviting && !still ? 1 : 0, 4, delta);

    // The arm starts towards the record and thinks better of it, over and over.
    const beat = (clock.elapsedTime % 2.6) / 2.6;
    const sway = beckon.current * (1 - deck.over) * Math.sin(Math.min(1, beat / 0.62) * Math.PI) ** 2;

    // Within a track the needle also creeps inward as its song goes on.
    const count = deck.side === "A" ? sides.a : sides.b;
    const place = deck.groove * count;
    const rest = Math.min(count, Math.floor(place) + 1) - place;
    const groove = deck.index >= 0 && count > 0 ? (place + rest * 0.85 * song) / count : deck.groove;

    const radius = lerp(REST_RADIUS - sway * 0.34, grooveRadius(groove), deck.over);
    const height = Math.max(deck.lift, cue.current * 0.55) + (deck.lift > 0.5 ? sway * 0.25 : 0);
    // On the record the needle rides the slight warp of the disc.
    const ride = playing && !still && height < 0.05 ? Math.sin(clock.elapsedTime * PLAYING_SPEED) * 0.0016 : 0;
    arm.current.rotation.set(0, armYaw(radius), height * 0.125 + ride, "YXZ");
    if (lamp.current) lamp.current.emissiveIntensity = damp(lamp.current.emissiveIntensity, playing ? 0.9 : 0.05, 6, delta);
  });

  const click = (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation();
    onArm();
  };

  return (
    <group position={[PIVOT.x, 0, PIVOT.z]}>
      <mesh position-y={0.05} castShadow receiveShadow>
        <cylinderGeometry args={[0.72, 0.76, 0.1, 64]} />
        <meshStandardMaterial color="#cfc7b8" metalness={0.75} roughness={0.32} />
      </mesh>
      <mesh position-y={0.3} castShadow>
        <cylinderGeometry args={[0.36, 0.4, 0.46, 48]} />
        <meshStandardMaterial color={INK} roughness={0.42} />
      </mesh>
      <mesh position-y={0.62}>
        <cylinderGeometry args={[0.24, 0.3, 0.2, 48]} />
        <meshStandardMaterial color="#d9d2c4" metalness={0.85} roughness={0.25} />
      </mesh>
      <group ref={arm} position-y={ARM_Y}>
        <mesh geometry={tube} castShadow>
          <meshStandardMaterial color="#d6d0c4" metalness={0.95} roughness={0.2} />
        </mesh>
        {/* Counterweight */}
        <mesh position-x={-0.62} rotation-z={Math.PI / 2} castShadow>
          <cylinderGeometry args={[0.25, 0.25, 0.5, 40]} />
          <meshStandardMaterial color={INK} roughness={0.35} metalness={0.3} />
        </mesh>
        <mesh position-x={-0.35} rotation-z={Math.PI / 2}>
          <cylinderGeometry args={[0.255, 0.255, 0.05, 40]} />
          <meshStandardMaterial color="#cfc7b8" metalness={0.9} roughness={0.25} />
        </mesh>
        {/* Headshell, cartridge and stylus */}
        <group position-x={ARM_LENGTH}>
          <mesh position={[-0.12, -0.05, 0]} castShadow>
            <boxGeometry args={[0.62, 0.07, 0.3]} />
            <meshStandardMaterial color={INK} roughness={0.4} />
          </mesh>
          <mesh position={[0, -0.17, 0]} castShadow>
            <boxGeometry args={[0.36, 0.18, 0.24]} />
            <meshStandardMaterial ref={lamp} color={RED} emissive={RED} emissiveIntensity={0.15} roughness={0.45} />
          </mesh>
          <mesh position={[0.02, -0.33, 0]} rotation-x={Math.PI}>
            <coneGeometry args={[0.035, 0.18, 12]} />
            <meshStandardMaterial color="#e9e4d8" metalness={0.8} roughness={0.2} />
          </mesh>
          <mesh position={[0.02, -0.03, 0.24]} rotation-x={Math.PI / 2}>
            <cylinderGeometry args={[0.018, 0.018, 0.26, 10]} />
            <meshStandardMaterial color="#d6d0c4" metalness={0.9} roughness={0.2} />
          </mesh>
        </group>
        {/* A generous invisible handle, so a finger can hit the arm. */}
        <mesh position={[ARM_LENGTH * 0.62, 0, 0]} onClick={click} {...HAND}>
          <boxGeometry args={[ARM_LENGTH * 0.95, 0.5, 0.8]} />
          <meshBasicMaterial transparent opacity={0} depthWrite={false} />
        </mesh>
      </group>
    </group>
  );
}

const PLINTH = { width: 9, depth: 6.7, height: 0.62 };

function Plinth({ playing }: { playing: boolean }) {
  const box = useMemo(() => new RoundedBoxGeometry(PLINTH.width, PLINTH.height, PLINTH.depth, 6, 0.16), []);
  useEffect(() => () => box.dispose(), [box]);
  const lamp = useRef<THREE.MeshStandardMaterial>(null);
  useFrame((_, delta) => {
    if (lamp.current) lamp.current.emissiveIntensity = damp(lamp.current.emissiveIntensity, playing ? 1.4 : 0, 5, delta);
  });
  const rest = stylus(armYaw(REST_RADIUS));
  // The arm rests on a post halfway along it.
  const post = { x: lerp(PIVOT.x, rest.x, 0.62), z: lerp(PIVOT.z, rest.z, 0.62) };
  return (
    <>
      <mesh geometry={box} position-y={-PLINTH.height / 2} castShadow receiveShadow>
        <meshPhysicalMaterial color="#e3dacb" roughness={0.5} clearcoat={0.35} clearcoatRoughness={0.4} />
      </mesh>
      {[-1, 1].flatMap((x) =>
        [-1, 1].map((z) => (
          <mesh key={`${x}${z}`} position={[x * 3.7, -PLINTH.height - 0.12, z * 2.6]} castShadow>
            <cylinderGeometry args={[0.36, 0.3, 0.26, 32]} />
            <meshStandardMaterial color={INK} roughness={0.6} />
          </mesh>
        )),
      )}
      {/* Platter with its polished rim, mat and spindle */}
      <mesh position={[DISC_CENTER.x, PLATTER_TOP / 2, DISC_CENTER.z]} castShadow receiveShadow>
        <cylinderGeometry args={[2.84, 2.9, PLATTER_TOP, 128]} />
        <meshStandardMaterial color="#cbc3b5" metalness={0.85} roughness={0.28} />
      </mesh>
      <mesh position={[DISC_CENTER.x, PLATTER_TOP + 0.13, DISC_CENTER.z]}>
        <cylinderGeometry args={[0.055, 0.065, 0.28, 24]} />
        <meshStandardMaterial color="#e6e0d4" metalness={0.95} roughness={0.15} />
      </mesh>
      <mesh position={[post.x, 0.24, post.z]} castShadow>
        <cylinderGeometry args={[0.06, 0.08, 0.48, 20]} />
        <meshStandardMaterial color={INK} roughness={0.5} />
      </mesh>
      {/* Power lamp and speed knob */}
      <mesh position={[3.72, 0.03, 2.62]}>
        <cylinderGeometry args={[0.1, 0.1, 0.06, 32]} />
        <meshStandardMaterial ref={lamp} color={RED} emissive={RED} emissiveIntensity={0} roughness={0.35} />
      </mesh>
      <mesh position={[3.05, 0.09, 2.62]} castShadow>
        <cylinderGeometry args={[0.27, 0.29, 0.18, 48]} />
        <meshStandardMaterial color={INK} roughness={0.4} />
      </mesh>
      <mesh position={[3.05, 0.185, 2.5]}>
        <boxGeometry args={[0.035, 0.012, 0.2]} />
        <meshBasicMaterial color="#e9e1d1" />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position-y={-PLINTH.height - 0.25} receiveShadow>
        <planeGeometry args={[60, 60]} />
        <shadowMaterial opacity={0.2} color="#4a3a25" />
      </mesh>
    </>
  );
}

function Pointer() {
  const { gl } = useThree();
  useLayoutEffect(() => {
    // Let a finger scroll the page over the record player.
    gl.domElement.style.touchAction = "pan-y";
    return () => pointAt("")();
  }, [gl]);
  return null;
}

export default function Turntable({ caption, onRecord, onArm, ...scene }: Props) {
  return (
    <Canvas
      camera={{ position: CAM_TOP.pos.toArray(), fov: CAM_TOP.fov, near: 0.5, far: 80 }}
      dpr={[1, 2]}
      shadows="percentage"
      gl={{ antialias: true, alpha: true, toneMapping: THREE.NeutralToneMapping }}
      aria-label="レコードプレーヤー"
      role="img"
    >
      <Pointer />
      <Studio />
      <ambientLight intensity={0.4} />
      <directionalLight
        position={[-5, 11, -3.5]}
        intensity={2}
        color="#fff9f0"
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-radius={7}
        shadow-bias={-0.0004}
        shadow-normalBias={0.03}
        shadow-camera-left={-8}
        shadow-camera-right={8}
        shadow-camera-top={8}
        shadow-camera-bottom={-8}
      />
      <Rig motion={scene.motion} />
      <Plinth playing={scene.playing} />
      <Levels motion={scene.motion} playing={scene.playing} still={scene.still} />
      <Record motion={scene.motion} sides={scene.sides} playing={scene.playing} still={scene.still} caption={caption} onRecord={onRecord} />
      <Invitation inviting={scene.inviting} waiting={scene.waiting} still={scene.still} />
      <Tonearm {...scene} onArm={onArm} />
    </Canvas>
  );
}
