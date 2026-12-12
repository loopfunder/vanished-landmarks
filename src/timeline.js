// 4D Chronological Timeline Promenade layout & historical metadata for Vanished Landmarks.
// Places all landmarks in chronological order along a sweeping museum-grade curved promenade.
import { fitOrbitToPoints, framingScale } from './piece-budget.js';

export const PROMENADE_RADIUS = 260;
export const PROMENADE_SPAN_RAD = (148 * Math.PI) / 180; // -74 deg (Ancient) to +74 deg (20th Century)
export const PLINTH_OFFSET = 27; // Radial distance from central walkway spine to plinth center
export const PLINTH_RADIUS = 16.2; // Circular monument plinth radius (32.4 m diameter)
export const WALKWAY_HALF_WIDTH = 7.5;

export const ERAS = [
  {
    id: 'ancient',
    label: 'Ancient World',
    rangeLabel: '600 BCE – 1 BCE',
    colorHex: '#b5853b',
    colorInt: 0xb5853b,
    test: (year) => year < 0,
  },
  {
    id: 'classical-medieval',
    label: 'Classical & Medieval',
    rangeLabel: '1 CE – 1699',
    colorHex: '#9c5633',
    colorInt: 0x9c5633,
    test: (year) => year >= 0 && year < 1800,
  },
  {
    id: 'nineteenth',
    label: '19th Century',
    rangeLabel: '1800 – 1899',
    colorHex: '#2c6e5a',
    colorInt: 0x2c6e5a,
    test: (year) => year >= 1800 && year < 1900,
  },
  {
    id: 'twentieth',
    label: '20th Century',
    rangeLabel: '1900 – 1999',
    colorHex: '#6f3255',
    colorInt: 0x6f3255,
    test: (year) => year >= 1900,
  },
];

