import { useEffect, useRef, useState } from "react";
import { HERO_IMAGE } from "../../utils/constants.js";

const TREES = Array.from({ length: 30 }, (_, index) => ({
  x: index * 56 + (index % 3) * 9,
  y: 366 - ((index * 53) % 4) * 5,
  r: 28 + ((index * 37) % 5) * 6,
}));

const WINDOWS = Array.from({ length: 32 }, (_, index) => ({
  x: 1262 + (index % 8) * 38,
  y: 300 + Math.floor(index / 8) * 24,
  lit: (index * 7) % 5 === 0,
}));

const SMOKE = [
  { x: 1168, y: 176, r: 20 },
  { x: 1180, y: 140, r: 28 },
  { x: 1170, y: 102, r: 36 },
  { x: 1192, y: 64, r: 44 },
  { x: 1226, y: 30, r: 46 },
  { x: 1264, y: 8, r: 44 },
];

const CLOUDS = [
  { cx: 300, cy: 90, rx: 260, ry: 40 },
  { cx: 900, cy: 70, rx: 300, ry: 36 },
  { cx: 1350, cy: 130, rx: 240, ry: 34 },
  { cx: 620, cy: 175, rx: 320, ry: 40 },
];

function Parachuter({ x, y, scale }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <path className="scene__chute" d="M-24 0 Q0 -34 24 0 Q12 -6 0 0 Q-12 -6 -24 0 Z" />
      <path className="scene__chute-line" d="M-24 0 L0 30 M24 0 L0 30 M0 -4 L0 30" />
      <circle className="scene__body" cx="0" cy="33" r="3" />
      <rect className="scene__body" x="-2.5" y="35" width="5" height="9" rx="2" />
    </g>
  );
}

function HeroScene() {
  return (
    <svg
      className="scene"
      viewBox="0 0 1600 400"
      preserveAspectRatio="xMaxYMin slice"
      role="presentation"
      focusable="false"
    >
      <defs>
        <linearGradient id="scene-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" className="scene__sky-top" />
          <stop offset="0.6" className="scene__sky-mid" />
          <stop offset="1" className="scene__sky-low" />
        </linearGradient>
        <radialGradient id="scene-smoke" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" className="scene__smoke-core" />
          <stop offset="1" className="scene__smoke-edge" />
        </radialGradient>
        <filter id="scene-blur" x="-20%" y="-50%" width="140%" height="200%">
          <feGaussianBlur stdDeviation="16" />
        </filter>
        <filter id="scene-soft" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="5" />
        </filter>
      </defs>

      <rect width="1600" height="400" fill="url(#scene-sky)" />

      <g filter="url(#scene-blur)">
        {CLOUDS.map((cloud) => (
          <ellipse key={`${cloud.cx}-${cloud.cy}`} className="scene__cloud" {...cloud} />
        ))}
      </g>

      <path
        className="scene__tower"
        d="M690 400 L728 260 Q748 200 734 138 L846 138 Q832 200 852 260 L890 400 Z"
      />
      <ellipse className="scene__tower-rim" cx="790" cy="138" rx="56" ry="8" />

      <g className="scene__plane" transform="translate(560 112) rotate(-8)">
        <path d="M-60 0 L40 -4 L70 0 L40 6 Z" />
        <path d="M-6 0 L-26 -34 L-14 -34 L14 -2 Z" />
        <path d="M-6 2 L-24 34 L-12 34 L14 4 Z" />
        <path d="M-56 0 L-70 -16 L-60 -16 L-40 -2 Z" />
      </g>

      <Parachuter x={880} y={125} scale={1.1} />
      <Parachuter x={1010} y={205} scale={0.9} />
      <Parachuter x={640} y={245} scale={0.8} />

      <rect className="scene__building" x="1235" y="150" width="330" height="250" />
      {WINDOWS.map((window) => (
        <rect
          key={`${window.x}-${window.y}`}
          className={window.lit ? "scene__window scene__window--lit" : "scene__window"}
          x={window.x}
          y={window.y}
          width="20"
          height="14"
        />
      ))}
      <g transform="rotate(-4 1400 220)">
        <rect className="scene__sign" x="1290" y="168" width="230" height="112" rx="3" />
        <text className="scene__sign-text" x="1405" y="238" fontSize="68" textAnchor="middle">
          BGMI
        </text>
        <text className="scene__sign-sub" x="1405" y="266" fontSize="16" textAnchor="middle">
          KRAFTON
        </text>
      </g>

      <path className="scene__line" d="M1182 400 L1192 252 M1218 400 L1208 252" />
      <rect className="scene__tank" x="1176" y="215" width="44" height="38" rx="4" />
      <path className="scene__tank" d="M1172 215 L1198 198 L1224 215 Z" />

      <g filter="url(#scene-soft)">
        {SMOKE.map((puff) => (
          <circle
            key={`dark-${puff.x}-${puff.y}`}
            className="scene__smoke-dark"
            cx={puff.x - 14}
            cy={puff.y + 8}
            r={puff.r + 8}
          />
        ))}
        {SMOKE.map((puff) => (
          <circle key={`core-${puff.x}-${puff.y}`} cx={puff.x} cy={puff.y} r={puff.r} fill="url(#scene-smoke)" />
        ))}
      </g>

      <rect className="scene__trees" x="0" y="368" width="1600" height="32" />
      {TREES.map((tree) => (
        <circle key={tree.x} className="scene__trees" cx={tree.x} cy={tree.y} r={tree.r} />
      ))}
    </svg>
  );
}

