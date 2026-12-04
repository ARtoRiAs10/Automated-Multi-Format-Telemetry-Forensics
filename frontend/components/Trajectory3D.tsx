"use client";

import { Line, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";

export interface TrajectoryPoint {
  t: number;
  x: number;
  y: number;
  z: number;
}

export default function Trajectory3D({ points, progress }: { points: TrajectoryPoint[]; progress: number }) {
  const curve = useMemo(() => {
    if (points.length < 2) return null;
    return new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(p.x, p.y, p.z)));
  }, [points]);

  const linePoints = useMemo(() => (curve ? curve.getPoints(800) : []), [curve]);
  const marker = curve ? curve.getPointAt(Math.min(0.9999, Math.max(0, progress))) : new THREE.Vector3();
  const center = useMemo(() => {
    if (!points.length) return new THREE.Vector3();
    const box = new THREE.Box3().setFromPoints(points.map((p) => new THREE.Vector3(p.x, p.y, p.z)));
    return box.getCenter(new THREE.Vector3());
  }, [points]);

  if (!curve || points.length < 2) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-slate-600">
        Trajectory unavailable — log has no usable lat/lon samples.
      </div>
    );
  }

  return (
    <Canvas camera={{ position: [center.x + 180, center.y + 160, center.z + 180], far: 30000 }} dpr={[1, 2]}>
      <color attach="background" args={["#070c16"]} />
      <ambientLight intensity={0.75} />
      <directionalLight position={[200, 400, 200]} intensity={1.4} />
      <gridHelper args={[6000, 60, "#1e2b42", "#0f172a"]} position={[center.x, -2, center.z]} />
      <Line points={linePoints} color="#38bdf8" lineWidth={2.2} />
      <mesh position={marker}>
        <sphereGeometry args={[9, 20, 20]} />
        <meshStandardMaterial color="#f59e0b" emissive="#f59e0b" emissiveIntensity={0.7} />
      </mesh>
      <mesh position={marker}>
        <sphereGeometry args={[18, 16, 16]} />
        <meshBasicMaterial color="#f59e0b" transparent opacity={0.15} />
      </mesh>
      <Line points={[[marker.x, 0, marker.z], [marker.x, marker.y, marker.z]]} color="#f59e0b" lineWidth={1} dashed dashSize={5} gapSize={4} />
      <OrbitControls enableDamping dampingFactor={0.08} maxPolarAngle={Math.PI / 2.05} />
    </Canvas>
  );
}