export const MONUMENT_META = {
  p001: { shortName: 'Penn Station', location: 'New York City, USA', status: 'Demolished 1963', style: 'Beaux-Arts / Roman Revival' },
  p002: { shortName: 'Crystal Palace', location: 'Hyde Park, London, UK', status: 'Destroyed by fire 1936', style: 'Victorian Cast-Iron & Glass' },
  p003: { shortName: 'Library of Alexandria', location: 'Alexandria, Ptolemaic Egypt', status: 'Lost in antiquity', style: 'Hellenistic / Ptolemaic' },
  p004: { shortName: 'Sutro Baths', location: 'San Francisco, USA', status: 'Destroyed by fire 1966', style: 'Victorian Glass Conservatory' },
  p005: { shortName: 'Old London Bridge', location: 'River Thames, London, UK', status: 'Demolished 1831', style: 'Medieval Stone & Timber' },
  p006: { shortName: 'Temple of Artemis', location: 'Ephesus, Ionia (Turkey)', status: 'Destroyed c. 268–401 CE', style: 'Greek Ionic Dipteros' },
  p007: { shortName: 'Pharos of Alexandria', location: 'Pharos Island, Alexandria', status: 'Collapsed by 14th c.', style: 'Hellenistic Limestone Tower' },
  p008: { shortName: 'Old St. Paul Cathedral', location: 'London, UK', status: 'Destroyed in Great Fire 1666', style: 'Norman & Gothic Cathedral' },
  p009: { shortName: 'Kowloon Walled City', location: 'Kowloon, Hong Kong', status: 'Demolished 1993–1994', style: 'Vernacular High-Density' },
  p010: { shortName: 'Colossus Harbor Plinth', location: 'Rhodes, Greece', status: 'Toppled by earthquake 226 BCE', style: 'Hellenistic Harbor Bastion' },
  p011: { shortName: 'Singer Building', location: 'Lower Manhattan, New York', status: 'Demolished 1968', style: 'Beaux-Arts Skyscraper' },
  p012: { shortName: 'Porcelain Tower', location: 'Nanjing, China', status: 'Destroyed 1856', style: 'Ming Dynasty Glazed Pagoda' },
  p013: { shortName: 'Palace of the Soviets', location: 'Moscow, USSR', status: 'Unbuilt (foundations flooded)', style: 'Stalinist Monumental' },
  p014: { shortName: 'Old Madison Sq. Garden', location: 'Manhattan, New York', status: 'Demolished 1925', style: 'Moorish-Renaissance' },
  p015: { shortName: 'Hippodrome Spina', location: 'Constantinople (Istanbul)', status: 'Dismantled after 1204', style: 'Byzantine Civic Arcade' },
  p016: { shortName: 'Baths of Caracalla', location: 'Rome, Italy', status: 'Ruined after 537 CE', style: 'Imperial Roman Vaulting' },
  p017: { shortName: 'Chrystal Pier Pavilion', location: 'Santa Monica, California', status: 'Lost in mid-20th c.', style: 'Beaux-Arts Seaside Pavilion' },
  p018: { shortName: 'Zhengyangmen Barbican', location: 'Beijing, China', status: 'Demolished 1915', style: 'Ming–Qing Fortification' },
  p019: { shortName: 'Bamiyan Great Niche', location: 'Bamiyan Valley, Afghanistan', status: 'Destroyed 2001', style: 'Gandharan Rock-Cut' },
  p020: { shortName: 'Imperial Hotel Tokyo', location: 'Chiyoda, Tokyo, Japan', status: 'Demolished 1968', style: 'Mayan Revival / Prairie' },
  p021: { shortName: 'Ishtar Gate', location: 'Babylon, Mesopotamia', status: 'Excavated in fragments', style: 'Neo-Babylonian Glazed Brick' },
  p022: { shortName: 'Temple of Bel', location: 'Palmyra, Syria', status: 'Destroyed 2015', style: 'Greco-Roman / Near Eastern' },
  p023: { shortName: 'Cluny Abbey III', location: 'Cluny, Burgundy, France', status: 'Dismantled 1798–1823', style: 'Burgundian Romanesque' },
  p024: { shortName: 'Euston Arch', location: 'Camden, London, UK', status: 'Demolished 1961', style: 'Greek Doric Revival' },
  p025: { shortName: 'Nonsuch Palace', location: 'Surrey, England', status: 'Demolished 1682', style: 'Tudor Renaissance' },
  p026: { shortName: 'Columbian Peristyle', location: 'Jackson Park, Chicago', status: 'Burned 1894', style: 'Beaux-Arts White City' },
  p027: { shortName: 'Broad Street Station', location: 'Philadelphia, USA', status: 'Demolished 1953', style: 'Victorian Gothic Revival' },
  p028: { shortName: 'Hanging Gardens', location: 'Babylon / Nineveh', status: 'Lost in antiquity', style: 'Ancient Terraced Vaults' },
  p029: { shortName: 'Skylon & Dome', location: 'South Bank, London, UK', status: 'Dismantled 1952', style: 'Mid-Century Modernist' },
  p030: { shortName: 'Chicago Stock Exchange', location: 'Chicago, USA', status: 'Demolished 1972', style: 'Chicago School Terracotta' },
};

export function parseYearFromTitle(title) {
  const s = String(title || '');
  const paren = s.match(/\(([^)]+)\)\s*$/);
  const raw = paren ? paren[1].trim() : '';
  const bce = raw.match(/(c\.\s*)?(\d{1,4})\s*BCE/i);
  if (bce) {
    const n = Number(bce[2]);
    return {
      year: -n,
      yearLabel: `${bce[1] ? 'c. ' : ''}${n} BCE`,
      shortYear: `${n} BCE`,
    };
  }
  const ce = raw.match(/(c\.\s*|Unbuilt\s+)?(\d{1,4})(\s*CE)?/i);
  if (ce) {
    const n = Number(ce[2]);
    const prefix = ce[1] ? ce[1].trim() + ' ' : '';
    const suffix = ce[3] ? ' CE' : (n < 1000 ? ' CE' : '');
    return {
      year: n,
      yearLabel: `${prefix}${n}${suffix}`.trim(),
      shortYear: `${n}${n < 1000 ? ' CE' : ''}`,
    };
  }
  return { year: 1900, yearLabel: 'Undated', shortYear: 'Archive' };
}

export function eraForYear(year) {
  return ERAS.find((e) => e.test(year)) ?? ERAS[ERAS.length - 1];
}

export function spinePointAt(t) {
  const clamped = Math.max(0, Math.min(1, t));
  const angle = (-0.5 + clamped) * PROMENADE_SPAN_RAD;
  const x = Math.sin(angle) * PROMENADE_RADIUS;
  const z = PROMENADE_RADIUS - Math.cos(angle) * PROMENADE_RADIUS;
  const radX = Math.sin(angle);
  const radZ = -Math.cos(angle);
  const tanX = Math.cos(angle);
  const tanZ = Math.sin(angle);
  return { x, z, angle, radX, radZ, tanX, tanZ };
}

