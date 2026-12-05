// glTF 2.0 loader for Vanished Landmarks. Every monument is contributor-supplied, so nothing is
// parsed for rendering until it has passed src/gltf-policy.js (no outside fetches, fixed size caps).
// The vendored Three.js GLTFLoader then builds full PBR materials, normal maps and clearcoat.
import * as THREE from '../vendor/three.mjs';
import {
  GLTF_LIMITS,
  GltfPolicyError,
  checkImageSize,
  parseAndCheckGltfText,
  readGlbChunks,
} from './gltf-policy.js';
import { capTextureSize, estimateTextureBytes } from './piece-budget.js';
import { createCappedTextureLoader, createLimiter, dataUriBytes } from './texture-decode.js';

const GLTFLoaderClass = typeof THREE.GLTFLoader === 'function' ? THREE.GLTFLoader : null;
const gltfLoader = GLTFLoaderClass ? new GLTFLoaderClass() : null;

// One queue for every texture decode on the page, so two pieces loading together cannot double
// the decode spike. Its width comes from the device tier (see maxConcurrentDecodes).
const decodeLimiter = createLimiter(1);

// A response that stops arriving must not hold a load slot forever. `deadlineMs` bounds the whole
// request (headers and body); `idleMs` bounds the wait for each next chunk of the body.
export const FETCH_TIMEOUTS = Object.freeze({ deadlineMs: 90000, idleMs: 20000 });

export class FetchTimeoutError extends Error {
  constructor(href, why) {
    super(`${href}: ${why}`);
    this.name = 'TimeoutError';
  }
}

function pageUrl() {
  return typeof location !== 'undefined' && location.href ? location.href : undefined;
}

// A piece file must itself live on this origin, under the directory the page is served from.
function resolvePieceUrl(url) {
  const page = pageUrl();
  if (!page) return { href: url, base: undefined };
  const resolved = new URL(url, page);
  const root = new URL('./', page);
  if (resolved.origin !== root.origin || !resolved.pathname.startsWith(root.pathname)) {
    throw new GltfPolicyError(`piece url is outside this project: ${url}`);
  }
  return { href: resolved.href, base: resolved.href };
}

// Fetches `href` with a byte cap and the deadlines above. Rejects with GltfPolicyError when the body
// is too large or redirected off this origin, and with FetchTimeoutError when it stalls.
export async function fetchCapped(href, maxBytes, { deadlineMs = FETCH_TIMEOUTS.deadlineMs, idleMs = FETCH_TIMEOUTS.idleMs } = {}) {
  const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
  let timedOut = null;
  let rejectStall;
  const stalled = new Promise((_, reject) => { rejectStall = reject; });
  stalled.catch(() => {});
  const fire = (why) => {
    if (timedOut) return;
    timedOut = new FetchTimeoutError(href, why);
    rejectStall(timedOut);
    try { ctrl?.abort(timedOut); } catch { /* already aborted */ }
  };
  const deadline = Number.isFinite(deadlineMs) && deadlineMs > 0
    ? setTimeout(() => fire(`no complete response within ${deadlineMs} ms`), deadlineMs)
    : null;
  let idle = null;
  const poke = () => {
    if (!Number.isFinite(idleMs) || idleMs <= 0) return;
    clearTimeout(idle);
    idle = setTimeout(() => fire(`no data for ${idleMs} ms`), idleMs);
  };
  let reader = null;
  try {
    poke();
    const res = await Promise.race([fetch(href, { credentials: 'same-origin', signal: ctrl?.signal }), stalled]);
    if (!res.ok) throw new Error(`HTTP ${res.status} for ${href}`);
    const page = pageUrl();
    if (page && res.url && new URL(res.url).origin !== new URL(page).origin) {
      throw new GltfPolicyError('piece url redirected to another origin');
    }
    if (!res.body || typeof res.body.getReader !== 'function') {
      const buf = new Uint8Array(await Promise.race([res.arrayBuffer(), stalled]));
      if (buf.byteLength > maxBytes) throw new GltfPolicyError(`piece is larger than ${maxBytes} bytes`);
      return buf;
    }
    reader = res.body.getReader();
    const chunks = [];
    let total = 0;
    for (;;) {
      poke();
      const { done, value } = await Promise.race([reader.read(), stalled]);
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) {
        try { await reader.cancel(); } catch { /* already closed */ }
        throw new GltfPolicyError(`piece is larger than ${maxBytes} bytes`);
      }
      chunks.push(value);
    }
    const out = new Uint8Array(total);
    let off = 0;
    for (const c of chunks) {
      out.set(c, off);
      off += c.byteLength;
    }
    return out;
  } catch (err) {
    if (timedOut) {
      reader?.cancel().catch(() => {});
      throw timedOut;
    }
    throw err;
  } finally {
    clearTimeout(deadline);
    clearTimeout(idle);
  }
}

