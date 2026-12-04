// Deterministic architectural monument blueprint SVG generator for Vanished Landmarks: 4D Time Machine.
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { eraForYear, parseYearFromTitle } from '../src/timeline.js';
import { isMainModule } from './desk-check/lib/common.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

const ERA_PALETTES = {
  ancient: { stroke: '#8c6222', fill: '#f5e8ce', accent: '#b5853b', badge: '#9c6f26' },
  'classical-medieval': { stroke: '#7f4225', fill: '#f4e3d7', accent: '#b56738', badge: '#8d4b2a' },
  nineteenth: { stroke: '#235948', fill: '#dff0e9', accent: '#b5853b', badge: '#225444' },
  twentieth: { stroke: '#5d2847', fill: '#f1e3ec', accent: '#b5853b', badge: '#6f3255' },
};

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function monumentSketch(item, pal, baseY, topY) {
  const s = `${item.title} ${item.detail?.summary || ''}`.toLowerCase();
  const h = Math.max(46, baseY - topY);
  const st = pal.stroke;
  const fl = pal.fill;
  const ac = pal.accent;
  const yAt = (frac) => (baseY - h * frac).toFixed(1);

  // 1. Classical Greek / Roman Portico & Pediment (Library of Alexandria, Temple of Artemis, Euston Arch, Temple of Bel, Peristyle)
  if (/portico|temple|propylaeum|peristyle|colonnade|sanctuary/.test(s)) {
    const cols = [76, 90, 104, 136, 150, 164];
    const colSvg = cols.map((cx) =>
      `<rect x="${cx - 3.5}" y="${yAt(0.68)}" width="7" height="${(h * 0.56).toFixed(1)}" fill="#fffdf8" stroke="${st}" stroke-width="1"/>`
      + `<rect x="${cx - 5}" y="${yAt(0.71)}" width="10" height="3" fill="${fl}" stroke="${st}" stroke-width="0.9"/>`
    ).join('');
    return `
      <rect x="64" y="${yAt(0.12)}" width="112" height="${(h * 0.12).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
      <rect x="69" y="${yAt(0.06)}" width="102" height="${(h * 0.06).toFixed(1)}" fill="#fffdf8" stroke="${st}" stroke-width="0.9"/>
      ${colSvg}
      <rect x="68" y="${yAt(0.77)}" width="104" height="${(h * 0.08).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
      <polygon points="62,${yAt(0.77)} 120,${yAt(0.98)} 178,${yAt(0.77)}" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
      <polygon points="78,${yAt(0.79)} 120,${yAt(0.93)} 162,${yAt(0.79)}" fill="#fffdf8" stroke="${ac}" stroke-width="0.9"/>`;
  }

  // 2. Vaulted Glass-and-Iron Transept / Station Hall / Conservatory (Crystal Palace, Penn Station, Sutro Baths, Broad Street Station)
  if (/crystal palace|transept|penn station|conservatory|train shed|waiting room|caracalla/.test(s)) {
    const r = 36;
    const springY = Number(yAt(0.56));
    return `
      <rect x="64" y="${yAt(0.46)}" width="112" height="${(h * 0.46).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
      <rect x="82" y="${yAt(0.56)}" width="76" height="${(h * 0.56).toFixed(1)}" fill="#fffdf8" stroke="${st}" stroke-width="1.2"/>
      <path d="M${120 - r},${springY} A${r},${(h * 0.42).toFixed(1)} 0 0 1 ${120 + r},${springY}Z" fill="${fl}" fill-opacity="0.7" stroke="${st}" stroke-width="1.4"/>
      <path d="M96,${springY} A24,${(h * 0.28).toFixed(1)} 0 0 1 144,${springY}" fill="none" stroke="${ac}" stroke-width="1"/>
      <line x1="120" y1="${yAt(0.98)}" x2="120" y2="${springY}" stroke="${st}" stroke-width="0.9"/>
      <line x1="102" y1="${yAt(0.86)}" x2="138" y2="${yAt(0.86)}" stroke="${st}" stroke-width="0.8" opacity="0.7"/>
      <path d="M94,${baseY}v-22a10,10 0 0 1 20,0v22Z" fill="${fl}" stroke="${st}" stroke-width="1"/>
      <path d="M126,${baseY}v-22a10,10 0 0 1 20,0v22Z" fill="${fl}" stroke="${st}" stroke-width="1"/>`;
  }

  // 3. Pagoda / East Asian Multi-Eave Monument (Porcelain Tower, Zhengyangmen Barbican)
  if (/pagoda|nanjing|peking|zhengyangmen|barbican/.test(s)) {
    const tiers = [0, 0.22, 0.44, 0.64, 0.80];
    const parts = tiers.map((f, i) => {
      const w = 68 - i * 10;
      const th = h * 0.16;
      const y = baseY - h * f - th;
      const ew = w + 18;
      return `<rect x="${(120 - w / 2).toFixed(1)}" y="${y.toFixed(1)}" width="${w}" height="${th.toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.1"/>`
        + `<path d="M${(120 - ew / 2).toFixed(1)},${(y + 2).toFixed(1)} Q120,${(y - 6).toFixed(1)} ${(120 + ew / 2).toFixed(1)},${(y + 2).toFixed(1)} L${(120 + w / 2).toFixed(1)},${(y + 5).toFixed(1)} L${(120 - w / 2).toFixed(1)},${(y + 5).toFixed(1)}Z" fill="${st}" fill-opacity="0.22" stroke="${st}" stroke-width="1"/>`;
    });
    return parts.join('') + `<line x1="120" y1="${yAt(1.0)}" x2="120" y2="${yAt(0.92)}" stroke="${ac}" stroke-width="2"/>`;
  }

  // 4. Lighthouse / Classical Spire / Campanile / Skyscraper Crown (Pharos, Singer Building, Madison Square Garden, St. Paul, Cluny)
  if (/lighthouse|pharos|singer|madison|cathedral|abbey|cluny|tower/.test(s)) {
    return `
      <polygon points="88,${baseY} 152,${baseY} 142,${yAt(0.42)} 98,${yAt(0.42)}" fill="${fl}" stroke="${st}" stroke-width="1.3"/>
      <polygon points="100,${yAt(0.42)} 140,${yAt(0.42)} 133,${yAt(0.74)} 107,${yAt(0.74)}" fill="#fffdf8" stroke="${st}" stroke-width="1.2"/>
      <rect x="108" y="${yAt(0.86)}" width="24" height="${(h * 0.12).toFixed(1)}" fill="${ac}" fill-opacity="0.28" stroke="${ac}" stroke-width="1.2"/>
      <polygon points="120,${yAt(1.0)} 106,${yAt(0.86)} 134,${yAt(0.86)}" fill="${st}" fill-opacity="0.26" stroke="${st}" stroke-width="1.1"/>
      <path d="M112,${baseY}v-18a8,8 0 0 1 16,0v18Z" fill="#fffdf8" stroke="${st}" stroke-width="1.1"/>`;
  }

  // 5. Ancient Portal / Crenelated Gate / Cliff Niche / Terraced Arcade (Ishtar Gate, Hanging Gardens, Bamiyan, London Bridge, Hippodrome)
  if (/gate|gardens|bamiyan|niche|bridge|hippodrome|palace|nonsuch|colossus/.test(s)) {
    return `
      <rect x="66" y="${yAt(0.56)}" width="108" height="${(h * 0.56).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
      <rect x="74" y="${yAt(0.84)}" width="28" height="${(h * 0.84).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
      <rect x="138" y="${yAt(0.84)}" width="28" height="${(h * 0.84).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
      <path d="M104,${baseY}V${yAt(0.36)}a16,16 0 0 1 32,0V${baseY}Z" fill="#fffdf8" stroke="${st}" stroke-width="1.3"/>
      <path d="M74,${yAt(0.84)}h6v-5h6v5h6v-5h6v5h4" fill="none" stroke="${ac}" stroke-width="1.2"/>
      <path d="M138,${yAt(0.84)}h6v-5h6v5h6v-5h6v5h4" fill="none" stroke="${ac}" stroke-width="1.2"/>`;
  }

  // 6. Modernist / Terraced Civic Pavilion (Imperial Hotel, Skylon, Palace of the Soviets, Stock Exchange, Kowloon)
  return `
    <rect x="64" y="${yAt(0.28)}" width="112" height="${(h * 0.28).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
    <rect x="78" y="${yAt(0.56)}" width="84" height="${(h * 0.28).toFixed(1)}" fill="#fffdf8" stroke="${st}" stroke-width="1.2"/>
    <rect x="94" y="${yAt(0.80)}" width="52" height="${(h * 0.24).toFixed(1)}" fill="${fl}" stroke="${st}" stroke-width="1.2"/>
    <path d="M98,${yAt(0.80)} Q120,${yAt(0.98)} 142,${yAt(0.80)}Z" fill="${ac}" fill-opacity="0.28" stroke="${ac}" stroke-width="1.2"/>
    <path d="M108,${baseY}v-16a12,12 0 0 1 24,0v16Z" fill="#fffdf8" stroke="${st}" stroke-width="1.1"/>`;
}