export function buildTimelineLayout(items) {
  const enriched = items.map((item) => {
    const title = item.part?.title ?? item.title;
    const parsed = parseYearFromTitle(title);
    const era = eraForYear(parsed.year);
    const meta = MONUMENT_META[item.id] ?? {
      shortName: title.replace(/\s*\([^)]*\)\s*$/, '').slice(0, 22),
      location: 'Historical Archive',
      status: 'Lost Landmark',
      style: 'Historical Reconstruction',
    };
    return {
      ...item,
      displayTitle: title,
      year: parsed.year,
      yearLabel: parsed.yearLabel,
      shortYear: parsed.shortYear,
      era,
      location: meta.location,
      shortName: meta.shortName,
      historicalStatus: meta.status,
      architecturalStyle: meta.style,
    };
  });

  enriched.sort((a, b) => a.year - b.year || a.id.localeCompare(b.id));

  const count = Math.max(1, enriched.length);
  const ordered = enriched.map((entry, idx) => {
    const t = count > 1 ? idx / (count - 1) : 0.5;
    const sp = spinePointAt(t);
    const side = idx % 2 === 0 ? 1 : -1; // alternate outer (+1) and inner (-1) terrace
    const x = sp.x + sp.radX * (side * PLINTH_OFFSET);
    const z = sp.z + sp.radZ * (side * PLINTH_OFFSET);
    // Face inward toward the central timeline promenade walkway
    const facingYaw = side > 0
      ? Math.atan2(-sp.radX, -sp.radZ)
      : Math.atan2(sp.radX, sp.radZ);

    return {
      ...entry,
      timelineIndex: idx,
      t,
      side,
      position: { x, y: 0, z },
      spine: { x: sp.x, y: 0, z: sp.z, radX: sp.radX, radZ: sp.radZ, tanX: sp.tanX, tanZ: sp.tanZ },
      angle: sp.angle,
      facingYaw,
      plinthRadius: PLINTH_RADIUS,
    };
  });

  const byId = new Map(ordered.map((entry) => [entry.id, entry]));

  // Era spans along the promenade for milestone arches / brass markers
  const eraSpans = ERAS.map((era) => {
    const members = ordered.filter((e) => e.era.id === era.id);
    if (!members.length) return { ...era, count: 0, builtCount: 0, startT: 0, endT: 0, midT: 0, firstId: null };
    const startT = members[0].t;
    const endT = members[members.length - 1].t;
    return {
      ...era,
      count: members.length,
      builtCount: members.filter((m) => m.built).length,
      startT,
      endT,
      midT: (startT + endT) * 0.5,
      firstId: members[0].id,
      members,
    };
  });

  return { ordered, byId, eraSpans };
}

// Points that outline the whole promenade for the overview: the outer edge of every plinth on both
// terraces along the arc, at ground level and at a typical monument height.
export function arcFramePoints({ samples = 24, height = 24 } = {}) {
  const reach = PLINTH_OFFSET + PLINTH_RADIUS;
  const pts = [];
  for (let i = 0; i <= samples; i++) {
    const sp = spinePointAt(i / samples);
    for (const side of [1, -1]) {
      const x = sp.x + sp.radX * side * reach;
      const z = sp.z + sp.radZ * side * reach;
      pts.push({ x, y: 0, z }, { x, y: height, z });
    }
  }
  return pts;
}

function orbitDir(theta, phi) {
  return { x: Math.sin(phi) * Math.sin(theta), y: Math.cos(phi), z: Math.sin(phi) * Math.cos(theta) };
}

// Viewing angles from the walkway, in degrees. Look along the temple portico and
// through the courtyard. Use the gap between opposite plots for a tall skyline.
const VIEWS = {
  p001: [22, 19], p002: [23, 21], p003: [-21, 20], p004: [-20, 21],
  p005: [20, 14], p006: [0, 17], p007: [-25, 15], p009: [6, 19],
  p011: [0, 13], p021: [-16, 15],
};

// Most fronts are on local +Z. Kowloon's open court faces east (+X).
export function modelYaw(entry) {
  // Angle these on their plinths so the approach passes between opposing roofs.
  if (entry.id === 'p006') return entry.facingYaw + Math.PI / 10;
  if (entry.id === 'p011') return entry.facingYaw + Math.PI / 9;
  if (entry.id === 'p009') return entry.facingYaw - Math.PI / 2;
  return entry.facingYaw;
}

