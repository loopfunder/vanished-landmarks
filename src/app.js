// Application controller for Vanished Landmarks: 4D Time Machine.
// Zero innerHTML usage: all text rendered via textContent.
import { createTimelineViewer } from './viewer3d.js';
import { buildTimelineLayout } from './timeline.js';
import { claimUrl, relativeTime, slotLabel, watchActivity } from './activity.js';
import { createPresenceController } from './presence.js';

const stageEl = document.getElementById('stage');
const plateLayer = document.getElementById('plate-layer');
const inspectorEl = document.getElementById('inspector');
const listEl = document.getElementById('monument-list');
const creditsEl = document.getElementById('credits-list');
const statsEl = document.getElementById('archive-stats');
const eraFilterEl = document.getElementById('era-filter');
const modeOrbitBtn = document.getElementById('mode-orbit');
const modeWalkBtn = document.getElementById('mode-walk');
const walkControlsEl = document.getElementById('walk-controls');
const lightingBtn = document.getElementById('lighting-toggle');
const overviewBtn = document.getElementById('btn-overview');
const builtChipsEl = document.getElementById('built-chips');
const eraJumpChipsEl = document.getElementById('era-jump-chips');
const eraRangeEl = document.getElementById('era-range');
const eraPrevBtn = document.getElementById('era-prev');
const eraNextBtn = document.getElementById('era-next');
const scrubberCaptionEl = document.getElementById('scrubber-caption');
const hudEraEl = document.getElementById('hud-era');
const hudTitleEl = document.getElementById('hud-title');
const liveToggle = document.getElementById('live-toggle');
const liveStatusEl = document.getElementById('live-status');
const presenceToggle = document.getElementById('presence-toggle');

let indexData = null;
let timeline = null;
let selectedId = null;
let liveMap = new Map();
let duskMode = false;

function contributorHref(handle, projectSlug = 'vanished-landmarks') {
  const h = String(handle || '').trim();
  if (h.startsWith('@') && h.length > 1) return `https://github.com/${encodeURIComponent(h.slice(1))}`;
  if (h) return `https://loopfunder.com/help-build/${projectSlug}/by/${encodeURIComponent(h)}`;
  return `https://loopfunder.com/help-build/${projectSlug}`;
}

function makeLink(href, text, className = '', external = true) {
  const a = document.createElement('a');
  if (className) a.className = className;
  a.href = href;
  a.textContent = text;
  if (external) {
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
  }
  return a;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const viewer = createTimelineViewer({
  container: stageEl,
  plateLayer,
  onSelect: (id) => selectMonument(id, { fly: true, push: true }),
});

function setOrbitModeUI() {
  modeOrbitBtn.classList.add('is-active');
  modeWalkBtn.classList.remove('is-active');
  walkControlsEl.hidden = true;
}

function syncActiveUI(entry) {
  eraRangeEl.value = String(entry.timelineIndex);
  scrubberCaptionEl.textContent = `${entry.yearLabel} · ${entry.era.label} · ${entry.displayTitle}`;
  hudEraEl.textContent = `${entry.yearLabel} · ${entry.era.label} · ${entry.location}`;
  hudTitleEl.textContent = entry.displayTitle;

  for (const chip of builtChipsEl.querySelectorAll('.era-chip')) {
    const active = chip.dataset.id === entry.id;
    chip.classList.toggle('is-active', active);
    if (active && builtChipsEl.scrollWidth > builtChipsEl.clientWidth) {
      builtChipsEl.scrollLeft = chip.offsetLeft - (builtChipsEl.clientWidth - chip.offsetWidth) / 2;
    }
  }
  for (const card of listEl.querySelectorAll('.plot-card')) {
    card.classList.toggle('is-selected', card.dataset.id === entry.id);
  }
}

function selectMonument(id, { fly = false, instant = false, push = false } = {}) {
  const entry = timeline?.byId.get(id);
  if (!entry) return false;
  selectedId = id;
  const hash = `#${id}`;
  if (push && window.location.hash !== hash) window.history.pushState(null, '', hash);
  viewer.selectItem(id);
  syncActiveUI(entry);
  if (fly) {
    setOrbitModeUI();
    viewer.focusMonument(id, { instant });
  }
  renderInspector(entry);
  return true;
}

function selectDefaultMonument() {
  if (!timeline) return;
  // Prefer Crystal Palace (1851, center of the promenade) or the first built monument
  const preferred = timeline.byId.get('p002')?.built
    ? timeline.byId.get('p002')
    : (timeline.ordered.find((e) => e.built) ?? timeline.ordered[0]);
  if (preferred) selectMonument(preferred.id, { fly: true, instant: true });
}

function showStage() {
  const rect = stageEl.getBoundingClientRect();
  if (rect.top < 0 || rect.bottom > window.innerHeight) {
    stageEl.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
      block: 'center',
    });
  }
}

