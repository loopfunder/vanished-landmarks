// 4D Chronological Timeline Promenade layout & historical metadata for Vanished Landmarks.
// Places all landmarks in chronological order along a sweeping museum-grade curved promenade.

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
