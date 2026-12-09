#!/usr/bin/env node
// Deterministic 100-point Rung 2/3 PBR & geometry quality rubric scorer.
// Strictly reads a glTF JSON bundle as untrusted data (no code execution).
import { readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { inflateSync } from "node:zlib";

const MAX_BYTES = 16 * 1024 * 1024;
const MAX_DECODE_PIXELS = 4096 * 4096;

function decodeDataUri(uri) {
  if (typeof uri !== "string" || !uri.startsWith("data:")) return null;
  const comma = uri.indexOf(",");
  if (comma < 0) return null;
  const header = uri.slice(5, comma);
  const body = uri.slice(comma + 1);
  if (header.includes(";base64")) return Buffer.from(body, "base64");
  return Buffer.from(decodeURIComponent(body), "utf8");
}

function extractImageBytes(doc, img, decodedBuffers) {
  if (typeof img?.uri === "string") return decodeDataUri(img.uri);
  if (Number.isInteger(img?.bufferView)) {
    const bv = (doc.bufferViews || [])[img.bufferView];
    if (!bv || !Number.isInteger(bv.buffer)) return null;
    const raw = decodedBuffers[bv.buffer];
    if (!raw) return null;
    const start = bv.byteOffset || 0;
    const end = start + (bv.byteLength || 0);
    if (start < 0 || end > raw.length || end <= start) return null;
    return raw.subarray(start, end);
  }
  return null;
}

function paeth(a, b, c) {
  const p = a + b - c;
  const pa = Math.abs(p - a);
  const pb = Math.abs(p - b);
  const pc = Math.abs(p - c);
  if (pa <= pb && pa <= pc) return a;
  if (pb <= pc) return b;
  return c;
}

function inspectPngBuffer(buf) {
  if (buf.length < 33) return { ok: false, degenerate: true, reason: "truncated PNG" };
  let offset = 8;
  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  const idatChunks = [];
  while (offset + 12 <= buf.length) {
    const len = buf.readUInt32BE(offset);
    const type = buf.subarray(offset + 4, offset + 8).toString("ascii");
    const dataStart = offset + 8;
    const dataEnd = dataStart + len;
    if (dataEnd + 4 > buf.length) break;
    if (type === "IHDR" && len >= 13) {
      width = buf.readUInt32BE(dataStart);
      height = buf.readUInt32BE(dataStart + 4);
      bitDepth = buf[dataStart + 8];
      colorType = buf[dataStart + 9];
    } else if (type === "IDAT") {
      idatChunks.push(buf.subarray(dataStart, dataEnd));
    } else if (type === "IEND") {
      break;
    }
    offset = dataEnd + 4;
  }
  if (!width || !height || width * height > MAX_DECODE_PIXELS || idatChunks.length === 0) {
    return { ok: false, degenerate: true, reason: "unreadable PNG dimensions" };
  }
  // Standard 8-bit non-paletted PNGs (Gray=0, RGB=2, GrayA=4, RGBA=6): decode exact pixel stats
  const channels = colorType === 0 ? 1 : colorType === 2 ? 3 : colorType === 4 ? 2 : colorType === 6 ? 4 : 0;
  if (bitDepth === 8 && channels > 0) {
    let inflated;
    try {
      inflated = inflateSync(Buffer.concat(idatChunks));
    } catch {
      return { ok: false, degenerate: true, reason: "corrupt PNG zlib stream" };
    }
    const stride = width * channels;
    const rowBytes = stride + 1;
    if (inflated.length < height * rowBytes) {
      return { ok: false, degenerate: true, reason: "truncated PNG pixel data" };
    }
    const prev = new Uint8Array(stride);
    const curr = new Uint8Array(stride);
    const rgbChannels = channels >= 3 ? 3 : 1;
    const minC = [255, 255, 255];
    const maxC = [0, 0, 0];
    let sumLum = 0;
    let sumLumSq = 0;
    let sampleCount = 0;
    const stepY = Math.max(1, Math.floor(height / 128));
    const stepX = Math.max(1, Math.floor(width / 128));

    for (let y = 0; y < height; y++) {
      const base = y * rowBytes;
      const filter = inflated[base];
      for (let i = 0; i < stride; i++) {
        const raw = inflated[base + 1 + i];
        const a = i >= channels ? curr[i - channels] : 0;
        const b = prev[i];
        const c = i >= channels ? prev[i - channels] : 0;
        if (filter === 0) curr[i] = raw;
        else if (filter === 1) curr[i] = (raw + a) & 0xff;
        else if (filter === 2) curr[i] = (raw + b) & 0xff;
        else if (filter === 3) curr[i] = (raw + ((a + b) >> 1)) & 0xff;
        else if (filter === 4) curr[i] = (raw + paeth(a, b, c)) & 0xff;
        else curr[i] = raw;
      }
      if (y % stepY === 0) {
        for (let x = 0; x < width; x += stepX) {
          const p = x * channels;
          const r = curr[p];
          const g = rgbChannels === 3 ? curr[p + 1] : r;
          const bl = rgbChannels === 3 ? curr[p + 2] : r;
          if (r < minC[0]) minC[0] = r;
          if (g < minC[1]) minC[1] = g;
          if (bl < minC[2]) minC[2] = bl;
          if (r > maxC[0]) maxC[0] = r;
          if (g > maxC[1]) maxC[1] = g;
          if (bl > maxC[2]) maxC[2] = bl;
          const lum = 0.2126 * r + 0.7152 * g + 0.0722 * bl;
          sumLum += lum;
          sumLumSq += lum * lum;
          sampleCount++;
        }
      }
      prev.set(curr);
    }
    const maxRange = Math.max(maxC[0] - minC[0], maxC[1] - minC[1], maxC[2] - minC[2]);
    const maxVal = Math.max(maxC[0], maxC[1], maxC[2]);
    const mean = sampleCount ? sumLum / sampleCount : 0;
    const variance = sampleCount ? Math.max(0, sumLumSq / sampleCount - mean * mean) : 0;
    const stddev = Math.sqrt(variance);
    if (maxVal <= 6) {
      return { ok: true, degenerate: true, reason: "all-black PNG texture", width, height, maxRange, stddev };
    }
    if (maxRange <= 4 && stddev < 1.2) {
      return { ok: true, degenerate: true, reason: "uniform/flat PNG texture", width, height, maxRange, stddev };
    }
    return { ok: true, degenerate: false, width, height, maxRange, stddev };
  }
  // Fallback for paletted/16-bit PNG: compressed payload density check
  const idatBytes = idatChunks.reduce((acc, c) => acc + c.length, 0);
  const bpp = (idatBytes * 8) / (width * height);
  if (bpp < 0.04) {
    return { ok: true, degenerate: true, reason: "uniform/flat compressed PNG texture", width, height, bpp };
  }
  return { ok: true, degenerate: false, width, height, bpp };
}

function inspectJpegBuffer(buf) {
  let i = 2;
  let width = 0;
  let height = 0;
  let sos = -1;
  let eoi = buf.length;
  while (i + 4 <= buf.length) {
    if (buf[i] !== 0xff) { i++; continue; }
    while (i < buf.length && buf[i] === 0xff) i++;
    if (i >= buf.length) break;
    const marker = buf[i++];
    if (marker === 0xd9) { eoi = i - 2; break; }
    if (marker === 0xda) {
      if (i + 2 > buf.length) break;
      const len = buf.readUInt16BE(i);
      sos = i + len;
      // Find EOI from end
      for (let j = buf.length - 2; j >= sos; j--) {
        if (buf[j] === 0xff && buf[j + 1] === 0xd9) { eoi = j; break; }
      }
      break;
    }
    if (marker === 0xd8 || (marker >= 0xd0 && marker <= 0xd7) || marker === 0x01) continue;
    if (i + 2 > buf.length) break;
    const len = buf.readUInt16BE(i);
    if (
      ((marker >= 0xc0 && marker <= 0xc3) || (marker >= 0xc5 && marker <= 0xc7) || (marker >= 0xc9 && marker <= 0xcb)) &&
      i + 7 <= buf.length
    ) {
      height = buf.readUInt16BE(i + 3);
      width = buf.readUInt16BE(i + 5);
    }
    i += len;
  }
  if (!width || !height || sos < 0 || eoi <= sos) {
    return { ok: false, degenerate: true, reason: "unreadable JPEG header/scan" };
  }
  const scan = buf.subarray(sos, eoi);
  const bpp = (scan.length * 8) / (width * height);
  const distinct = new Set();
  const sampleStep = Math.max(1, Math.floor(scan.length / 4096));
  for (let k = 0; k < scan.length; k += sampleStep) distinct.add(scan[k]);
  if (scan.length < 120 || bpp < 0.08 || distinct.size < 24) {
    return {
      ok: true,
      degenerate: true,
      reason: `all-black or uniform JPEG texture (bpp=${bpp.toFixed(3)}, distinct=${distinct.size})`,
      width,
      height,
      bpp,
      distinct: distinct.size,
    };
  }
  return { ok: true, degenerate: false, width, height, bpp, distinct: distinct.size };
}

export function inspectImageBuffer(buf) {
  if (!Buffer.isBuffer(buf) || buf.length < 16) {
    return { ok: false, degenerate: true, reason: "missing or empty image buffer" };
  }
  if (
    buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47 &&
    buf[4] === 0x0d && buf[5] === 0x0a && buf[6] === 0x1a && buf[7] === 0x0a
  ) {
    return inspectPngBuffer(buf);
  }
  if (buf[0] === 0xff && buf[1] === 0xd8) {
    return inspectJpegBuffer(buf);
  }
  // Other embedded formats (e.g. WebP): reject trivially tiny payloads
  if (buf.length < 256) return { ok: true, degenerate: true, reason: "degenerate/tiny texture buffer" };
  return { ok: true, degenerate: false };
}

export function scoreGltf(gltfPath) {
  const st = statSync(gltfPath);
  if (!st.isFile() || st.size > MAX_BYTES) throw new Error("glTF file missing or oversized");
  const doc = JSON.parse(readFileSync(gltfPath, "utf8"));
  const meshes = Array.isArray(doc.meshes) ? doc.meshes : [];
  const materials = Array.isArray(doc.materials) ? doc.materials : [];
  const textures = Array.isArray(doc.textures) ? doc.textures : [];
  const images = Array.isArray(doc.images) ? doc.images : [];
  const accessors = Array.isArray(doc.accessors) ? doc.accessors : [];
  const buffers = Array.isArray(doc.buffers) ? doc.buffers : [];

  const decodedBuffers = buffers.map((b) => decodeDataUri(b?.uri));
  const imageHealth = images.map((im, idx) => {
    const raw = extractImageBytes(doc, im, decodedBuffers);
    const info = inspectImageBuffer(raw);
    return { index: idx, name: im?.name || `image_${idx}`, ...info };
  });
  const validImageSet = new Set(imageHealth.filter((h) => !h.degenerate).map((h) => h.index));
  const degenerateList = imageHealth.filter((h) => h.degenerate);

  const isValidTexRef = (texRef) => {
    if (!texRef || !Number.isInteger(texRef.index)) return false;
    const tex = textures[texRef.index];
    if (!tex || !Number.isInteger(tex.source)) return false;
    return validImageSet.has(tex.source);
  };

  let triangles = 0;
  let hasNormals = false;
  let hasUVs = false;
  for (const m of meshes) {
    for (const p of m.primitives || []) {
      const attrs = p.attributes || {};
      if (attrs.NORMAL != null) hasNormals = true;
      if (attrs.TEXCOORD_0 != null) hasUVs = true;
      if (p.indices != null && accessors[p.indices]) {
        triangles += Math.floor((accessors[p.indices].count || 0) / 3);
      } else if (attrs.POSITION != null && accessors[attrs.POSITION]) {
        triangles += Math.floor((accessors[attrs.POSITION].count || 0) / 3);
      }
    }
  }

  let texturedMats = 0;
  let normalMappedMats = 0;
  let metallicRoughnessMats = 0;
  let clearcoatMats = 0;
  let flatSingleColorMats = 0;
  for (const mat of materials) {
    const pbr = mat.pbrMetallicRoughness || {};
    const hasBaseTex = isValidTexRef(pbr.baseColorTexture);
    const hasMRTex = isValidTexRef(pbr.metallicRoughnessTexture);
    const hasNorm = isValidTexRef(mat.normalTexture);
    const hasCC = !!(mat.extensions && mat.extensions.KHR_materials_clearcoat);
    if (hasBaseTex || hasMRTex) texturedMats++;
    if (hasNorm) normalMappedMats++;
    if (hasMRTex || (typeof pbr.metallicFactor === "number" && pbr.metallicFactor > 0.2)) metallicRoughnessMats++;
    if (hasCC) clearcoatMats++;
    if (!hasBaseTex && !hasMRTex && !hasNorm) flatSingleColorMats++;
  }

  const validImageCount = validImageSet.size;

  // Score breakdown (100 points total):
  // 1. Geometry craft (25 pts): mesh count, smooth normals, UV unwrap, healthy triangle density
  const geoPts = Math.min(25,
    (triangles >= 8000 ? 12 : triangles >= 3000 ? 8 : triangles >= 1000 ? 4 : 1) +
    (meshes.length >= 6 ? 5 : meshes.length >= 3 ? 3 : 1) +
    (hasNormals ? 4 : 0) +
    (hasUVs ? 4 : 0)
  );

  // 2. PBR texture richness (35 pts): non-degenerate baked albedo, roughness/metallic maps, normal maps
  const texPts = Math.min(35,
    (validImageCount >= 4 ? 14 : validImageCount >= 2 ? 9 : validImageCount >= 1 ? 5 : 0) +
    (texturedMats >= 3 ? 11 : texturedMats >= 1 ? 6 : 0) +
    (normalMappedMats >= 2 ? 10 : normalMappedMats >= 1 ? 6 : 0)
  );

  // 3. Material variety & physical realism (25 pts): multi-material palette, specular/metal/clearcoat variety
  const matPts = Math.min(25,
    (materials.length >= 5 ? 10 : materials.length >= 3 ? 6 : materials.length >= 2 ? 3 : 1) +
    (metallicRoughnessMats >= 2 ? 8 : metallicRoughnessMats >= 1 ? 4 : 0) +
    (clearcoatMats >= 1 ? 4 : 0) +
    (flatSingleColorMats < materials.length ? 3 : 0)
  );

  // 4. Rung 2/3 readiness (15 pts): avoids pastel/primitive or degenerate texture look
  const rungPts = Math.min(15,
    (validImageCount > 0 && hasUVs && degenerateList.length === 0 ? 8 : 0) +
    (triangles >= 6000 && materials.length >= 4 && degenerateList.length === 0 ? 7 : triangles >= 2500 ? 3 : 0)
  );

  const degeneratePenalty = degenerateList.length > 0 ? Math.min(25, degenerateList.length * 8) : 0;
  const rawTotal = Math.max(0, geoPts + texPts + matPts + rungPts - degeneratePenalty);
  // Degenerate all-black or uniform textures cannot achieve Rung 3 Showcase
  const total = degenerateList.length > 0 ? Math.min(rawTotal, 59) : rawTotal;
  const tier = total >= 85 ? "Rung 3 Showcase" : total >= 65 ? "Rung 2 PBR" : total >= 40 ? "Rung 1 Procedural" : "Needs Polish";
  const advice = [];
  if (degenerateList.length > 0) {
    advice.push(
      `Replace ${degenerateList.length} degenerate all-black or uniform texture(s) (${degenerateList.slice(0, 4).map((d) => d.name).join(", ")}) with real high-variance PBR maps.`
    );
  }
  if (validImageCount === 0) advice.push("Add baked PBR image textures (albedo, roughness, normal) instead of flat single-color materials.");
  if (normalMappedMats === 0) advice.push("Add normal/bump maps to key materials for crisp surface grain under Cycles lighting.");
  if (!hasUVs) advice.push("UV-unwrap meshes so baked PBR maps project cleanly without stretching.");
  if (triangles < 5000) advice.push("Increase silhouette detail with bevels, fasteners, trim, and smooth curves (target 8k+ tris).");
  if (materials.length < 4) advice.push("Break the asset into distinct materials (e.g. metal, wood, glass, fabric, stone).");

  return {
    project: "vanished-landmarks",
    preset: "golden_hour",
    score: total,
    tier,
    breakdown: { geometry: geoPts, textures: texPts, materials: matPts, readiness: rungPts },
    metrics: {
      triangles,
      meshes: meshes.length,
      materials: materials.length,
      textures: textures.length,
      images: images.length,
      validImages: validImageCount,
      degenerateImages: degenerateList.length,
      degenerateImageNames: degenerateList.map((d) => d.name),
      texturedMaterials: texturedMats,
      normalMappedMaterials: normalMappedMats,
      clearcoatMaterials: clearcoatMats,
      hasUVs,
      hasNormals,
      bytes: st.size,
    },
    advice,
  };
}

if (import.meta.url === "file://" + process.argv[1]) {
  const target = process.argv[2];
  if (!target) {
    console.error("Usage: node tools/gauntlet-rubric.mjs <slot-dir-or-gltf-file> [--markdown]");
    process.exit(2);
  }
  const resolved = resolve(target);
  const gltfPath = statSync(resolved).isDirectory() ? join(resolved, "part.gltf") : resolved;
  const r = scoreGltf(gltfPath);
  if (process.argv.includes("--markdown")) {
    console.log(`### Gauntlet Visual & PBR Rubric (${r.project})\n`);
    console.log(`**Score:** ${r.score} / 100 — **${r.tier}**  `);
    console.log(`**Lookdev preset:** \`${r.preset}\`\n`);
    console.log(`| Dimension | Score | Details |`);
    console.log(`| --- | --- | --- |`);
    console.log(`| Geometry craft | ${r.breakdown.geometry} / 25 | ${r.metrics.triangles.toLocaleString()} tris, ${r.metrics.meshes} meshes, UVs: ${r.metrics.hasUVs ? "yes" : "no"} |`);
    console.log(`| PBR textures | ${r.breakdown.textures} / 35 | ${r.metrics.validImages}/${r.metrics.images} valid baked images (${r.metrics.degenerateImages} degenerate), ${r.metrics.texturedMaterials} textured mats, ${r.metrics.normalMappedMaterials} normal-mapped |`);
    console.log(`| Material variety | ${r.breakdown.materials} / 25 | ${r.metrics.materials} materials, ${r.metrics.clearcoatMaterials} clearcoat |`);
    console.log(`| Rung 2/3 readiness | ${r.breakdown.readiness} / 15 | ${(r.metrics.bytes / 1024).toFixed(1)} KB embedded glTF |`);
    if (r.advice.length) {
      console.log("\n**Pass 2 visual-critique checklist:**");
      for (const a of r.advice) console.log(`- ${a}`);
    } else {
      console.log("\nAll deterministic PBR and geometry rubric checks are green. Visually inspect the 4-view Cycles contact sheet before submitting.");
    }
  } else {
    console.log(JSON.stringify(r, null, 2));
  }
}