// Returns the bytes of an image a piece refers to, for the capped texture decoder:
//   data: URIs     decoded in place (byte-capped)
//   blob: URLs     made by GLTFLoader from the piece's own, already checked, buffer views
//   relative files fetched through fetchCapped, and only from the piece's own directory
export function makeImageFetcher({ base, limits = GLTF_LIMITS, timeouts } = {}) {
  return async (url) => {
    if (/^data:/i.test(url)) return dataUriBytes(url, limits.maxFileBytes);
    if (/^blob:/i.test(url)) {
      const res = await fetch(url);
      const buf = new Uint8Array(await res.arrayBuffer());
      if (buf.byteLength > limits.maxFileBytes) throw new GltfPolicyError('image is larger than the file cap');
      return buf;
    }
    const page = pageUrl();
    const anchor = base || page;
    let resolved;
    let root;
    try {
      resolved = new URL(url, anchor);
      root = new URL('./', anchor);
    } catch {
      throw new GltfPolicyError(`image url cannot be resolved: ${String(url).slice(0, 120)}`);
    }
    const sameOrigin = resolved.origin === root.origin && (!page || resolved.origin === new URL(page).origin);
    if (!/^https?:$/.test(resolved.protocol) || !sameOrigin || !resolved.pathname.startsWith(root.pathname)) {
      throw new GltfPolicyError(`image url is outside the piece: ${String(url).slice(0, 120)}`);
    }
    return fetchCapped(resolved.href, limits.maxFileBytes, timeouts);
  };
}

function isGlb(bytes) {
  return bytes.byteLength >= 4 && bytes[0] === 0x67 && bytes[1] === 0x6c && bytes[2] === 0x54 && bytes[3] === 0x46;
}

// A texture problem that refuses the whole piece (anything else just leaves that texture out, as
// GLTFLoader always has).
function refusesPiece(err) {
  return err instanceof GltfPolicyError || err?.name === 'TimeoutError';
}

function parseWithThree(payload, basePath, options = {}) {
  const limits = options.limits ?? GLTF_LIMITS;
  const problems = [];
  if (Number.isFinite(options.decodeConcurrency)) decodeLimiter.setConcurrency(options.decodeConcurrency);
  const textureLoader = createCappedTextureLoader({
    maxTextureSize: options.maxTextureSize ?? Infinity,
    limits,
    limiter: decodeLimiter,
    fetchBytes: makeImageFetcher({ base: options.pieceUrl || basePath || undefined, limits, timeouts: options.fetchTimeouts }),
    onError: (err) => { if (refusesPiece(err)) problems.push(err); },
  });
  const loader = new GLTFLoaderClass();
  // Every image of the piece goes through the capped decoder instead of GLTFLoader's own loader.
  loader.register((parser) => {
    parser.textureLoader = textureLoader;
    return { name: 'LOOPFUNDER_capped_textures' };
  });
  return new Promise((resolve, reject) => {
    try {
      loader.parse(
        payload,
        basePath,
        (gltf) => resolve({ scene: gltf.scene || new THREE.Group(), problems }),
        (err) => reject(err instanceof Error ? err : new Error(String(err?.message ?? err))),
      );
    } catch (err) {
      reject(err);
    }
  });
}