// Fit the *rotated* registry bounds, leaving separate bands for the maker and caption.
// Unlike backing off by height alone, this also frames a very low, wide temple.
export function planMonumentFocus(entry, { aspect, fovDeg = 44, topInset = 0, bottomInset = 0 }) {
  const { x, z } = entry.position;
  const { min, max } = entry.geometry?.bounds ?? { min: [-10, 0, -10], max: [10, 18, 10] };
  const yaw = modelYaw(entry);
  const points = [];
  for (const dx of [min[0], max[0]]) {
    for (const y of [min[1], max[1]]) {
      for (const dz of [min[2], max[2]]) {
        points.push({
          x: x + dx * Math.cos(yaw) + dz * Math.sin(yaw),
          y,
          z: z + dz * Math.cos(yaw) - dx * Math.sin(yaw),
        });
      }
    }
  }
  const [azimuth, elevation] = VIEWS[entry.id] ?? [0, 17];
  const theta = entry.facingYaw + azimuth * Math.PI / 180;
  const phi = (90 - elevation) * Math.PI / 180;
  const free = Math.max(0.4, 1 - topInset - bottomInset);
  const ty = Math.tan(fovDeg * Math.PI / 360);
  const { target, distance } = fitOrbitToPoints({
    points, target: { x, y: (min[1] + max[1]) / 2, z }, dir: orbitDir(theta, phi),
    aspect: aspect / free, fovDeg: 2 * Math.atan(ty * free) * 180 / Math.PI, margin: 0.075,
  });
  // Lower the aim along screen-up by the difference between the two bands.
  const shift = (bottomInset - topInset) * ty * distance;
  target.x += Math.sin(theta) * Math.cos(phi) * shift;
  target.y -= Math.sin(phi) * shift;
  target.z += Math.cos(theta) * Math.cos(phi) * shift;
  return { target, radius: distance, theta, phi };
}

// Orbit camera for the full-arc overview. Landscape canvases keep the long-standing view across the
// crescent. Seen that way the arc is close to 600 m wide, so an upright phone would have to back off
// past a kilometre to fit it; instead the camera swings round to look along the arc, the ancient end
// at the top and the 20th century nearest, and backs off exactly as far as it takes to fit both ends.
export function planOverview({ aspect, fovDeg = 44, points = arcFramePoints(), maxRadius = 560, bottomInset = 0 } = {}) {
  const a = Number.isFinite(aspect) && aspect > 0 ? aspect : 16 / 9;
  const fit = framingScale(a);
  if (a >= 1) {
    return {
      target: { x: 0, y: 8, z: 95 },
      radius: Math.min(maxRadius, 420 * fit),
      theta: 0.02,
      phi: 1.04 - 0.16 * Math.min(1, Math.max(0, fit - 1)),
    };
  }
  const theta = Math.PI / 2;
  const phi = 0.92;
  const dir = orbitDir(theta, phi);
  // `bottomInset` is the share of the canvas height covered at the bottom (the caption): fit the arc
  // into the part above it, then lower the aim point so the arc sits in that part.
  const inset = Math.min(0.5, Math.max(0, bottomInset || 0));
  const ty = Math.tan((fovDeg * Math.PI) / 360);
  const free = 1 - inset;
  const fovFree = (2 * Math.atan(ty * free) * 180) / Math.PI;
  const solved = fitOrbitToPoints({ points, target: { x: 0, y: 8, z: 95 }, dir, fovDeg: fovFree, aspect: a / free, margin: 0.04 });
  const target = { ...solved.target };
  if (inset > 0) {
    // Screen-up direction of the orbit camera.
    const f = { x: -dir.x, y: -dir.y, z: -dir.z };
    const rl = Math.hypot(f.z, f.x) || 1;
    const r = { x: -f.z / rl, y: 0, z: f.x / rl };
    const u = { x: r.y * f.z - r.z * f.y, y: r.z * f.x - r.x * f.z, z: r.x * f.y - r.y * f.x };
    const shift = inset * ty * solved.distance;
    target.x -= u.x * shift;
    target.y -= u.y * shift;
    target.z -= u.z * shift;
  }
  return { target, radius: solved.distance, theta, phi };
}
