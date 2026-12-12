// Interactive Three.js 4D Chronological Timeline Promenade viewer for Vanished Landmarks.
// Renders landmarks chronologically along a sweeping curved travertine promenade with
// circular monument plinths, a brass timeline rail, procedural golden-hour & twilight atmosphere dome,
// PMREM environment reflections, smooth camera flights, Orbit and Walk Timeline modes.
import { buildScenery, harbour } from './scenery.js';
import * as THREE from '../vendor/three.mjs';
import { disposeModel, loadPartModel } from './gltf-loader.js';
import { PieceStreamer, fogDensityForDistance, profileFromEnvironment } from './piece-budget.js';
import { createPlateOverlay } from './plate-layout.js';
import {
  buildTimelineLayout,
  modelYaw,
  planMonumentFocus,
  planOverview,
  PLINTH_RADIUS,
  PROMENADE_RADIUS,
  PROMENADE_SPAN_RAD,
  spinePointAt,
  WALKWAY_HALF_WIDTH,
} from './timeline.js';

const SUN_DIR_GOLDEN = new THREE.Vector3(0.68, 0.34, 0.65).normalize();
const SUN_DIR_DUSK = new THREE.Vector3(-0.62, 0.16, 0.77).normalize();

const SKY_THEMES = {
  golden: {
    zenith: new THREE.Color(0x4b74a8),
    mid: new THREE.Color(0xc9b8a4),
    horizon: new THREE.Color(0xf4c88f),
    ground: new THREE.Color(0x9a8b78),
    sunColor: new THREE.Color(0xfff0d4),
    fogColor: new THREE.Color(0xe6d3b8),
    fogDensity: 0.00105,
    hemiSky: 0x9ec0e8,
    hemiGround: 0x6b5c49,
    hemiIntensity: 0.72,
    sunLightColor: 0xffe0b2,
    sunIntensity: 2.85,
    rimColor: 0x9fc2e6,
    rimIntensity: 0.55,
    exposure: 1.04,
    beaconEmissive: 0.35,
  },
  dusk: {
    zenith: new THREE.Color(0x0c1528),
    mid: new THREE.Color(0x28385a),
    horizon: new THREE.Color(0xb86f58),
    ground: new THREE.Color(0x1f222c),
    sunColor: new THREE.Color(0xff9c6b),
    fogColor: new THREE.Color(0x242d42),
    fogDensity: 0.00135,
    hemiSky: 0x5c75a8,
    hemiGround: 0x262120,
    hemiIntensity: 0.68,
    sunLightColor: 0xffa66e,
    sunIntensity: 1.25,
    rimColor: 0x5b7bb5,
    rimIntensity: 0.5,
    exposure: 1.14,
    beaconEmissive: 1.35,
  },
};

function createSkyDomeMaterial(theme, sunDir) {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    uniforms: {
      uZenith: { value: theme.zenith.clone() },
      uMid: { value: theme.mid.clone() },
      uHorizon: { value: theme.horizon.clone() },
      uGround: { value: theme.ground.clone() },
      uSunColor: { value: theme.sunColor.clone() },
      uSunDir: { value: sunDir.clone() },
    },
    vertexShader: `
      varying vec3 vWorldDir;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldDir = normalize(position);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uZenith;
      uniform vec3 uMid;
      uniform vec3 uHorizon;
      uniform vec3 uGround;
      uniform vec3 uSunColor;
      uniform vec3 uSunDir;
      varying vec3 vWorldDir;
      void main() {
        vec3 dir = normalize(vWorldDir);
        float h = dir.y;
        vec3 col;
        if (h >= 0.0) {
          float t1 = smoothstep(0.0, 0.24, h);
          float t2 = smoothstep(0.18, 0.85, h);
          col = mix(uHorizon, uMid, t1);
          col = mix(col, uZenith, t2);
        } else {
          col = mix(uHorizon, uGround, smoothstep(0.0, -0.22, h));
        }
        float sunAmt = max(dot(dir, normalize(uSunDir)), 0.0);
        col += uSunColor * pow(sunAmt, 14.0) * 0.28;
        col += uSunColor * pow(sunAmt, 180.0) * 0.65;
        gl_FragColor = vec4(col, 1.0);
      }
    `,
  });
}

function buildEnvironmentTexture(pmrem, theme, sunDir) {
  const envScene = new THREE.Scene();
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(40, 24, 16),
    createSkyDomeMaterial(theme, sunDir),
  );
  envScene.add(dome);
  // Subtle warm architectural reflector cards for crisp specular highlights on glass & bronze
  const cardGeo = new THREE.PlaneGeometry(14, 8);
  const keyCard = new THREE.Mesh(
    cardGeo,
    new THREE.MeshBasicMaterial({ color: theme.sunColor, side: THREE.DoubleSide }),
  );
  keyCard.position.copy(sunDir).multiplyScalar(18);
  keyCard.lookAt(0, 0, 0);
  envScene.add(keyCard);

  const fillCard = new THREE.Mesh(
    cardGeo,
    new THREE.MeshBasicMaterial({ color: theme.hemiSky, side: THREE.DoubleSide }),
  );
  fillCard.position.set(-sunDir.x * 16, 12, -sunDir.z * 16);
  fillCard.lookAt(0, 0, 0);
  envScene.add(fillCard);

  const rt = pmrem.fromScene(envScene, 0.035);
  dome.geometry.dispose();
  dome.material.dispose();
  cardGeo.dispose();
  keyCard.material.dispose();
  fillCard.material.dispose();
  return rt.texture;
}

export function buildArcRibbonGeometry(innerR, outerR, startAngle, endAngle, segments, y) {
  const positions = [];
  const normals = [];
  const uvs = [];
  const indices = [];
  for (let i = 0; i <= segments; i++) {
    const u = i / segments;
    const a = startAngle + (endAngle - startAngle) * u;
    const s = Math.sin(a);
    const c = Math.cos(a);
    // inner point
    positions.push(s * innerR, y, PROMENADE_RADIUS - c * innerR);
    normals.push(0, 1, 0);
    uvs.push(u * 24, 0);
    // outer point
    positions.push(s * outerR, y, PROMENADE_RADIUS - c * outerR);
    normals.push(0, 1, 0);
    uvs.push(u * 24, 1);

    if (i < segments) {
      const base = i * 2;
      indices.push(base, base + 2, base + 1);
      indices.push(base + 1, base + 2, base + 3);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(positions), 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(normals), 3));
  geo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(uvs), 2));
  geo.setIndex(indices);
  return geo;
}