const TEXTURE_SLOTS = [
  'map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap', 'alphaMap', 'bumpMap',
  'lightMap', 'displacementMap', 'clearcoatMap', 'clearcoatNormalMap', 'clearcoatRoughnessMap',
  'sheenColorMap', 'sheenRoughnessMap', 'transmissionMap', 'thicknessMap', 'specularColorMap',
  'specularIntensityMap', 'iridescenceMap', 'iridescenceThicknessMap', 'anisotropyMap',
];

// Every geometry, material and texture reachable from a loaded piece.
export function collectModelResources(root) {
  const geometries = new Set();
  const materials = new Set();
  const textures = new Set();
  root.traverse((obj) => {
    if (obj.geometry) geometries.add(obj.geometry);
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const mat of mats) {
      if (!mat) continue;
      materials.add(mat);
      for (const slot of TEXTURE_SLOTS) {
        const tex = mat[slot];
        if (tex && tex.isTexture) textures.add(tex);
      }
    }
  });
  return { geometries, materials, textures };
}

function imageOf(tex) {
  return tex.source?.data ?? tex.image ?? null;
}

// GPU bytes held by a loaded piece: textures (counted once per shared image, with mips) + vertex data.
export function measureModelBytes(root) {
  const { geometries, textures } = collectModelResources(root);
  const seen = new Set();
  let textureBytes = 0;
  let largest = 0;
  for (const tex of textures) {
    const img = imageOf(tex);
    if (!img || seen.has(img)) continue;
    seen.add(img);
    const w = img.width || 0;
    const h = img.height || 0;
    largest = Math.max(largest, w, h);
    textureBytes += estimateTextureBytes(w, h);
  }
  let geometryBytes = 0;
  for (const geo of geometries) {
    for (const attr of Object.values(geo.attributes ?? {})) geometryBytes += attr.array?.byteLength ?? 0;
    geometryBytes += geo.index?.array?.byteLength ?? 0;
  }
  return { textureBytes, geometryBytes, textures: seen.size, largestTexture: largest, bytes: textureBytes + geometryBytes };
}

function makeCanvas(w, h) {
  if (typeof OffscreenCanvas === 'function') return new OffscreenCanvas(w, h);
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return c;
}

// Applies the device caps to a freshly decoded piece, before its first render uploads anything:
// oversized images are redrawn at the capped size (and the full-size bitmap released), and
// anisotropic filtering is clamped. Images past the hard limit make the whole piece fail.
export function capModelTextures(root, { maxTextureSize = Infinity, maxAnisotropy = 1, limits = GLTF_LIMITS } = {}) {
  const { textures } = collectModelResources(root);
  const done = new Map();
  let downscaled = 0;
  for (const tex of textures) {
    tex.anisotropy = Math.max(1, Math.min(maxAnisotropy, 16));
    const img = imageOf(tex);
    if (!img || !img.width || !img.height) continue;
    if (done.has(img)) {
      const replacement = done.get(img);
      if (replacement && tex.source && tex.source.data !== replacement) {
        tex.source.data = replacement;
        tex.source.needsUpdate = true;
      }
      continue;
    }
    const verdict = checkImageSize({ width: img.width, height: img.height }, limits);
    if (!verdict.ok) throw new GltfPolicyError(`texture refused: ${verdict.reason}`);
    const target = capTextureSize(img.width, img.height, maxTextureSize);
    if (!target.scaled) {
      done.set(img, null);
      continue;
    }
    const canvas = makeCanvas(target.width, target.height);
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      done.set(img, null);
      continue;
    }
    ctx.drawImage(img, 0, 0, target.width, target.height);
    if (typeof img.close === 'function') img.close();
    if (tex.source) {
      tex.source.data = canvas;
      tex.source.needsUpdate = true;
    } else {
      tex.image = canvas;
    }
    tex.needsUpdate = true;
    done.set(img, canvas);
    done.set(canvas, null);
    downscaled++;
  }
  return { downscaled };
}