function renderSvg(item, built = false) {
  const parsed = parseYearFromTitle(item.title);
  const era = eraForYear(parsed.year);
  const pal = ERA_PALETTES[era.id] ?? ERA_PALETTES.nineteenth;
  const hb = item.spec?.height_band ?? { min_m: 6, max_m: 65 };
  const shortTitle = item.title.length > 24 ? `${item.title.slice(0, 23)}…` : item.title;
  const baseY = 146;
  const topY = 50;
  const sketch = monumentSketch(item, pal, baseY, topY);
  const idUpper = item.item_id.toUpperCase();

  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180" width="240" height="180">
  <defs>
    <clipPath id="hdr"><rect x="10" y="6" width="156" height="22"/></clipPath>
    <pattern id="grid" width="12" height="12" patternUnits="userSpaceOnUse">
      <path d="M 12 0 L 0 0 0 12" fill="none" stroke="#e5dccb" stroke-width="0.6"/>
    </pattern>
  </defs>
  <rect width="240" height="180" rx="8" fill="#f7f2e8" stroke="#d8cebc" stroke-width="1"/>
  <rect x="12" y="34" width="216" height="118" rx="4" fill="url(#grid)"/>
  <g clip-path="url(#hdr)">
    <text x="12" y="21" font-family="ui-sans-serif,system-ui,sans-serif" font-size="8.4" font-weight="600" fill="#231f19">${esc(idUpper)} ${esc(shortTitle)}</text>
  </g>
  <rect x="170" y="9" width="60" height="16" rx="8" fill="${pal.badge}"/>
  <text x="200" y="20" text-anchor="middle" font-family="ui-sans-serif,system-ui,sans-serif" font-size="7.1" font-weight="600" fill="#ffffff">${esc(parsed.shortYear.toUpperCase())}</text>
  <line x1="12" y1="30" x2="228" y2="30" stroke="#dfd6c5" stroke-width="1"/>

  <ellipse cx="120" cy="${baseY + 2}" rx="74" ry="5" fill="${pal.accent}" fill-opacity="0.16" stroke="${pal.accent}" stroke-width="0.8"/>
  <line x1="18" y1="${baseY}" x2="222" y2="${baseY}" stroke="#7e7365" stroke-width="1.3"/>
  <line x1="120" y1="40" x2="120" y2="${baseY}" stroke="${pal.stroke}" stroke-opacity="0.2" stroke-width="0.8" stroke-dasharray="3 3"/>

  ${sketch}

  <text x="220" y="46" text-anchor="end" font-family="ui-monospace,monospace" font-size="6.6" fill="#6f6659">${esc(era.label.toUpperCase())}</text>
  <text x="18" y="46" font-family="ui-monospace,monospace" font-size="6.6" fill="#6f6659">${hb.min_m}–${hb.max_m}m</text>
  <text x="12" y="168" font-family="ui-monospace,monospace" font-size="7.3" fill="#5b5347">LANDMARK ${esc(idUpper)} · ERA ARCHIVE</text>
  <text x="228" y="168" text-anchor="end" font-family="ui-monospace,monospace" font-size="7.3" font-weight="700" fill="${built ? '#225444' : pal.badge}">${built ? 'RECONSTRUCTED' : 'OPEN'}</text>
</svg>
`;
}

function detectBuiltParts(root) {
  const partsDir = join(root, 'parts');
  const set = new Set();
  if (!existsSync(partsDir)) return set;
  for (const name of readdirSync(partsDir)) {
    if (/^p\d{3}$/.test(name) && existsSync(join(partsDir, name, 'part.gltf'))) {
      set.add(name);
    }
  }
  return set;
}

export function generateAllThumbs(root = ROOT, builtSet = detectBuiltParts(root)) {
  const itemsDir = join(root, 'desk/items');
  const thumbsDir = join(root, 'thumbs');
  mkdirSync(thumbsDir, { recursive: true });
  const files = readdirSync(itemsDir).filter((f) => /^p\d{3}\.json$/.test(f)).sort();
  for (const file of files) {
    const item = JSON.parse(readFileSync(join(itemsDir, file), 'utf8'));
    const isBuilt = builtSet.has(item.item_id);
    const svg = renderSvg(item, isBuilt);
    writeFileSync(join(thumbsDir, `slot-${item.item_id}.svg`), svg, 'utf8');
    if (isBuilt) {
      writeFileSync(join(thumbsDir, `${item.item_id}.svg`), svg, 'utf8');
    }
  }
  return files.length;
}

if (isMainModule(import.meta)) {
  const n = generateAllThumbs(ROOT, detectBuiltParts(ROOT));
  console.log(`Generated ${n} landmark blueprint SVG thumbnails in thumbs/`);
}
