import { useEffect, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Float, MeshDistortMaterial, Sparkles } from '@react-three/drei';
import { Suspense, useRef } from 'react';

const palettes = {
  green: { core: '#8bcfa0', glow: '#3f9b62', accent: '#c3e6a6' },
  blue: { core: '#9ac7e8', glow: '#528fbe', accent: '#d4e9ff' },
  amber: { core: '#e7c38d', glow: '#be8744', accent: '#f7e3bd' },
  purple: { core: '#c1a8e5', glow: '#8866b3', accent: '#e5d7ff' },
};

function OrbScene({ palette, reducedMotion, speaking }) {
  const core = useRef(null);
  const orbitA = useRef(null);
  const orbitB = useRef(null);

  useFrame((_, delta) => {
    if (reducedMotion) return;
    const pace = speaking ? 1.45 : 1;
    if (core.current) core.current.rotation.y += delta * 0.24 * pace;
    if (orbitA.current) orbitA.current.rotation.z += delta * 0.2 * pace;
    if (orbitB.current) orbitB.current.rotation.x -= delta * 0.14 * pace;
  });

  return (
    <>
      <ambientLight intensity={1.2} />
      <pointLight position={[2, 2, 3]} intensity={18} color={palette.accent} />
      <pointLight position={[-2, -1, 1]} intensity={7} color={palette.glow} />
      <Float speed={reducedMotion ? 0 : 1.25} floatIntensity={reducedMotion ? 0 : 0.18} rotationIntensity={0.12}>
        <mesh ref={core}>
          <icosahedronGeometry args={[0.58, 2]} />
          <MeshDistortMaterial
            color={palette.core}
            emissive={palette.glow}
            emissiveIntensity={speaking ? 0.48 : 0.28}
            roughness={0.24}
            metalness={0.32}
            distort={0.2}
            speed={reducedMotion ? 0 : speaking ? 2.5 : 1.25}
          />
        </mesh>
      </Float>
      <mesh ref={orbitA} rotation={[0.75, 0.3, -0.42]}>
        <torusGeometry args={[0.88, 0.012, 8, 96]} />
        <meshBasicMaterial color={palette.glow} transparent opacity={0.72} />
      </mesh>
      <mesh ref={orbitB} rotation={[-0.62, 0.45, 0.52]}>
        <torusGeometry args={[0.99, 0.008, 8, 96]} />
        <meshBasicMaterial color={palette.accent} transparent opacity={0.42} />
      </mesh>
      <Sparkles count={18} scale={2.15} size={2} speed={reducedMotion ? 0 : 0.24} color={palette.accent} />
    </>
  );
}

export default function AgentOrb({ color = 'green', size = 'large', speaking = false }) {
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReducedMotion(query.matches);
    update();
    query.addEventListener?.('change', update);
    return () => query.removeEventListener?.('change', update);
  }, []);

  const palette = palettes[color] || palettes.green;

  return (
    <div className={`agent-orb agent-orb-${size} ${color}${speaking ? ' agent-orb-speaking' : ''}`} aria-hidden="true">
      <span className="agent-orb-halo" />
      <Canvas
        camera={{ position: [0, 0, 3.2], fov: 38 }}
        dpr={[1, 1.5]}
        frameloop={reducedMotion ? 'demand' : 'always'}
        gl={{ alpha: true, antialias: false, powerPreference: 'low-power' }}
      >
        <Suspense fallback={null}>
          <OrbScene palette={palette} reducedMotion={reducedMotion} speaking={speaking} />
        </Suspense>
      </Canvas>
      <span className="agent-orb-core-fallback" />
    </div>
  );
}