function restoreMonumentFromHash() {
  const id = window.location.hash.slice(1);
  if (!id || !timeline?.byId.has(id)) return false;
  showStage();
  return selectMonument(id, { fly: true });
}

window.addEventListener('hashchange', () => {
  if (!timeline) return;
  if (window.location.hash && timeline.byId.has(window.location.hash.slice(1))) {
    restoreMonumentFromHash();
  } else {
    showOverview();
  }
});

function renderTimelineControls() {
  if (!timeline) return;
  eraRangeEl.min = '0';
  eraRangeEl.max = String(Math.max(0, timeline.ordered.length - 1));

  // Clickable chips for built landmarks in chronological order
  builtChipsEl.replaceChildren();
  const builtEntries = timeline.ordered.filter((e) => e.built);
  for (const entry of builtEntries) {
    const chip = el('button', 'era-chip');
    chip.type = 'button';
    chip.dataset.id = entry.id;
    const dot = el('span', 'chip-dot');
    dot.style.background = entry.era.colorHex;
    const label = el('span', '', `${entry.shortYear} · ${entry.shortName}`);
    chip.append(dot, label);
    chip.addEventListener('click', () => {
      selectMonument(entry.id, { fly: true, push: true });
      showStage();
    });
    builtChipsEl.appendChild(chip);
  }
  if (!builtEntries.length) {
    builtChipsEl.appendChild(el('span', 'dock-label', 'No reconstructed monuments yet'));
  }

  // Era quick-jump buttons
  eraJumpChipsEl.replaceChildren();
  for (const span of timeline.eraSpans) {
    if (!span.count) continue;
    const btn = el('button', 'era-mini-btn', span.label);
    btn.type = 'button';
    btn.title = `${span.rangeLabel} (${span.count} monuments)`;
    btn.addEventListener('click', () => {
      const target = span.members.find((m) => m.built) ?? span.members[0];
      if (target) {
        selectMonument(target.id, { fly: true, push: true });
        showStage();
      }
    });
    eraJumpChipsEl.appendChild(btn);
  }
}

function renderInspector(entry) {
  inspectorEl.replaceChildren();

  const head = el('div', 'insp-head');
  head.appendChild(el('span', 'insp-id', `${entry.id.toUpperCase()} · ${entry.yearLabel}`));
  const badges = el('div', 'insp-badges');
  badges.append(
    el('span', `badge ${entry.built ? 'badge-built' : 'badge-open'}`, entry.built ? 'Reconstructed' : 'Open'),
    el('span', `badge badge-${entry.tier}`, entry.tier),
  );
  head.appendChild(badges);
  inspectorEl.appendChild(head);

  inspectorEl.appendChild(el('h3', 'insp-title', entry.displayTitle));
  inspectorEl.appendChild(el('p', 'insp-context', `${entry.era.label} · ${entry.location}`));

  if (entry.preview) {
    const img = document.createElement('img');
    img.className = 'insp-preview';
    img.src = entry.preview;
    img.alt = `${entry.displayTitle} architectural blueprint`;
    inspectorEl.appendChild(img);
  }

  inspectorEl.appendChild(el('p', 'insp-summary', entry.part?.note ?? entry.detail.summary));

  const meta = el('dl', 'insp-meta');
  const addRow = (k, v) => {
    meta.append(el('dt', '', k), el('dd', '', v));
  };
  addRow('Era', `${entry.era.label} (${entry.yearLabel})`);
  addRow('Location', entry.location);
  addRow('Architecture', entry.architecturalStyle);
  addRow('Historical status', entry.historicalStatus);
  addRow('Archive status', entry.built ? 'Reconstructed in 3D' : 'Open commission');

  if (entry.built && entry.geometry) {
    const maker = entry.builder || 'archive-builder';
    const makerDd = el('dd', '');
    makerDd.appendChild(makeLink(contributorHref(maker, 'vanished-landmarks'), maker, 'credit-link'));
    meta.append(el('dt', '', 'Reconstructed by'), makerDd);
    addRow('Height', `${entry.geometry.height_m} m`);
    addRow('Geometry', `${entry.geometry.triangles.toLocaleString()} tris · ${entry.geometry.materials} PBR mats`);
    addRow('Bundle', `${(entry.part.total_bytes / 1024).toFixed(1)} KB (${entry.part.licence})`);
  } else {
    const liveRow = liveMap.get(entry.id);
    if (liveRow) addRow('Desk activity', slotLabel(liveRow));
    addRow('Height envelope', `${entry.height_band.min_m} to ${entry.height_band.max_m} m`);
    addRow('Estimated effort', `${entry.detail.effort.model} (~${entry.detail.effort.minutes} min)`);
  }
  inspectorEl.appendChild(meta);

  const actions = el('div', 'insp-actions');
  const flyBtn = el('button', 'btn', 'Fly to monument');
  flyBtn.type = 'button';
  flyBtn.addEventListener('click', () => {
    selectMonument(entry.id, { fly: true, push: true });
    showStage();
  });
  actions.appendChild(flyBtn);

  if (!entry.built) {
    const claim = document.createElement('a');
    claim.className = 'btn btn-primary';
    claim.href = claimUrl(entry.id);
    claim.target = '_blank';
    claim.rel = 'noopener noreferrer';
    claim.textContent = 'Claim reconstruction ticket';
    actions.appendChild(claim);
  }
  inspectorEl.appendChild(actions);

  const needsHead = el('h4', 'insp-sub', 'Reconstruction requirements');
  const ul = el('ul', 'insp-needs');
  for (const n of entry.detail.needs) {
    ul.appendChild(el('li', '', n));
  }
  inspectorEl.append(needsHead, ul);
}