// Releases everything a loaded piece holds on the GPU and in decoded-image memory.
export function disposeModel(root) {
  if (!root) return;
  const { geometries, materials, textures } = collectModelResources(root);
  for (const tex of textures) {
    const img = imageOf(tex);
    tex.dispose();
    if (img && typeof img.close === 'function') {
      try { img.close(); } catch { /* already released */ }
    }
  }
  for (const mat of materials) mat.dispose();
  for (const geo of geometries) geo.dispose();
  root.removeFromParent?.();
}

async function buildChecked(payload, basePath, options) {
  const { scene: root, problems } = await parseWithThree(payload, basePath, options);
  try {
    if (problems.length) throw problems[0] instanceof GltfPolicyError ? problems[0] : new GltfPolicyError(`texture refused: ${problems[0].message}`);
    // Images are already decoded at the cap; this clamps anisotropy and is a backstop for any
    // image that reached the scene some other way.
    capModelTextures(root, options);
  } catch (err) {
    disposeModel(root);
    throw err;
  }
  return root;
}

function enhanceLoadedScene(root) {
  root.traverse((obj) => {
    if (!obj.isMesh) return;
    obj.castShadow = true;
    obj.receiveShadow = true;
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const mat of mats) {
      if (!mat) continue;
      if (typeof mat.envMapIntensity === 'number') {
        const isReflective = (mat.clearcoat && mat.clearcoat > 0.2) || (mat.metalness && mat.metalness > 0.35);
        mat.envMapIntensity = isReflective ? 1.25 : 0.9;
      }
      mat.needsUpdate = true;
    }
  });
  return root;
}

async function buildPiece(payload, basePath, options) {
  return enhanceLoadedScene(await buildChecked(payload, basePath, options));
}

// Builds an embedded .gltf given as text or as a parsed document. Rejects when the piece is refused.
export async function parseEmbeddedGltf(jsonText, resourcePath = '', options = {}) {
  const payload = typeof jsonText === 'string' ? jsonText : JSON.stringify(jsonText);
  parseAndCheckGltfText(payload, { limits: options.limits ?? GLTF_LIMITS, baseUrl: pageUrl() });
  return buildPiece(payload, resourcePath, options);
}

// Builds a binary .glb. Rejects when the piece is refused.
export async function parseGlb(arrayBuffer, resourcePath = '', options = {}) {
  const limits = options.limits ?? GLTF_LIMITS;
  const { jsonText, bin } = readGlbChunks(arrayBuffer, limits);
  parseAndCheckGltfText(jsonText, { limits, baseUrl: pageUrl(), glbBin: bin });
  return buildPiece(arrayBuffer, resourcePath, options);
}

// Fetches one piece, checks it against the untrusted-input policy, and builds it for the scene.
// options: { maxTextureSize, maxAnisotropy, decodeConcurrency, fetchTimeouts, limits }. Rejects (never throws synchronously) when the
// piece is refused or malformed, so one bad piece cannot take the rest of the scene down.
export async function loadPartModel(url, options = {}) {
  const limits = options.limits ?? GLTF_LIMITS;
  const { href, base } = resolvePieceUrl(url);
  const bytes = await fetchCapped(href, limits.maxFileBytes, options.fetchTimeouts);
  const basePath = href.slice(0, href.lastIndexOf('/') + 1);
  let payload;
  if (isGlb(bytes)) {
    const { jsonText, bin } = readGlbChunks(bytes, limits);
    parseAndCheckGltfText(jsonText, { limits, baseUrl: base, glbBin: bin });
    payload = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  } else {
    payload = new TextDecoder().decode(bytes);
    parseAndCheckGltfText(payload, { limits, baseUrl: base });
  }
  const root = await buildPiece(payload, basePath, { ...options, pieceUrl: href });
  root.userData.gpu = measureModelBytes(root);
  return root;
}
