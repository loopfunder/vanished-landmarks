import assert from 'node:assert/strict';
import { mkdtempSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { deflateSync } from 'node:zlib';
import { scoreGltf } from '../tools/gauntlet-rubric.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    c ^= buf[i];
    for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1));
  }
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const typeBuf = Buffer.from(type, 'ascii');
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])), 0);
  return Buffer.concat([len, typeBuf, data, crc]);
}

function makeSolidPng(w, h, r, g, b) {
  const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 2; // RGB
  const raw = Buffer.alloc(h * (1 + w * 3));
  for (let y = 0; y < h; y++) {
    const row = y * (1 + w * 3);
    raw[row] = 0;
    for (let x = 0; x < w; x++) {
      raw[row + 1 + x * 3] = r;
      raw[row + 1 + x * 3 + 1] = g;
      raw[row + 1 + x * 3 + 2] = b;
    }
  }
  return Buffer.concat([sig, pngChunk('IHDR', ihdr), pngChunk('IDAT', deflateSync(raw)), pngChunk('IEND', Buffer.alloc(0))]);
}

test('gauntlet rubric accepts all real vanished-landmarks builds with zero degenerate textures', () => {
  const built = readdirSync(join(ROOT, 'parts')).filter((n) => /^p\d+$/.test(n)).sort();
  assert.ok(built.length >= 6);
  for (const id of built) {
    const res = scoreGltf(join(ROOT, 'parts', id, 'part.gltf'));
    assert.equal(res.metrics.degenerateImages, 0, `${id} unexpectedly flagged degenerate: ${res.metrics.degenerateImageNames}`);
    assert.ok(res.score >= 85, `${id} should remain Rung 3 Showcase (got ${res.score})`);
  }
});

test('gauntlet rubric rejects all-black and uniform flat-normal textures from scoring Rung 3 Showcase', () => {
  const dir = mkdtempSync(join(tmpdir(), 'vl-rubric-'));
  try {
    const blackAlb = makeSolidPng(64, 64, 0, 0, 0);
    const flatRough = makeSolidPng(64, 64, 128, 128, 128);
    const flatNorm = makeSolidPng(64, 64, 128, 128, 255);
    const imgs = [blackAlb, flatRough, flatNorm, blackAlb];
    const doc = {
      asset: { version: '2.0' },
      accessors: [{ count: 30000 }],
      meshes: Array.from({ length: 6 }, () => ({
        primitives: [{ attributes: { POSITION: 0, NORMAL: 0, TEXCOORD_0: 0 }, indices: 0 }],
      })),
      images: imgs.map((buf, i) => ({ name: `bad_${i}`, uri: `data:image/png;base64,${buf.toString('base64')}` })),
      textures: imgs.map((_, i) => ({ source: i })),
      materials: Array.from({ length: 5 }, () => ({
        pbrMetallicRoughness: {
          baseColorTexture: { index: 0 },
          metallicRoughnessTexture: { index: 1 },
          metallicFactor: 0.5,
        },
        normalTexture: { index: 2 },
      })),
    };
    const gltfPath = join(dir, 'part.gltf');
    writeFileSync(gltfPath, JSON.stringify(doc));
    const res = scoreGltf(gltfPath);
    assert.equal(res.metrics.degenerateImages, 4);
    assert.equal(res.metrics.validImages, 0);
    assert.equal(res.metrics.texturedMaterials, 0);
    assert.equal(res.metrics.normalMappedMaterials, 0);
    assert.equal(res.breakdown.textures, 0);
    assert.ok(res.score < 60, `degenerate model should score < 60, got ${res.score}`);
    assert.notEqual(res.tier, 'Rung 3 Showcase');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