function renderList() {
  if (!timeline) return;
  const filter = eraFilterEl.value;
  listEl.replaceChildren();

  for (const entry of timeline.ordered) {
    if (filter === 'built' && !entry.built) continue;
    if (filter === 'open' && entry.built) continue;
    if (['ancient', 'classical-medieval', 'nineteenth', 'twentieth'].includes(filter) && entry.era.id !== filter) continue;
    if (['starter', 'standard', 'showcase'].includes(filter) && entry.tier !== filter) continue;

    const card = el('button', `plot-card ${entry.built ? 'is-built' : 'is-open'}`);
    card.type = 'button';
    card.dataset.id = entry.id;
    card.style.setProperty('--era-color', entry.era.colorHex);
    if (entry.id === selectedId) card.classList.add('is-selected');

    const top = el('div', 'card-top');
    top.append(
      el('span', 'card-id', `${entry.yearLabel} · ${entry.id.toUpperCase()}`),
      el('span', `badge ${entry.built ? 'badge-built' : `badge-${entry.tier}`}`, entry.built ? 'Reconstructed' : entry.tier),
    );
    card.appendChild(top);
    card.appendChild(el('div', 'card-title', entry.displayTitle));
    card.appendChild(el('div', 'card-loc', `${entry.location} · ${entry.historicalStatus}`));

    const subText = entry.built
      ? `${entry.builder} · ${entry.geometry?.height_m ?? 0} m · ${(entry.geometry?.triangles ?? 0).toLocaleString()} tris`
      : `${entry.era.label} · ${entry.detail.effort.model} effort`;
    card.appendChild(el('div', 'card-sub', subText));

    const liveRow = liveMap.get(entry.id);
    if (!entry.built && liveRow) {
      card.appendChild(el('div', 'card-live', slotLabel(liveRow)));
    }
    card.addEventListener('click', () => {
      selectMonument(entry.id, { fly: true, push: true });
      showStage();
    });
    listEl.appendChild(card);
  }
}

function renderCredits() {
  creditsEl.replaceChildren();
  const entries = indexData.credits ?? [];
  if (!entries.length) {
    creditsEl.appendChild(el('li', 'credit-row', 'Reconstructions appear here as monuments are verified and published.'));
    return;
  }
  for (const entry of entries) {
    const li = el('li', 'credit-row');
    const strong = el('strong', '');
    strong.appendChild(makeLink(contributorHref(entry.handle, 'vanished-landmarks'), entry.handle, 'credit-link'));
    li.append(strong, el('span', '', ' — '));
    (entry.towers ?? []).forEach((m, idx) => {
      if (idx > 0) li.appendChild(el('span', '', ', '));
      const a = makeLink(`#${encodeURIComponent(m.id)}`, `${m.id.toUpperCase()} ${m.title}`, 'credit-piece-link', false);
      a.addEventListener('click', (e) => {
        e.preventDefault();
        selectMonument(m.id, { fly: true, push: true });
        showStage();
      });
      li.appendChild(a);
    });
    creditsEl.appendChild(li);
  }
}