export default function PageBackground({ variant = "home" }) {
  const [imageFailed, setImageFailed] = useState(false);
  const [imageLoaded, setImageLoaded] = useState(false);
  const stageRef = useRef(null);
  const safeVariant = variant === "check" ? "check" : "home";
  const imageClass = imageLoaded ? "page-hero__image page-hero__image--loaded" : "page-hero__image";

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) {
      return undefined;
    }

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
    if (reduceMotion.matches || !finePointer.matches) {
      return undefined;
    }

    let frame = 0;
    let targetX = 0;
    let targetY = 0;
    let currentX = 0;
    let currentY = 0;

    const tick = () => {
      currentX += (targetX - currentX) * 0.08;
      currentY += (targetY - currentY) * 0.08;
      stage.style.setProperty("--tilt-x", currentX.toFixed(4));
      stage.style.setProperty("--tilt-y", currentY.toFixed(4));
      const settled = Math.abs(targetX - currentX) < 0.001 && Math.abs(targetY - currentY) < 0.001;
      frame = settled ? 0 : requestAnimationFrame(tick);
    };

    const onMove = (event) => {
      targetX = (event.clientX / window.innerWidth - 0.5) * 2;
      targetY = (event.clientY / window.innerHeight - 0.5) * 2;
      if (!frame) {
        frame = requestAnimationFrame(tick);
      }
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <>
      <div className="page-background" aria-hidden="true">
        <div className="page-background__base" />
        <div className="page-background__grunge" />
      </div>

      <div className={`page-hero page-hero--${safeVariant}`} aria-hidden="true">
        <div className="page-hero__stage" ref={stageRef}>
          <div className="page-hero__tilt">
            <div className="page-hero__drift">
              {imageFailed ? (
                <HeroScene />
              ) : (
                <img
                  className={imageClass}
                  src={HERO_IMAGE}
                  alt=""
                  decoding="async"
                  draggable={false}
                  onLoad={() => setImageLoaded(true)}
                  onError={() => setImageFailed(true)}
                />
              )}
            </div>
          </div>
        </div>
        <div className="page-hero__shade" />
      </div>

      <div className="page-overlay" aria-hidden="true">
        <div className="page-overlay__vignette" />
        <span className="brush brush--top-left" />
        <span className="brush brush--bottom-left" />
        <span className="brush brush--bottom-right" />
        <svg className="page-overlay__defs" width="0" height="0" focusable="false">
          <defs>
            <filter id="brush-rough" x="-10%" y="-30%" width="120%" height="160%">
              <feTurbulence
                type="fractalNoise"
                baseFrequency="0.035 0.12"
                numOctaves="2"
                seed="7"
                result="noise"
              />
              <feDisplacementMap in="SourceGraphic" in2="noise" scale="14" xChannelSelector="R" yChannelSelector="G" />
            </filter>
          </defs>
        </svg>
      </div>
    </>
  );
}