const MAX_ORBIT_RADIUS = 640;
const MAX_OVERVIEW_RADIUS = 560;

export function createTimelineViewer({ container, plateLayer, onSelect }) {
  const scene = new THREE.Scene();
  scene.add(buildScenery());
  scene.fog = new THREE.FogExp2(SKY_THEMES.golden.fogColor.getHex(), SKY_THEMES.golden.fogDensity);
  let fogBase = SKY_THEMES.golden.fogDensity;
  let orbitMaxRadius = MAX_ORBIT_RADIUS;

  const camera = new THREE.PerspectiveCamera(44, 16 / 9, 0.5, 2800);
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  // Device caps: pixel ratio, shadow map, texture size and how many monuments may be resident at once.
  const profile = profileFromEnvironment(window);
  renderer.setPixelRatio(profile.pixelRatio);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = SKY_THEMES.golden.exposure;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.domElement.tabIndex = 0;
  renderer.domElement.setAttribute('aria-label', 'Landmark viewer. Drag to orbit. Pinch, scroll or press plus and minus to zoom.');
  container.appendChild(renderer.domElement);

  // Sky dome & PMREM environment reflections
  const skyMat = createSkyDomeMaterial(SKY_THEMES.golden, SUN_DIR_GOLDEN);
  const skyDome = new THREE.Mesh(new THREE.SphereGeometry(1500, 32, 20), skyMat);
  scene.add(skyDome);

  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();
  const envGolden = buildEnvironmentTexture(pmrem, SKY_THEMES.golden, SUN_DIR_GOLDEN);
  const envDusk = buildEnvironmentTexture(pmrem, SKY_THEMES.dusk, SUN_DIR_DUSK);
  scene.environment = envGolden;

  // Lighting: warm golden-hour key sun + cool sky hemisphere bounce + opposing rim fill
  const hemi = new THREE.HemisphereLight(
    SKY_THEMES.golden.hemiSky,
    SKY_THEMES.golden.hemiGround,
    SKY_THEMES.golden.hemiIntensity,
  );
  scene.add(hemi);

  const sun = new THREE.DirectionalLight(SKY_THEMES.golden.sunLightColor, SKY_THEMES.golden.sunIntensity);
  sun.castShadow = true;
  sun.shadow.mapSize.set(profile.shadowMapSize, profile.shadowMapSize);
  const shadowSpan = 105;
  sun.shadow.camera.left = -shadowSpan;
  sun.shadow.camera.right = shadowSpan;
  sun.shadow.camera.top = shadowSpan;
  sun.shadow.camera.bottom = -shadowSpan;
  sun.shadow.camera.near = 20;
  sun.shadow.camera.far = 520;
  sun.shadow.bias = -0.00035;
  sun.shadow.normalBias = 0.04;
  scene.add(sun);
  scene.add(sun.target);

  const rim = new THREE.DirectionalLight(SKY_THEMES.golden.rimColor, SKY_THEMES.golden.rimIntensity);
  rim.position.set(-180, 95, -140);
  scene.add(rim);

  // Architectural museum grounds & sweeping curved chronological promenade
  const groundMat = harbour(skyMat.uniforms.uHorizon);
  const stillWater = window.matchMedia('(prefers-reduced-motion: reduce)');
  const ground = new THREE.Mesh(new THREE.CircleGeometry(1450, 72), groundMat);
  ground.rotation.x = -Math.PI / 2;
  ground.position.set(0, -0.78, PROMENADE_RADIUS * 0.45);
  ground.receiveShadow = true;
  scene.add(ground);

  // Subtle compass basin inside the crescent arc (reflective dark slate architectural courtyard)
  const innerCourt = new THREE.Mesh(
    new THREE.CircleGeometry(PROMENADE_RADIUS - 48, 64),
    new THREE.MeshStandardMaterial({ color: 0x3b444f, roughness: 0.36, metalness: 0.18 }),
  );
  innerCourt.rotation.x = -Math.PI / 2;
  innerCourt.position.set(0, -0.74, PROMENADE_RADIUS);
  innerCourt.receiveShadow = true;
  scene.add(innerCourt);

  const courtRim = new THREE.Mesh(
    new THREE.RingGeometry(PROMENADE_RADIUS - 49.5, PROMENADE_RADIUS - 47.5, 96),
    new THREE.MeshStandardMaterial({ color: 0xc59a47, roughness: 0.3, metalness: 0.8 }),
  );
  courtRim.rotation.x = -Math.PI / 2;
  courtRim.position.set(0, -0.71, PROMENADE_RADIUS);
  scene.add(courtRim);

  // Sweeping promenade terrace deck (covers inner & outer monument bands)
  const halfSpan = PROMENADE_SPAN_RAD * 0.5 + 0.085;
  const terraceGeo = buildArcRibbonGeometry(
    PROMENADE_RADIUS - 47,
    PROMENADE_RADIUS + 47,
    -halfSpan,
    halfSpan,
    96,
    -0.68,
  );
  const terrace = new THREE.Mesh(
    terraceGeo,
    new THREE.MeshStandardMaterial({ color: 0x939c71, roughness: 0.86, metalness: 0.04 }),
  );
  terrace.receiveShadow = true;
  scene.add(terrace);

  // Central travertine promenade walkway
  const walkwayGeo = buildArcRibbonGeometry(
    PROMENADE_RADIUS - WALKWAY_HALF_WIDTH,
    PROMENADE_RADIUS + WALKWAY_HALF_WIDTH,
    -halfSpan,
    halfSpan,
    96,
    -0.60,
  );
  const walkway = new THREE.Mesh(
    walkwayGeo,
    new THREE.MeshStandardMaterial({ color: 0xe6dccb, roughness: 0.78, metalness: 0.03 }),
  );
  walkway.receiveShadow = true;
  scene.add(walkway);

  // Honed dark-slate edging curbs flanking the walkway
  const curbMat = new THREE.MeshStandardMaterial({ color: 0x43474e, roughness: 0.72, metalness: 0.12 });
  for (const offset of [-WALKWAY_HALF_WIDTH - 0.65, WALKWAY_HALF_WIDTH + 0.65]) {
    const curb = new THREE.Mesh(
      buildArcRibbonGeometry(
        PROMENADE_RADIUS + offset - 0.55,
        PROMENADE_RADIUS + offset + 0.55,
        -halfSpan,
        halfSpan,
        96,
        -0.55,
      ),
      curbMat,
    );
    curb.receiveShadow = true;
    scene.add(curb);
  }

  // Sweeping continuous brushed-brass chronological timeline rail down the center of the promenade
  const railPts = [];
  for (let i = 0; i <= 72; i++) {
    const sp = spinePointAt(i / 72);
    railPts.push(new THREE.Vector3(sp.x, -0.34, sp.z));
  }
  const brassRailMat = new THREE.MeshStandardMaterial({
    color: 0xd6aa4f,
    roughness: 0.24,
    metalness: 0.86,
    emissive: 0x3b2808,
    emissiveIntensity: 0.22,
  });
  const mainRail = new THREE.Mesh(
    new THREE.TubeGeometry(new THREE.CatmullRomCurve3(railPts), 140, 0.24, 10, false),
    brassRailMat,
  );
  mainRail.castShadow = true;
  mainRail.receiveShadow = true;
  scene.add(mainRail);

  // Subtle brass parallel runner strips
  for (const rOff of [-1.25, 1.25]) {
    const strip = new THREE.Mesh(
      buildArcRibbonGeometry(
        PROMENADE_RADIUS + rOff - 0.12,
        PROMENADE_RADIUS + rOff + 0.12,
        -halfSpan + 0.02,
        halfSpan - 0.02,
        96,
        -0.57,
      ),
      brassRailMat,
    );
    scene.add(strip);
  }

  // Shared plinth materials
  const slateBaseMat = new THREE.MeshStandardMaterial({ color: 0x3c4047, roughness: 0.74, metalness: 0.14 });
  const travertineBuiltMat = new THREE.MeshStandardMaterial({ color: 0xe3d8c5, roughness: 0.72, metalness: 0.04 });
  const travertineOpenMat = new THREE.MeshStandardMaterial({ color: 0xcfc4b0, roughness: 0.84, metalness: 0.04 });
  const selectionRingMat = new THREE.MeshStandardMaterial({
    color: 0xf4c259,
    emissive: 0xd4962c,
    emissiveIntensity: 0.8,
    roughness: 0.2,
    metalness: 0.88,
  });

  // Selection highlight ring that glides beneath the currently selected monument
  const selectionRing = new THREE.Mesh(
    new THREE.TorusGeometry(PLINTH_RADIUS + 0.55, 0.22, 10, 64),
    selectionRingMat,
  );
  selectionRing.rotation.x = Math.PI / 2;
  selectionRing.visible = false;
  scene.add(selectionRing);

  // Dynamic state
  let timeline = null;
  let mode = 'orbit';
  let dusk = false;
  let selectedId = null;
  let focusedId = null;
  let automaticFrame = false;

  const target = new THREE.Vector3(0, 12, 0);
  let sphRadius = 64;
  let sphTheta = 0.45;
  let sphPhi = 1.18;

  // Smooth camera flight state
  let flight = null;

  // Walk Timeline mode state
  const walkPos = new THREE.Vector3(0, 2.4, 0);
  let walkYaw = 0;
  let walkPitch = 0.09;

  const monumentEntries = new Map();
  const builtGroups = new Map();
  const openPedestals = new Map();
  const plateEls = new Map();
  const eraMilepostEls = [];
  const duskLanternMats = [];
  const pickTargets = [];
  const keys = new Set();

  function updateSunFrustum(centerVec) {
    const dir = dusk ? SUN_DIR_DUSK : SUN_DIR_GOLDEN;
    sun.target.position.set(centerVec.x, 0, centerVec.z);
    sun.position.set(
      centerVec.x + dir.x * 220,
      dir.y * 220,
      centerVec.z + dir.z * 220,
    );
    sun.target.updateMatrixWorld();
  }

  let streamDirty = true;
  let streamClock = 0;

  function syncCamera() {
    streamDirty = true;
    // Thin the haze when pulled far back so the far end of the arc is not lost in it; it never gets
    // thicker than the sky theme's own fog.
    scene.fog.density = mode === 'orbit'
      ? fogDensityForDistance(fogBase, sphRadius + 250, { minVisibility: 0.6 })
      : fogBase;
    if (mode === 'orbit') {
      const sinP = Math.sin(sphPhi);
      camera.position.set(
        target.x + sphRadius * sinP * Math.sin(sphTheta),
        Math.max(1.8, target.y + sphRadius * Math.cos(sphPhi)),
        target.z + sphRadius * sinP * Math.cos(sphTheta),
      );
      camera.lookAt(target);
      updateSunFrustum(target);
    } else {
      camera.position.copy(walkPos);
      const look = new THREE.Vector3(
        walkPos.x + Math.sin(walkYaw) * Math.cos(walkPitch) * 24,
        walkPos.y + Math.sin(walkPitch) * 24,
        walkPos.z + Math.cos(walkYaw) * Math.cos(walkPitch) * 24,
      );
      camera.lookAt(look);
      updateSunFrustum(walkPos);
    }
  }

  function startFlight(toTarget, toRadius, toTheta, toPhi, durationMs = 780) {
    mode = 'orbit';
    // Shortest angular delta for theta
    let dTheta = ((toTheta - sphTheta + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      flight = null;
      target.copy(toTarget);
      sphRadius = toRadius;
      sphTheta = toTheta;
      sphPhi = toPhi;
      syncCamera();
      return;
    }
    flight = {
      start: performance.now(),
      duration: durationMs,
      fromTarget: target.clone(),
      toTarget: toTarget.clone(),
      fromRadius: sphRadius,
      toRadius,
      fromTheta: sphTheta,
      toTheta: sphTheta + dTheta,
      fromPhi: sphPhi,
      toPhi,
    };
  }

  function setLighting(isDusk) {
    dusk = Boolean(isDusk);
    const theme = dusk ? SKY_THEMES.dusk : SKY_THEMES.golden;
    const dir = dusk ? SUN_DIR_DUSK : SUN_DIR_GOLDEN;

    groundMat.uniforms.dusk.value = dusk ? 1 : 0;
    skyMat.uniforms.uZenith.value.copy(theme.zenith);
    skyMat.uniforms.uMid.value.copy(theme.mid);
    skyMat.uniforms.uHorizon.value.copy(theme.horizon);
    skyMat.uniforms.uGround.value.copy(theme.ground);
    skyMat.uniforms.uSunColor.value.copy(theme.sunColor);
    skyMat.uniforms.uSunDir.value.copy(dir);

    scene.fog.color.copy(theme.fogColor);
    fogBase = theme.fogDensity;
    scene.fog.density = theme.fogDensity;
    scene.environment = dusk ? envDusk : envGolden;

    hemi.color.setHex(theme.hemiSky);
    hemi.groundColor.setHex(theme.hemiGround);
    hemi.intensity = theme.hemiIntensity;

    sun.color.setHex(theme.sunLightColor);
    sun.intensity = theme.sunIntensity;
    rim.color.setHex(theme.rimColor);
    rim.intensity = theme.rimIntensity;
    renderer.toneMappingExposure = theme.exposure;

    brassRailMat.emissiveIntensity = dusk ? 0.55 : 0.2;
    for (const m of duskLanternMats) {
      m.emissiveIntensity = theme.beaconEmissive;
    }
    syncCamera();
  }

  function resize() {
    const w = Math.max(1, container.clientWidth);
    const h = Math.max(320, container.clientHeight);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    if (automaticFrame && mode === 'orbit') {
      if (focusedId) focusMonument(focusedId, { instant: true });
      else focusOverview({ instant: true });
    }
  }

  function makePlate(entry) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'maker-plate';
    btn.dataset.id = entry.id;
    btn.dataset.short = entry.shortName || entry.id.toUpperCase();
    const eraTag = document.createElement('span');
    eraTag.className = 'plate-era';
    eraTag.textContent = `${entry.yearLabel} · ${entry.era.label}`;
    const titleSpan = document.createElement('span');
    titleSpan.className = 'plate-title';
    titleSpan.textContent = entry.shortName;
    const makerSpan = document.createElement('span');
    makerSpan.className = 'plate-maker';
    makerSpan.textContent = entry.builder ? `Reconstructed by ${entry.builder}` : 'Archive reconstruction';
    btn.append(eraTag, titleSpan, makerSpan);
    btn.classList.toggle('is-selected', entry.id === selectedId);
    btn.addEventListener('click', () => onSelect?.(entry.id));
    plateLayer.appendChild(btn);
    return btn;
  }

  function makeEraLabel(eraSpan, worldPos) {
    const div = document.createElement('button');
    div.type = 'button';
    div.className = 'era-milepost-label';
    div.style.setProperty('--era-color', eraSpan.colorHex);
    div.dataset.short = eraSpan.label;
    const title = document.createElement('span');
    title.className = 'era-milepost-title';
    title.textContent = eraSpan.label;
    const sub = document.createElement('span');
    sub.className = 'era-milepost-range';
    sub.textContent = eraSpan.rangeLabel;
    div.append(title, sub);
    div.addEventListener('click', () => {
      if (eraSpan.firstId) onSelect?.(eraSpan.firstId);
    });
    plateLayer.appendChild(div);
    eraMilepostEls.push({ el: div, pos: worldPos.clone() });
  }

  function addCircularPlinth(entry) {
    const group = new THREE.Group();
    group.position.set(entry.position.x, 0, entry.position.z);

    // Tier 1: Wide honed slate base ring
    const base = new THREE.Mesh(
      new THREE.CylinderGeometry(PLINTH_RADIUS + 0.85, PLINTH_RADIUS + 1.4, 0.42, 48),
      slateBaseMat,
    );
    base.position.y = -0.52;
    base.receiveShadow = true;
    base.castShadow = true;
    group.add(base);

    // Tier 2: Circular travertine monument podium (flush at Y = 0.0 so glTF models ground perfectly)
    const deck = new THREE.Mesh(
      new THREE.CylinderGeometry(PLINTH_RADIUS - 0.1, PLINTH_RADIUS + 0.3, 0.32, 48),
      entry.built ? travertineBuiltMat : travertineOpenMat,
    );
    deck.position.y = -0.16;
    deck.receiveShadow = true;
    deck.castShadow = true;
    deck.userData = { id: entry.id, kind: entry.built ? 'built' : 'open' };
    group.add(deck);
    pickTargets.push(deck);

    // Subtle brass perimeter inlay ring
    const brassRing = new THREE.Mesh(
      new THREE.TorusGeometry(PLINTH_RADIUS - 0.2, 0.11, 8, 48),
      brassRailMat,
    );
    brassRing.rotation.x = Math.PI / 2;
    brassRing.position.y = 0.01;
    group.add(brassRing);

    // Era-coded bronze lantern bollard on the walkway-facing edge of the plinth
    const lanternMat = new THREE.MeshStandardMaterial({
      color: 0xffd584,
      emissive: 0xffb347,
      emissiveIntensity: dusk ? SKY_THEMES.dusk.beaconEmissive : SKY_THEMES.golden.beaconEmissive,
      roughness: 0.22,
    });
    duskLanternMats.push(lanternMat);

    const inwardX = -entry.spine.radX * entry.side;
    const inwardZ = -entry.spine.radZ * entry.side;
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.28, 1.35, 12), slateBaseMat);
    post.position.set(inwardX * (PLINTH_RADIUS - 1.1), 0.68, inwardZ * (PLINTH_RADIUS - 1.1));
    post.castShadow = true;
    group.add(post);

    const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.28, 12, 10), lanternMat);
    lamp.position.set(inwardX * (PLINTH_RADIUS - 1.1), 1.48, inwardZ * (PLINTH_RADIUS - 1.1));
    group.add(lamp);

    // Brass spur rail linking the central timeline rail straight to this circular plinth
    const pStart = new THREE.Vector3(entry.spine.x, -0.34, entry.spine.z);
    const pEnd = new THREE.Vector3(
      entry.position.x + inwardX * (PLINTH_RADIUS + 0.6),
      -0.34,
      entry.position.z + inwardZ * (PLINTH_RADIUS + 0.6),
    );
    const spurCurve = new THREE.CatmullRomCurve3([pStart, pEnd]);
    const spur = new THREE.Mesh(new THREE.TubeGeometry(spurCurve, 8, 0.12, 8, false), brassRailMat);
    scene.add(spur);

    scene.add(group);
    return { group, deck };
  }

  function addOpenSurveyPedestal(entry) {
    const g = new THREE.Group();
    g.position.set(entry.position.x, 0, entry.position.z);
    g.rotation.y = entry.facingYaw;

    const eraCol = entry.era.colorInt;
    const glassMat = new THREE.MeshStandardMaterial({
      color: eraCol,
      roughness: 0.22,
      metalness: 0.15,
      transparent: true,
      opacity: 0.16,
      depthWrite: false,
    });
    const wireMat = new THREE.LineBasicMaterial({
      color: eraCol,
      transparent: true,
      opacity: 0.55,
    });

    // Stepped translucent architectural survey prism & crown ring
    const bodyH = entry.tier === 'showcase' ? 14.5 : entry.tier === 'standard' ? 11.5 : 8.5;
    const baseCyl = new THREE.Mesh(new THREE.CylinderGeometry(8.8, 9.8, 1.4, 24), glassMat);
    baseCyl.position.y = 0.7;
    g.add(baseCyl);

    const surveyCyl = new THREE.Mesh(new THREE.CylinderGeometry(6.2, 7.4, bodyH, 24, 1, true), glassMat);
    surveyCyl.position.y = 1.4 + bodyH * 0.5;
    g.add(surveyCyl);

    const edges = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.CylinderGeometry(6.2, 7.4, bodyH, 12)),
      wireMat,
    );
    edges.position.y = 1.4 + bodyH * 0.5;
    g.add(edges);

    const crownRing = new THREE.Mesh(
      new THREE.TorusGeometry(6.3, 0.12, 8, 36),
      new THREE.MeshStandardMaterial({ color: eraCol, roughness: 0.3, metalness: 0.75 }),
    );
    crownRing.rotation.x = Math.PI / 2;
    crownRing.position.y = 1.4 + bodyH;
    g.add(crownRing);

    // Invisible click target covering the survey pedestal
    const hit = new THREE.Mesh(
      new THREE.CylinderGeometry(10.5, 10.5, bodyH + 2, 16),
      new THREE.MeshBasicMaterial({ visible: false }),
    );
    hit.position.y = (bodyH + 2) * 0.5;
    hit.userData = { id: entry.id, kind: 'open' };
    g.add(hit);
    pickTargets.push(hit);

    scene.add(g);
    return { group: g, glassMat, wireMat, height: bodyH + 2 };
  }

  function addEraMileposts(eraSpans) {
    for (const span of eraSpans) {
      if (!span.count) continue;
      const sp = spinePointAt(span.startT);
      const col = span.colorInt;

      // Low architectural travertine & bronze era stela on the inner walkway edge
      const stelaGroup = new THREE.Group();
      const offsetX = -sp.radX * (WALKWAY_HALF_WIDTH + 2.2);
      const offsetZ = -sp.radZ * (WALKWAY_HALF_WIDTH + 2.2);
      stelaGroup.position.set(sp.x + offsetX, -0.58, sp.z + offsetZ);
      stelaGroup.rotation.y = Math.atan2(sp.radX, sp.radZ);

      const pillar = new THREE.Mesh(
        new THREE.BoxGeometry(1.1, 4.4, 0.55),
        new THREE.MeshStandardMaterial({ color: 0xe2d6c2, roughness: 0.72 }),
      );
      pillar.position.y = 2.2;
      pillar.castShadow = true;
      stelaGroup.add(pillar);

      const cap = new THREE.Mesh(
        new THREE.BoxGeometry(1.35, 0.35, 0.75),
        new THREE.MeshStandardMaterial({ color: col, roughness: 0.3, metalness: 0.72 }),
      );
      cap.position.y = 4.55;
      stelaGroup.add(cap);

      scene.add(stelaGroup);
      makeEraLabel(span, new THREE.Vector3(sp.x + offsetX, 5.4, sp.z + offsetZ));
    }
  }

  function selectItem(id) {
    selectedId = id;
    const entry = timeline?.byId.get(id);
    if (entry) {
      selectionRing.position.set(entry.position.x, 0.08, entry.position.z);
      selectionRing.visible = true;
    } else {
      selectionRing.visible = false;
    }
    for (const [k, el] of plateEls.entries()) {
      el.classList.toggle('is-selected', k === id);
    }
    for (const [k, ped] of openPedestals.entries()) {
      const sel = k === id;
      ped.glassMat.opacity = sel ? 0.38 : 0.16;
      ped.wireMat.opacity = sel ? 0.96 : 0.52;
    }
  }

  function focusMonument(id, { instant = false } = {}) {
    const entry = timeline?.byId.get(id);
    if (!entry) return;
    focusedId = id;
    automaticFrame = true;
    const plan = planMonumentFocus(entry, {
      aspect: camera.aspect, fovDeg: camera.fov, bottomInset: hudInset(),
      topInset: entry.built ? 54 / Math.max(320, container.clientHeight) : 0,
    });
    const destTarget = new THREE.Vector3(plan.target.x, plan.target.y, plan.target.z);
    const { radius: destRadius, theta: destTheta, phi: destPhi } = plan;
    if (instant) {
      flight = null;
      mode = 'orbit';
      target.copy(destTarget);
      sphRadius = destRadius;
      sphTheta = destTheta;
      sphPhi = destPhi;
      syncCamera();
    } else {
      startFlight(destTarget, destRadius, destTheta, destPhi, 820);
    }
  }

  // Share of the canvas height hidden behind the caption card at the bottom of the stage.
  function hudInset() {
    const hud = container.parentElement?.querySelector('.stage-hud');
    const canvasRect = renderer.domElement.getBoundingClientRect();
    if (!hud || !canvasRect.height) return 0;
    const top = hud.getBoundingClientRect().top;
    return THREE.MathUtils.clamp((canvasRect.bottom - top) / canvasRect.height + 0.02, 0, 0.45);
  }

  function focusOverview({ instant = false } = {}) {
    focusedId = null;
    automaticFrame = true;
    // Landscape keeps the view across the crescent; an upright phone looks along the arc instead so
    // that both ends fit (see planOverview in timeline.js).
    const plan = planOverview({ aspect: camera.aspect, fovDeg: camera.fov, maxRadius: MAX_OVERVIEW_RADIUS, bottomInset: hudInset() });
    const destTarget = new THREE.Vector3(plan.target.x, plan.target.y, plan.target.z);
    const destRadius = plan.radius;
    const destTheta = plan.theta;
    const destPhi = plan.phi;
    orbitMaxRadius = Math.max(MAX_ORBIT_RADIUS, destRadius * 1.15);
    if (instant) {
      flight = null;
      mode = 'orbit';
      target.copy(destTarget);
      sphRadius = destRadius;
      sphTheta = destTheta;
      sphPhi = destPhi;
      syncCamera();
    } else {
      startFlight(destTarget, destRadius, destTheta, destPhi, 900);
    }
  }

  function setMode(nextMode) {
    flight = null;
    mode = nextMode === 'walk' ? 'walk' : 'orbit';
    if (mode === 'walk') {
      focusedId = null;
      automaticFrame = false;
      // Place visitor on the golden promenade right beside the selected landmark, facing chronologically
      const entry = timeline?.byId.get(selectedId) ?? timeline?.ordered.find((e) => e.built) ?? timeline?.ordered[0];
      if (entry) {
        walkPos.set(entry.spine.x - entry.spine.tanX * 26, 2.4, entry.spine.z - entry.spine.tanZ * 26);
        const dx = entry.position.x - walkPos.x;
        const dz = entry.position.z - walkPos.z;
        walkYaw = Math.atan2(dx, dz);
        walkPitch = 0.16;
      } else {
        const sp = spinePointAt(0.5);
        walkPos.set(sp.x, 2.4, sp.z);
        walkYaw = Math.atan2(sp.tanX, sp.tanZ);
        walkPitch = 0.1;
      }
    }
    syncCamera();
  }

  function stepWalk(forward, strafe) {
    const fwdX = Math.sin(walkYaw);
    const fwdZ = Math.cos(walkYaw);
    const rightX = Math.cos(walkYaw);
    const rightZ = -Math.sin(walkYaw);
    walkPos.x = THREE.MathUtils.clamp(walkPos.x + fwdX * forward + rightX * strafe, -380, 380);
    walkPos.z = THREE.MathUtils.clamp(walkPos.z + fwdZ * forward + rightZ * strafe, -120, 420);
    syncCamera();
  }

  // Build replay: monuments not yet built at the scrubbed moment are hidden and give their GPU
  // memory back; scrubbing forward again streams them back in.
  function setVisibleIds(visibleSet) {
    for (const [id, entry] of builtGroups.entries()) {
      const show = !visibleSet || visibleSet.has(id);
      entry.group.visible = show;
      streamer.setHidden(id, !show);
      const plate = plateEls.get(id);
      if (plate) plate.style.display = show ? '' : 'none';
    }
    streamer.update(streamFocus());
  }

  // Stand-in for a reconstructed monument whose model is not resident: a plain stone massing block
  // of the monument's height, so the promenade still reads as built from a distance.
  const proxyGeo = new THREE.CylinderGeometry(0.72, 1, 1, 8);
  // Unlit on purpose: it costs nothing to shade and never needs a shader rebuild.
  const proxyMat = new THREE.MeshBasicMaterial({ color: 0x9a8a72 });

  function makeProxy(id, height) {
    const block = new THREE.Mesh(proxyGeo, proxyMat);
    const h = Math.max(10, height);
    block.scale.set(9, h, 9);
    block.position.y = h * 0.5;
    block.userData = { id, kind: 'built' };
    return block;
  }

  function removePickTargets(list) {
    if (!list.length) return;
    const drop = new Set(list);
    for (let i = pickTargets.length - 1; i >= 0; i--) {
      if (drop.has(pickTargets[i])) pickTargets.splice(i, 1);
    }
  }

  async function loadPiece(id) {
    const entry = builtGroups.get(id);
    if (!entry) throw new Error(`unknown piece ${id}`);
    const model = await loadPartModel(entry.url, {
      maxTextureSize: profile.maxTextureSize,
      maxAnisotropy: Math.min(profile.maxAnisotropy, renderer.capabilities.getMaxAnisotropy()),
      decodeConcurrency: profile.maxConcurrentDecodes,
    });
    if (entry.model) unloadPiece(id);
    model.userData = { ...model.userData, id, kind: 'built' };
    const meshes = [];
    model.traverse((obj) => {
      if (obj.isMesh) {
        obj.userData = { id, kind: 'built' };
        meshes.push(obj);
      }
    });
    entry.group.add(model);
    entry.model = model;
    entry.meshes = meshes;
    entry.proxy.visible = false;
    removePickTargets([entry.proxy]);
    pickTargets.push(...meshes);
    const box = new THREE.Box3().setFromObject(model);
    if (Number.isFinite(box.max.y)) entry.height = Math.max(10, box.max.y - box.min.y);
    return { bytes: model.userData.gpu?.bytes };
  }

  function unloadPiece(id) {
    const entry = builtGroups.get(id);
    if (!entry || !entry.model) return;
    removePickTargets(entry.meshes);
    disposeModel(entry.model);
    entry.model = null;
    entry.meshes = [];
    entry.proxy.visible = true;
    if (!pickTargets.includes(entry.proxy)) pickTargets.push(entry.proxy);
  }

  const streamer = new PieceStreamer({
    profile,
    load: loadPiece,
    unload: unloadPiece,
    onError: (id, err) => console.error(`Failed loading ${id}:`, err),
  });

  function registerBuilt(entry) {
    const height = Math.max(10, entry.geometry?.height_m ?? 18);
    const group = new THREE.Group();
    group.position.set(entry.position.x, 0, entry.position.z);
    group.rotation.y = modelYaw(entry);
    group.userData = { id: entry.id, kind: 'built' };
    const proxy = makeProxy(entry.id, height);
    group.add(proxy);
    scene.add(group);
    pickTargets.push(proxy);
    builtGroups.set(entry.id, {
      group,
      proxy,
      model: null,
      meshes: [],
      url: entry.part.gltfUrl,
      center: entry.position,
      height,
    });
    plateEls.set(entry.id, makePlate(entry));
    streamer.add(entry.id, { x: entry.position.x, y: 0, z: entry.position.z });
  }

  // Where the camera is looking, plus where it is heading, so monuments are resident on arrival.
  function streamFocus() {
    if (mode === 'walk') {
      const ahead = 70;
      return [
        { x: walkPos.x, y: 0, z: walkPos.z },
        { x: walkPos.x + Math.sin(walkYaw) * ahead, y: 0, z: walkPos.z + Math.cos(walkYaw) * ahead },
      ];
    }
    const points = [{ x: target.x, y: 0, z: target.z }];
    if (flight) points.unshift({ x: flight.toTarget.x, y: 0, z: flight.toTarget.z });
    return points;
  }

  async function loadTimeline(layout) {
    timeline = layout;
    addEraMileposts(layout.eraSpans);

    for (const entry of layout.ordered) {
      const plinth = addCircularPlinth(entry);
      monumentEntries.set(entry.id, { entry, plinth });

      if (entry.built && entry.part?.gltfUrl) {
        registerBuilt(entry);
      } else {
        const ped = addOpenSurveyPedestal(entry);
        openPedestals.set(entry.id, ped);
      }
    }
    // Bring in the monuments around the camera (nearest first, within the device budget) before returning.
    streamer.update(streamFocus());
    await streamer.whenIdle();
  }

  // Live architectural survey beacons (bronze survey tripod + golden beacon for active desk builds)
  const activeBeacons = new Map();
  const activeBeaconPlates = new Map();
  const risingModels = [];
  const surveyBrassMat = new THREE.MeshStandardMaterial({ color: 0xd9a13b, roughness: 0.35, metalness: 0.72 });
  const surveyOrbMat = new THREE.MeshStandardMaterial({
    color: 0xffcf66,
    emissive: 0xe69519,
    emissiveIntensity: 1.35,
    roughness: 0.2,
  });

  function makeSurveyBeaconGroup(pos, height = 22) {
    const g = new THREE.Group();
    g.position.set(pos.x, 0, pos.z);
    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.45, height, 12), surveyBrassMat);
    mast.position.y = height * 0.5;
    g.add(mast);
    const ringPivot = new THREE.Group();
    ringPivot.position.y = height;
    const armillary = new THREE.Mesh(new THREE.TorusGeometry(2.6, 0.14, 10, 32), surveyBrassMat);
    const orb = new THREE.Mesh(new THREE.SphereGeometry(0.85, 16, 12), surveyOrbMat);
    ringPivot.add(armillary, orb);
    g.add(ringPivot);
    g.userData = { ringPivot, orb, height, center: pos };
    return g;
  }

  function setLiveConstruction(liveMap) {
    const active = liveMap instanceof Map ? liveMap : new Map();
    for (const [id, bg] of activeBeacons.entries()) {
      if (!active.has(id) || builtGroups.has(id)) {
        scene.remove(bg);
        activeBeacons.delete(id);
        const pel = activeBeaconPlates.get(id);
        if (pel) {
          pel.remove();
          activeBeaconPlates.delete(id);
        }
      }
    }
    for (const [id, info] of active.entries()) {
      if (builtGroups.has(id) || activeBeacons.has(id)) continue;
      const entry = timeline?.byId.get(id);
      if (!entry) continue;
      const bg = makeSurveyBeaconGroup(entry.position, 22);
      scene.add(bg);
      activeBeacons.set(id, bg);
      const badge = document.createElement('div');
      badge.className = 'maker-plate is-live';
      badge.dataset.short = entry.shortName || id.toUpperCase();
      const strong = document.createElement('span');
      strong.className = 'plate-title';
      strong.textContent = `${entry.shortName} · Reconstructing`;
      const span = document.createElement('span');
      span.className = 'plate-maker';
      span.textContent = typeof info === 'string' ? info : (info?.handle || 'Builder active');
      badge.append(strong, span);
      plateLayer.appendChild(badge);
      activeBeaconPlates.set(id, badge);
    }
  }

  // Pointer orbit / look + click picking
  const pointers = new Map();
  function pinchSpan() {
    const [a, b] = pointers.values();
    return Math.max(1, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY));
  }

  function zoom(factor) {
    automaticFrame = false;
    sphRadius = THREE.MathUtils.clamp(sphRadius * factor, 20, orbitMaxRadius);
    syncCamera();
  }

  let moved = false;
  let lastX = 0;
  let lastY = 0;
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();

  renderer.domElement.addEventListener('pointerdown', (e) => {
    pointers.set(e.pointerId, e);
    moved = pointers.size > 1;
    flight = null;
    lastX = e.clientX;
    lastY = e.clientY;
    renderer.domElement.setPointerCapture(e.pointerId);
  });

  renderer.domElement.addEventListener('pointermove', (e) => {
    if (!pointers.has(e.pointerId)) return;
    const span = pointers.size === 2 ? pinchSpan() : 0;
    pointers.set(e.pointerId, e);
    if (pointers.size > 1) {
      if (span && mode === 'orbit') zoom(span / pinchSpan());
      return;
    }
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    if (!moved && Math.hypot(dx, dy) <= 3) return;
    moved = true;
    automaticFrame = false;
    lastX = e.clientX;
    lastY = e.clientY;
    if (mode === 'orbit') {
      sphTheta -= dx * 0.006;
      sphPhi = THREE.MathUtils.clamp(sphPhi - dy * 0.005, 0.16, Math.PI * 0.485);
    } else {
      walkYaw -= dx * 0.005;
      walkPitch = THREE.MathUtils.clamp(walkPitch - dy * 0.004, -0.45, 0.85);
    }
    syncCamera();
  });

  function releasePointer(e) {
    if (!pointers.delete(e.pointerId)) return;
    if (pointers.size) {
      const [remaining] = pointers.values();
      lastX = remaining.clientX;
      lastY = remaining.clientY;
      return;
    }
    if (!moved && e.type === 'pointerup') {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(pickTargets, false);
      if (hits.length > 0 && hits[0].object.userData?.id) {
        onSelect?.(hits[0].object.userData.id);
      }
    }
  }
  renderer.domElement.addEventListener('pointerup', releasePointer);
  renderer.domElement.addEventListener('pointercancel', releasePointer);
  renderer.domElement.addEventListener('lostpointercapture', releasePointer);

  renderer.domElement.addEventListener('wheel', (e) => {
    e.preventDefault();
    flight = null;
    if (mode === 'orbit') {
      zoom(Math.exp(THREE.MathUtils.clamp(e.deltaY * 0.0012, -0.6, 0.6)));
    } else {
      stepWalk(-Math.sign(e.deltaY) * 6, 0);
    }
  }, { passive: false });

  renderer.domElement.addEventListener('keydown', (e) => {
    if (mode !== 'orbit' || e.ctrlKey || e.metaKey || e.altKey) return;
    if (!['+', '=', '-'].includes(e.key)) return;
    e.preventDefault();
    flight = null;
    zoom(e.key === '-' ? 1.2 : 1 / 1.2);
  });

  window.addEventListener('keydown', (e) => {
    if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
    keys.add(e.code);
  });
  window.addEventListener('keyup', (e) => keys.delete(e.code));
  window.addEventListener('resize', resize);

  const proj = new THREE.Vector3();
  const plateOverlay = createPlateOverlay();
  const plateItems = [];
  let plateW = 0;
  let plateH = 0;
  // `rank` pushes a label down the priority order: monument plates first, then live badges, then
  // the era mileposts, so the labels that name a monument win the space.
  function pushPlate(id, el, worldX, worldY, worldZ, maxDist, rank = 0) {
    // A focused model already has a caption. Keep its maker at the upper edge
    // and restore the other wayfinding plates in Overview and Walk Timeline.
    if (focusedId) {
      if (id === focusedId) {
        plateItems.push({ id, el, x: plateW / 2, y: 0, depth: 0 });
      } else {
        plateOverlay.hide(el);
      }
      return;
    }
    proj.set(worldX, worldY, worldZ);
    const dist = camera.position.distanceTo(proj);
    proj.project(camera);
    if (dist > maxDist && id !== selectedId) {
      plateOverlay.hide(el);
      return;
    }
    plateItems.push({
      id,
      el,
      x: (proj.x * 0.5 + 0.5) * plateW,
      y: (-proj.y * 0.5 + 0.5) * plateH,
      depth: dist + rank,
      behind: proj.z > 1 || proj.z < -1,
    });
  }

  // All labels are laid out together each frame: the selected and nearest ones in full, nudged
  // apart and kept inside the canvas, the rest collapsed to a short name or hidden (plate-layout.js).
  function updatePlates() {
    plateW = renderer.domElement.clientWidth;
    plateH = renderer.domElement.clientHeight;
    plateItems.length = 0;
    for (const [id, entry] of builtGroups.entries()) {
      const el = plateEls.get(id);
      if (!el) continue;
      if (!entry.group.visible) {
        plateOverlay.hide(el);
        continue;
      }
      pushPlate(id, el, entry.center.x, entry.height + 3.2, entry.center.z, 900);
    }
    for (const [id, bg] of activeBeacons.entries()) {
      const el = activeBeaconPlates.get(id);
      if (!el) continue;
      pushPlate(`live:${id}`, el, bg.userData.center.x, bg.userData.height + 3.5, bg.userData.center.z, 600, 2000);
    }
    eraMilepostEls.forEach((item, i) => {
      pushPlate(`era:${i}`, item.el, item.pos.x, item.pos.y, item.pos.z, 460, 4000);
    });
    plateOverlay.apply(plateItems, { width: plateW, height: plateH, selectedId });
  }

  let raf = 0;
  function tick() {
    const now = performance.now();
    if (!stillWater.matches) groundMat.uniforms.time.value = now * .001;
    if (flight) {
      const rawT = Math.min(1, (now - flight.start) / flight.duration);
      const ease = 1 - Math.pow(1 - rawT, 3);
      target.lerpVectors(flight.fromTarget, flight.toTarget, ease);
      sphRadius = THREE.MathUtils.lerp(flight.fromRadius, flight.toRadius, ease);
      sphTheta = THREE.MathUtils.lerp(flight.fromTheta, flight.toTheta, ease);
      sphPhi = THREE.MathUtils.lerp(flight.fromPhi, flight.toPhi, ease);
      syncCamera();
      if (rawT >= 1) flight = null;
    }

    if (mode === 'walk') {
      const spd = 1.45;
      if (keys.has('KeyW') || keys.has('ArrowUp')) stepWalk(spd, 0);
      if (keys.has('KeyS') || keys.has('ArrowDown')) stepWalk(-spd, 0);
      if (keys.has('KeyA') || keys.has('ArrowLeft')) stepWalk(0, -spd);
      if (keys.has('KeyD') || keys.has('ArrowRight')) stepWalk(0, spd);
    }

    const nowSec = now * 0.001;
    for (const bg of activeBeacons.values()) {
      bg.userData.ringPivot.rotation.y = nowSec * 0.65;
      const pulse = 0.88 + 0.28 * Math.sin(nowSec * 3.6);
      bg.userData.orb.scale.set(pulse, pulse, pulse);
    }
    for (let i = risingModels.length - 1; i >= 0; i--) {
      const r = risingModels[i];
      r.progress = Math.min(1, r.progress + 0.03);
      r.model.scale.set(1, r.progress, 1);
      if (r.progress >= 1) risingModels.splice(i, 1);
    }

    // Re-plan which monuments are resident a few times a second, sooner after a camera move.
    streamClock += 1;
    if (streamClock > 15 && (streamDirty || streamClock > 60)) {
      streamClock = 0;
      streamDirty = false;
      streamer.update(streamFocus());
    }

    renderer.render(scene, camera);
    updatePlates();
    raf = requestAnimationFrame(tick);
  }

  function getStats() {
    return {
      tier: profile.tier,
      pixelRatio: renderer.getPixelRatio(),
      shadowMapSize: profile.shadowMapSize,
      maxTextureSize: profile.maxTextureSize,
      pointLights: 0,
      lightPositions: 0,
      pieces: streamer.stats(),
      render: { ...renderer.info.render },
      memory: { ...renderer.info.memory },
    };
  }
  window.__viewerStats = getStats;

  resize();
  focusOverview({ instant: true });
  tick();

  return {
    loadTimeline,
    focusMonument,
    focusOverview,
    setMode,
    setLighting,
    setVisibleIds,
    selectItem,
    stepWalk,
    setLiveConstruction,
    getStats,
    dispose() {
      cancelAnimationFrame(raf);
      for (const id of builtGroups.keys()) unloadPiece(id);
      proxyGeo.dispose();
      proxyMat.dispose();
      envGolden.dispose();
      envDusk.dispose();
      pmrem.dispose();
      renderer.dispose();
    },
  };
}