// Camera, lighting & timeline controls
modeOrbitBtn.addEventListener('click', () => {
  viewer.setMode('orbit');
  setOrbitModeUI();
});

modeWalkBtn.addEventListener('click', () => {
  viewer.setMode('walk');
  modeWalkBtn.classList.add('is-active');
  modeOrbitBtn.classList.remove('is-active');
  walkControlsEl.hidden = false;
});

for (const btn of document.querySelectorAll('[data-step]')) {
  btn.addEventListener('click', () => {
    const [f, s] = btn.dataset.step.split(',').map(Number);
    viewer.stepWalk(f, s);
  });
}

lightingBtn.addEventListener('click', () => {
  duskMode = !duskMode;
  viewer.setLighting(duskMode);
  lightingBtn.classList.toggle('is-dusk', duskMode);
  lightingBtn.setAttribute('aria-pressed', String(duskMode));
  lightingBtn.textContent = duskMode ? 'Dusk · Switch to Golden Hour' : 'Golden Hour / Dusk';
});

function showOverview() {
  setOrbitModeUI();
  hudEraEl.textContent = '4D Chronological Promenade · 600 BCE – 1985';
  hudTitleEl.textContent = 'Full Historical Arc Overview';
  viewer.focusOverview();
}

overviewBtn.addEventListener('click', () => {
  if (window.location.hash) window.history.pushState(null, '', window.location.pathname + window.location.search);
  showOverview();
});

eraRangeEl.addEventListener('input', () => {
  if (!timeline) return;
  const idx = Number(eraRangeEl.value);
  const entry = timeline.ordered[idx];
  if (entry) {
    window.history.replaceState(null, '', '#' + entry.id);
    selectMonument(entry.id, { fly: true });
  }
});

eraPrevBtn.addEventListener('click', () => {
  if (!timeline) return;
  const cur = Math.max(0, Number(eraRangeEl.value) - 1);
  const entry = timeline.ordered[cur];
  if (entry) selectMonument(entry.id, { fly: true, push: true });
});

eraNextBtn.addEventListener('click', () => {
  if (!timeline) return;
  const cur = Math.min(timeline.ordered.length - 1, Number(eraRangeEl.value) + 1);
  const entry = timeline.ordered[cur];
  if (entry) selectMonument(entry.id, { fly: true, push: true });
});

eraFilterEl.addEventListener('change', renderList);

const activity = watchActivity({
  onUpdate(state) {
    liveMap = state.live;
    viewer.setLiveConstruction(liveMap);
    const latest = state.recent[0];
    liveStatusEl.textContent = latest
      ? `Live · ${latest.item_id.toUpperCase()} ${latest.kind} (${relativeTime(latest.at)})`
      : 'Live · connected to archive desk';
    renderList();
  },
  onOffline() {
    liveStatusEl.textContent = 'Live feed unavailable offline';
  },
});

liveToggle.addEventListener('change', () => {
  activity.setLive(liveToggle.checked);
  if (!liveToggle.checked) liveStatusEl.textContent = 'Live activity off';
});

const presence = createPresenceController({
  onChange(_peers, count) {
    liveStatusEl.textContent = count > 0 ? `${count} exploring the timeline now` : 'Presence active';
  },
});
presenceToggle.addEventListener('change', () => presence.enable(presenceToggle.checked));

async function init() {
  const res = await fetch('./parts/index.json');
  indexData = await res.json();
  timeline = buildTimelineLayout(indexData.items);

  statsEl.textContent = `${indexData.counts.built} reconstructed in 3D · ${indexData.counts.open} open historical commissions · 4 eras (600 BCE – 1985)`;
  renderTimelineControls();
  renderList();
  renderCredits();

  await viewer.loadTimeline(timeline);
  if (!restoreMonumentFromHash()) selectDefaultMonument();

  liveToggle.checked = true;
  activity.setLive(true);
}

init().catch((err) => {
  statsEl.textContent = `Could not load monument archive: ${err.message}`;
});
