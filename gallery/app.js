import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const NEUTRAL_BG = new THREE.Color(0x23272e);
const gltfLoader = new GLTFLoader();

// Application state
const state = {
  agents: [],
  props: [],
  items: [],
  packs: {}, // agent -> pack URL from models.json
  mode: 'gallery', // 'gallery' | 'compare'
  selectedAgents: new Set(),
  selectionInitialized: false,
  searchQuery: '',
  sortBy: 'prop',
  comparePropIndex: 0,
  modalOpen: false,
  modalItem: null,
  // Props are authored Z-up (OpenSCAD) and exported without a conversion, so the
  // raw GLB lies on its back in three.js' Y-up world. -90deg about X maps +Z -> +Y.
  upFix: true,
};

// DOM references
const dom = {
  statsPill: document.getElementById('stats-pill'),
  btnModeGallery: document.getElementById('btn-mode-gallery'),
  btnModeCompare: document.getElementById('btn-mode-compare'),
  galleryControls: document.getElementById('gallery-controls'),
  compareControls: document.getElementById('compare-controls'),
  agentChips: document.getElementById('agent-chips'),
  agentSelectionCount: document.getElementById('agent-selection-count'),
  btnAgentsAll: document.getElementById('btn-agents-all'),
  btnAgentsNone: document.getElementById('btn-agents-none'),
  propSearch: document.getElementById('prop-search'),
  sortSelect: document.getElementById('sort-select'),
  btnPrevProp: document.getElementById('btn-prev-prop'),
  btnNextProp: document.getElementById('btn-next-prop'),
  comparePropSelect: document.getElementById('compare-prop-select'),
  compareCounter: document.getElementById('compare-counter'),
  btnRefresh: document.getElementById('btn-refresh'),

  sharedCanvas: document.getElementById('shared-webgl-canvas'),
  galleryView: document.getElementById('gallery-view'),
  galleryGrid: document.getElementById('gallery-grid'),
  galleryEmpty: document.getElementById('gallery-empty'),

  compareView: document.getElementById('compare-view'),
  compareTitle: document.getElementById('compare-title'),
  compareSubtitle: document.getElementById('compare-subtitle'),
  comparePanels: document.getElementById('compare-panels'),
  compareEmpty: document.getElementById('compare-empty'),

  viewerModal: document.getElementById('viewer-modal'),
  modalTitle: document.getElementById('modal-title'),
  modalAgentBadge: document.getElementById('modal-agent-badge'),
  modalViewport: document.getElementById('modal-viewport'),
  modalStatus: document.getElementById('modal-status'),
  btnModalCompare: document.getElementById('btn-modal-compare'),
  btnModalReset: document.getElementById('btn-modal-reset'),
  btnModalUpfix: document.getElementById('btn-modal-upfix'),
  btnModalClose: document.getElementById('btn-modal-close'),

  metaProp: document.getElementById('meta-prop'),
  metaTitle: document.getElementById('meta-title'),
  metaAgent: document.getElementById('meta-agent'),
  metaTriangles: document.getElementById('meta-triangles'),
  metaParts: document.getElementById('meta-parts'),
  metaSize: document.getElementById('meta-size'),
  metaLinks: document.getElementById('meta-links'),
};

// Single shared WebGLRenderer (SPEC: "Only one WebGLRenderer — reuse it.")
let sharedRenderer = null;
let activeSlots = []; // Array of { element, scene, camera, controls, modelRoot, loadToken }
let modalSlot = null;

function getRenderer() {
  if (!sharedRenderer) {
    sharedRenderer = new THREE.WebGLRenderer({
      canvas: dom.sharedCanvas,
      antialias: true,
      powerPreference: 'high-performance',
    });
    sharedRenderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    sharedRenderer.outputColorSpace = THREE.SRGBColorSpace;
  }
  return sharedRenderer;
}

function disposeObject3D(root) {
  if (!root) return;
  root.traverse((obj) => {
    if (obj.geometry) {
      obj.geometry.dispose();
    }
    if (obj.material) {
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      for (const m of mats) {
        if (!m) continue;
        for (const key of Object.keys(m)) {
          const val = m[key];
          if (val && val.isTexture) {
            val.dispose();
          }
        }
        m.dispose();
      }
    }
  });
}

function createStageScene() {
  const scene = new THREE.Scene();
  scene.background = NEUTRAL_BG.clone();

  const hemiLight = new THREE.HemisphereLight(0xffffff, 0x444c56, 1.15);
  hemiLight.position.set(0, 10, 0);
  scene.add(hemiLight);

  const dirLight = new THREE.DirectionalLight(0xffffff, 1.6);
  dirLight.position.set(5, 8, 6);
  scene.add(dirLight);

  const fillLight = new THREE.DirectionalLight(0xcfd8dc, 0.55);
  fillLight.position.set(-5, 3, -4);
  scene.add(fillLight);

  const grid = new THREE.GridHelper(4, 16, 0x5c6773, 0x383f47);
  grid.name = 'stage-grid';
  scene.add(grid);

  return { scene, grid };
}

function createViewportSlot(containerEl) {
  const { scene, grid } = createStageScene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.01, 200);
  camera.position.set(1.8, 1.4, 1.8);

  const controls = new OrbitControls(camera, containerEl);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.screenSpacePanning = true;

  return {
    element: containerEl,
    scene,
    grid,
    camera,
    controls,
    modelRoot: null,
    initialFrame: null,
    loadToken: 0,
  };
}

function disposeSlot(slot) {
  if (!slot) return;
  slot.loadToken += 1;
  if (slot.controls) {
    slot.controls.dispose();
  }
  if (slot.modelRoot) {
    slot.scene.remove(slot.modelRoot);
    disposeObject3D(slot.modelRoot);
    slot.modelRoot = null;
  }
  if (slot.grid) {
    slot.scene.remove(slot.grid);
    disposeObject3D(slot.grid);
  }
}

/**
 * Auto-frame a loaded model using its Box3 so props from ~0.2m to ~1.9m (or cm-scaled)
 * sit cleanly on the grid and fill the camera view with comfortable margin.
 */
function frameModelInSlot(slot, object) {
  const box = new THREE.Box3().setFromObject(object);
  if (box.isEmpty()) {
    slot.camera.position.set(1.5, 1.2, 1.5);
    slot.controls.target.set(0, 0.3, 0);
    slot.controls.update();
    return;
  }

  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());

  // Shift object horizontally to origin and rest bottom on y = 0 (on the GridHelper)
  object.position.x -= center.x;
  object.position.z -= center.z;
  object.position.y -= box.min.y;
  object.updateMatrixWorld(true);

  const framedBox = new THREE.Box3().setFromObject(object);
  const framedCenter = framedBox.getCenter(new THREE.Vector3());
  const maxDim = Math.max(size.x, size.y, size.z, 0.05);

  // Scale GridHelper proportionally so both tiny (0.2m) and huge (2m+ or cm) models have sensible reference lines
  if (slot.grid) {
    slot.scene.remove(slot.grid);
    disposeObject3D(slot.grid);
  }
  const gridSpan = Math.max(1, Math.ceil(maxDim * 2.5 * 2) / 2);
  const divisions = 16;
  const newGrid = new THREE.GridHelper(gridSpan, divisions, 0x627080, 0x363d46);
  slot.scene.add(newGrid);
  slot.grid = newGrid;

  const rect = slot.element.getBoundingClientRect();
  const aspect = rect.width > 0 && rect.height > 0 ? rect.width / rect.height : 1.33;
  slot.camera.aspect = aspect;

  const vFov = THREE.MathUtils.degToRad(slot.camera.fov);
  const hFov = 2 * Math.atan(Math.tan(vFov / 2) * aspect);
  const limitingFov = Math.min(vFov, hFov);

  const radius = Math.max(size.length() * 0.5, 0.05);
  const margin = 1.28;
  const distance = (radius / Math.sin(limitingFov / 2)) * margin;

  // Isometric-ish 3/4 view angle
  const dir = new THREE.Vector3(1, 0.72, 1).normalize();
  const camPos = framedCenter.clone().addScaledVector(dir, distance);

  slot.camera.near = Math.max(distance / 200, 0.001);
  slot.camera.far = Math.max(distance * 50, 50);
  slot.camera.position.copy(camPos);
  slot.camera.updateProjectionMatrix();

  slot.controls.minDistance = radius * 0.25;
  slot.controls.maxDistance = distance * 8;
  slot.controls.target.copy(framedCenter);
  slot.controls.update();

  slot.initialFrame = {
    camPos: camPos.clone(),
    target: framedCenter.clone(),
  };
}

function resetSlotCamera(slot) {
  if (!slot || !slot.initialFrame) return;
  slot.camera.position.copy(slot.initialFrame.camPos);
  slot.controls.target.copy(slot.initialFrame.target);
  slot.controls.update();
}

/** Re-apply (or clear) the Z-up -> Y-up fix on a live slot, then re-frame it. */
function applyUpFix(slot) {
  if (!slot || !slot.modelRoot) return;
  slot.modelRoot.rotation.x = state.upFix ? -Math.PI / 2 : 0;
  slot.modelRoot.updateMatrixWorld(true);
  frameModelInSlot(slot, slot.modelRoot);
}

function loadGlbIntoSlot(slot, url, statusEl) {
  const token = ++slot.loadToken;
  if (slot.modelRoot) {
    slot.scene.remove(slot.modelRoot);
    disposeObject3D(slot.modelRoot);
    slot.modelRoot = null;
  }

  if (statusEl) {
    statusEl.textContent = 'Loading 3D model…';
    statusEl.classList.remove('hidden', 'error');
  }

  gltfLoader.load(
    url,
    (gltf) => {
      if (token !== slot.loadToken) {
        disposeObject3D(gltf.scene);
        return;
      }
      const root = gltf.scene || new THREE.Group();
      slot.modelRoot = root;
      if (state.upFix) root.rotation.x = -Math.PI / 2; // Z-up (OpenSCAD) -> Y-up (three.js)
      root.updateMatrixWorld(true);
      slot.scene.add(root);
      frameModelInSlot(slot, root);
      if (statusEl) {
        statusEl.classList.add('hidden');
      }
    },
    undefined,
    (err) => {
      if (token !== slot.loadToken) return;
      console.error('Failed to load GLB:', url, err);
      if (statusEl) {
        statusEl.textContent = 'Failed to load .glb';
        statusEl.classList.remove('hidden');
        statusEl.classList.add('error');
      }
    }
  );
}

// Render loop for the single shared WebGLRenderer using scissor/viewport per visible slot
function renderLoop() {
  requestAnimationFrame(renderLoop);

  const slotsToRender = state.modalOpen
    ? (modalSlot ? [modalSlot] : [])
    : (state.mode === 'compare' ? activeSlots : []);

  if (slotsToRender.length === 0) {
    dom.sharedCanvas.classList.add('hidden');
    return;
  }

  dom.sharedCanvas.classList.remove('hidden');
  // Put canvas above modal backdrop when modal is open, or behind UI overlays in compare mode
  dom.sharedCanvas.classList.toggle('in-modal', state.modalOpen);

  const renderer = getRenderer();
  const canvasWidth = window.innerWidth;
  const canvasHeight = window.innerHeight;

  const currentSize = renderer.getSize(new THREE.Vector2());
  if (currentSize.x !== canvasWidth || currentSize.y !== canvasHeight) {
    renderer.setSize(canvasWidth, canvasHeight, false);
  }

  renderer.setScissorTest(false);
  renderer.setClearColor(0x000000, 0);
  renderer.clear(true, true, true);
  renderer.setScissorTest(true);

  for (const slot of slotsToRender) {
    const rect = slot.element.getBoundingClientRect();
    if (
      rect.bottom < 0 ||
      rect.top > canvasHeight ||
      rect.right < 0 ||
      rect.left > canvasWidth ||
      rect.width <= 2 ||
      rect.height <= 2
    ) {
      continue;
    }

    const width = Math.floor(rect.width);
    const height = Math.floor(rect.height);
    const left = Math.floor(rect.left);
    const bottom = Math.floor(canvasHeight - rect.bottom);

    if (Math.abs(slot.camera.aspect - width / height) > 0.005) {
      slot.camera.aspect = width / height;
      slot.camera.updateProjectionMatrix();
    }

    slot.controls.update();

    renderer.setViewport(left, bottom, width, height);
    renderer.setScissor(left, bottom, width, height);
    renderer.render(slot.scene, slot.camera);
  }

  renderer.setScissorTest(false);
}

// Formatting helpers
function agentColorClass(agent) {
  const idx = Math.max(0, state.agents.indexOf(agent));
  return `agent-color-${idx % 5}`;
}

function formatNumber(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return '—';
  return Number(n).toLocaleString();
}

function formatSize(sizeCm) {
  if (!Array.isArray(sizeCm) || sizeCm.length !== 3) return '—';
  return `${sizeCm[0]} × ${sizeCm[1]} × ${sizeCm[2]} cm`;
}

// ---------------------------------------------------------------------------
// Model packs. Each agent's models ship as its OWN `packs/<agent>.tar`, so the
// page fetches only the agents in the selected pool instead of the whole bakeoff.
// libarchive-wasm unpacks a pack in the browser and rewrites that agent's item
// URLs to blob: URLs. Packs are cached — one is never fetched twice.
//
// The CDN build of libarchive-wasm is tried first, with a vendored local copy as
// the fallback. If neither loads, or a pack is absent, the plain per-file URLs
// under ./models/ are used unchanged — the site still works.
// ---------------------------------------------------------------------------
const LIBARCHIVE_SOURCES = [
  'https://cdn.jsdelivr.net/npm/libarchive-wasm@1.2.0/+esm',
  './vendor/libarchive/libarchive-wasm.esm.js',
];

// First paint shows only these agents; every other agent is fetched on demand
// when the user adds it to the pool.
const DEFAULT_AGENTS = [
  'claude-fable-5-2',
  'claude-opus-5-5',
  'claude-sonnet-5-5',
  'haiku-5.5',
];

const packCache = new Map();    // agent -> Map<pathname, blob: URL>
const packInflight = new Map(); // agent -> Promise<Map|null>
let archiveEntries = 0;         // unpacked entries across every loaded pack
let libarchiveLib = null;       // resolved libarchive-wasm module
let archiveModPromise = null;   // instantiated wasm module, reused per pack

async function loadLibarchive() {
  if (libarchiveLib) return libarchiveLib;
  for (const src of LIBARCHIVE_SOURCES) {
    try {
      const m = await import(/* @vite-ignore */ src);
      if (m && typeof m.libarchiveWasm === 'function') {
        libarchiveLib = m;
        return m;
      }
      console.warn('libarchive source loaded without libarchiveWasm:', src);
    } catch (e) {
      console.warn('libarchive source failed, trying next:', src, e);
    }
  }
  return null;
}

function rewriteAgentUrls(agent, map) {
  let hit = 0;
  for (const it of state.items) {
    if (it.agent !== agent) continue;
    for (const key of ['glb', 'stl', 'preview']) {
      if (!it[key]) continue;
      const plain = String(it[key]).replace(/^\.\//, '');
      if (map.has(plain)) {
        it[key] = map.get(plain);
        hit += 1;
      }
    }
  }
  return hit;
}

// Unpack one agent's pack. Returns its URL map, or null when the pack is missing
// or unusable — that agent then keeps its per-file URLs and the rest still works.
async function loadPack(agent) {
  if (packCache.has(agent)) return packCache.get(agent);
  if (packInflight.has(agent)) return packInflight.get(agent);

  const url = state.packs && state.packs[agent];
  if (!url) return null;

  const job = (async () => {
    try {
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const lib = await loadLibarchive();
      if (!lib) throw new Error('libarchive unavailable');
      if (!archiveModPromise) {
        // The Emscripten glue resolves "libarchive.wasm" against the page, not
        // the module, so point it at the vendored copy explicitly.
        archiveModPromise = lib.libarchiveWasm({
          locateFile: (p) => './vendor/libarchive/' + p,
        });
      }
      const mod = await archiveModPromise;
      const raw = new Int8Array(await res.arrayBuffer());
      const reader = new lib.ArchiveReader(mod, raw);
      const map = new Map();
      try {
        for (const entry of reader.entries()) {
          const name = String(entry.getPathname()).replace(/^\.\//, '');
          const data = entry.readData();
          if (!data) continue;
          const type = name.endsWith('.png') ? 'image/png'
            : name.endsWith('.glb') ? 'model/gltf-binary'
            : name.endsWith('.stl') ? 'model/stl'
            : 'application/octet-stream';
          map.set(name, URL.createObjectURL(new Blob([data], { type })));
        }
      } finally {
        reader.free();
      }
      packCache.set(agent, map);
      archiveEntries += map.size;
      const hit = rewriteAgentUrls(agent, map);
      console.info(`pack ${agent}: ${map.size} entries, rewrote ${hit} urls`);
      return map;
    } catch (e) {
      console.warn(`pack ${agent} unusable, keeping per-file URLs:`, e);
      return null;
    } finally {
      packInflight.delete(agent);
    }
  })();

  packInflight.set(agent, job);
  return job;
}

// Data fetching
async function fetchModels() {
  dom.statsPill.textContent = 'Refreshing…';
  try {
    const res = await fetch('./models.json', { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    state.agents = Array.isArray(data.agents) ? data.agents : [];
    state.props = Array.isArray(data.props) ? data.props : [];
    state.items = Array.isArray(data.items) ? data.items : [];

    state.packs = data.packs && typeof data.packs === 'object' ? data.packs : {};

    if (!state.selectionInitialized) {
      // Default pool: the Claude models. Everything else is opt-in and fetched
      // only when selected.
      const defaults = DEFAULT_AGENTS.filter((a) => state.agents.includes(a));
      state.selectedAgents = new Set(defaults.length ? defaults : state.agents.slice(0, 4));
      state.selectionInitialized = true;
    } else {
      state.selectedAgents = new Set(state.agents.filter((agent) => state.selectedAgents.has(agent)));
    }
    if (state.comparePropIndex >= state.props.length) {
      state.comparePropIndex = Math.max(0, state.props.length - 1);
    }

    // Fetch only the packs for the current pool — never the whole bakeoff.
    dom.statsPill.textContent = 'Loading packs…';
    await Promise.all([...state.selectedAgents].map((agent) => loadPack(agent)));

    renderAgentChips();
    renderCompareSelector();
    renderGallery();
    if (state.mode === 'compare') {
      renderCompareView();
    }
  } catch (err) {
    console.error('Failed to load models.json:', err);
    dom.statsPill.textContent = 'Error loading models';
  }
}

function renderAgentChips() {
  dom.agentChips.innerHTML = '';

  const countsByAgent = new Map();
  for (const ag of state.agents) countsByAgent.set(ag, 0);
  for (const it of state.items) {
    countsByAgent.set(it.agent, (countsByAgent.get(it.agent) || 0) + 1);
  }

  for (const agent of state.agents) {
    const label = document.createElement('label');
    label.className = `chip ${agentColorClass(agent)}`;
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.value = agent;
    checkbox.checked = state.selectedAgents.has(agent);
    const text = document.createElement('span');
    text.textContent = `${agent} (${countsByAgent.get(agent) || 0})`;
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) state.selectedAgents.add(agent);
      else state.selectedAgents.delete(agent);
      updateAgentSelection();
    });
    label.append(checkbox, text);
    dom.agentChips.appendChild(label);
  }
  syncAgentPicker();
}

function syncAgentPicker() {
  for (const checkbox of dom.agentChips.querySelectorAll('input')) {
    checkbox.checked = state.selectedAgents.has(checkbox.value);
    checkbox.closest('.chip').classList.toggle('active', checkbox.checked);
  }
  dom.agentSelectionCount.textContent = `${state.selectedAgents.size} / ${state.agents.length} selected`;
  dom.btnAgentsAll.disabled = state.selectedAgents.size === state.agents.length;
  dom.btnAgentsNone.disabled = state.selectedAgents.size === 0;
}

async function updateAgentSelection() {
  syncAgentPicker();
  // Adding an agent to the pool pulls its pack in on demand. Agents that were
  // never selected are never fetched.
  const missing = [...state.selectedAgents].filter(
    (a) => state.packs && state.packs[a] && !packCache.has(a),
  );
  if (missing.length) {
    dom.statsPill.textContent = `Loading ${missing.length} pack${missing.length > 1 ? 's' : ''}…`;
    await Promise.all(missing.map((agent) => loadPack(agent)));
  }
  syncAgentPicker();
  renderGallery();
  renderCompareSelector();
  if (state.mode === 'compare') renderCompareView();
}

function getFilteredSortedItems() {
  const q = state.searchQuery.trim().toLowerCase();
  const filtered = state.items.filter((item) => {
    if (!state.selectedAgents.has(item.agent)) {
      return false;
    }
    if (q) {
      const hay = `${item.prop} ${item.title || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const propOrder = new Map(state.props.map((p, i) => [p, i]));

  filtered.sort((a, b) => {
    if (state.sortBy === 'agent') {
      return a.agent.localeCompare(b.agent) || (propOrder.get(a.prop) ?? 999) - (propOrder.get(b.prop) ?? 999);
    }
    if (state.sortBy === 'tris-desc') {
      return (b.triangles ?? -1) - (a.triangles ?? -1) || a.prop.localeCompare(b.prop);
    }
    if (state.sortBy === 'tris-asc') {
      return (a.triangles ?? 1e12) - (b.triangles ?? 1e12) || a.prop.localeCompare(b.prop);
    }
    // Default 'prop': group same prop_id from different agents together
    const pa = propOrder.get(a.prop) ?? 999;
    const pb = propOrder.get(b.prop) ?? 999;
    if (pa !== pb) return pa - pb;
    if (a.prop !== b.prop) return a.prop.localeCompare(b.prop);
    return state.agents.indexOf(a.agent) - state.agents.indexOf(b.agent);
  });

  return filtered;
}

function createPropCard(item) {
  const card = document.createElement('article');
  card.className = 'prop-card';
  card.tabIndex = 0;
  card.setAttribute('role', 'button');
  card.setAttribute('aria-label', `Inspect ${item.prop} by ${item.agent}`);

  const thumbWrap = document.createElement('div');
  thumbWrap.className = 'card-thumb';

  if (item.preview) {
    const img = document.createElement('img');
    img.src = item.preview;
    img.alt = `${item.prop} preview (${item.agent})`;
    img.loading = 'lazy';
    img.addEventListener('error', () => {
      img.remove();
      const fallback = document.createElement('div');
      fallback.className = 'thumb-placeholder';
      fallback.textContent = 'No preview PNG';
      thumbWrap.appendChild(fallback);
    });
    thumbWrap.appendChild(img);
  } else {
    const fallback = document.createElement('div');
    fallback.className = 'thumb-placeholder';
    fallback.textContent = 'No preview PNG';
    thumbWrap.appendChild(fallback);
  }

  const compareQuickBtn = document.createElement('button');
  compareQuickBtn.type = 'button';
  compareQuickBtn.className = 'card-compare-btn';
  compareQuickBtn.title = `Compare selected agents on "${item.prop}"`;
  compareQuickBtn.textContent = '⇄ Compare';
  compareQuickBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    openCompareForProp(item.prop);
  });
  thumbWrap.appendChild(compareQuickBtn);

  const body = document.createElement('div');
  body.className = 'card-body';

  const topRow = document.createElement('div');
  topRow.className = 'card-top-row';

  const propTitle = document.createElement('h3');
  propTitle.className = 'card-prop-id';
  propTitle.textContent = item.prop;

  const badge = document.createElement('span');
  badge.className = `agent-badge ${agentColorClass(item.agent)}`;
  badge.textContent = item.agent;

  topRow.append(propTitle, badge);

  const subTitle = document.createElement('p');
  subTitle.className = 'card-subtitle';
  subTitle.textContent = item.title || item.prop;

  const footer = document.createElement('div');
  footer.className = 'card-meta-row';

  const triSpan = document.createElement('span');
  triSpan.className = 'meta-stat';
  triSpan.textContent = `${formatNumber(item.triangles)} tris`;

  const sizeSpan = document.createElement('span');
  sizeSpan.className = 'meta-stat muted';
  sizeSpan.textContent = formatSize(item.size_cm);

  footer.append(triSpan, sizeSpan);
  body.append(topRow, subTitle, footer);
  card.append(thumbWrap, body);

  card.addEventListener('click', () => openModalViewer(item));
  card.addEventListener('keydown', (e) => {
    if (e.target === card && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      openModalViewer(item);
    }
  });

  return card;
}

function renderGallery() {
  const items = getFilteredSortedItems();
  dom.statsPill.textContent = `${items.length} models · ${new Set(items.map((item) => item.prop)).size} props · ${state.selectedAgents.size} agents`;
  dom.galleryEmpty.textContent = state.selectedAgents.size === 0
    ? 'No agents selected. Choose agents from the pool above.'
    : 'No matching props found.';
  dom.galleryGrid.innerHTML = '';

  if (items.length === 0) {
    dom.galleryEmpty.classList.remove('hidden');
    return;
  }
  dom.galleryEmpty.classList.add('hidden');

  const frag = document.createDocumentFragment();
  for (const item of items) {
    frag.appendChild(createPropCard(item));
  }
  dom.galleryGrid.appendChild(frag);
}

// Single-Model Modal Viewer
function openModalViewer(item) {
  state.modalOpen = true;
  state.modalItem = item;
  dom.viewerModal.classList.remove('hidden');
  document.body.classList.add('no-scroll');

  dom.modalTitle.textContent = item.title ? `${item.prop} — ${item.title}` : item.prop;
  dom.modalAgentBadge.textContent = item.agent;
  dom.modalAgentBadge.className = `agent-badge ${agentColorClass(item.agent)}`;

  dom.metaProp.textContent = item.prop;
  dom.metaTitle.textContent = item.title || '—';
  dom.metaAgent.textContent = item.agent;
  dom.metaTriangles.textContent = formatNumber(item.triangles);
  dom.metaParts.textContent = item.parts !== null && item.parts !== undefined ? String(item.parts) : '—';
  dom.metaSize.textContent = formatSize(item.size_cm);

  dom.metaLinks.innerHTML = '';
  if (item.glb) {
    const a = document.createElement('a');
    a.href = item.glb;
    a.download = '';
    a.className = 'download-link';
    a.textContent = '↓ Download .glb';
    dom.metaLinks.appendChild(a);
  }
  if (item.stl) {
    const a = document.createElement('a');
    a.href = item.stl;
    a.download = '';
    a.className = 'download-link';
    a.textContent = '↓ Download .stl';
    dom.metaLinks.appendChild(a);
  }

  if (modalSlot) {
    disposeSlot(modalSlot);
    modalSlot = null;
  }

  modalSlot = createViewportSlot(dom.modalViewport);
  // Defer load by one frame so modal layout has non-zero bounding rect
  requestAnimationFrame(() => {
    if (state.modalOpen && modalSlot && state.modalItem === item) {
      loadGlbIntoSlot(modalSlot, item.glb, dom.modalStatus);
    }
  });
}

function closeModalViewer() {
  if (!state.modalOpen) return;
  state.modalOpen = false;
  state.modalItem = null;
  dom.viewerModal.classList.add('hidden');
  document.body.classList.remove('no-scroll');

  if (modalSlot) {
    disposeSlot(modalSlot);
    modalSlot = null;
  }
}

// Compare Mode
function clearCompareSlots() {
  for (const slot of activeSlots) {
    disposeSlot(slot);
  }
  activeSlots = [];
}

function renderCompareSelector() {
  dom.comparePropSelect.innerHTML = '';
  state.props.forEach((propId, idx) => {
    const opt = document.createElement('option');
    opt.value = String(idx);
    const builtCount = state.items.filter((it) => it.prop === propId && state.selectedAgents.has(it.agent)).length;
    opt.textContent = `${propId} (${builtCount}/${state.selectedAgents.size})`;
    dom.comparePropSelect.appendChild(opt);
  });
  dom.comparePropSelect.value = String(state.comparePropIndex);
  dom.compareCounter.textContent = state.props.length
    ? `${state.comparePropIndex + 1} / ${state.props.length}`
    : '0 / 0';
}

function setMode(mode) {
  if (state.mode === mode) return;
  state.mode = mode;

  const isCompare = mode === 'compare';
  dom.btnModeGallery.classList.toggle('active', !isCompare);
  dom.btnModeCompare.classList.toggle('active', isCompare);
  dom.galleryControls.classList.toggle('hidden', isCompare);
  dom.compareControls.classList.toggle('hidden', !isCompare);
  dom.galleryView.classList.toggle('hidden', isCompare);
  dom.compareView.classList.toggle('hidden', !isCompare);

  if (isCompare) {
    renderCompareView();
  } else {
    clearCompareSlots();
  }
}

function openCompareForProp(propId) {
  closeModalViewer();
  const idx = state.props.indexOf(propId);
  if (idx >= 0) {
    state.comparePropIndex = idx;
  }
  if (state.mode !== 'compare') {
    setMode('compare');
  } else {
    renderCompareView();
  }
}

function stepCompareProp(delta) {
  if (state.props.length === 0) return;
  state.comparePropIndex = (state.comparePropIndex + delta + state.props.length) % state.props.length;
  renderCompareView();
}

function renderCompareView() {
  clearCompareSlots();
  dom.comparePanels.innerHTML = '';
  const agentsToShow = state.agents.filter((agent) => state.selectedAgents.has(agent));
  dom.comparePanels.style.setProperty('--panel-cols', String(agentsToShow.length));
  const needsAgents = agentsToShow.length < 2;
  const noProps = state.props.length === 0;
  dom.compareEmpty.classList.toggle('hidden', !needsAgents && !noProps);
  dom.comparePanels.classList.toggle('hidden', needsAgents || noProps);
  dom.compareEmpty.textContent = needsAgents
    ? 'Select at least 2 agents from the pool above to compare.'
    : 'No props available yet.';
  dom.compareSubtitle.textContent = needsAgents
    ? `${agentsToShow.length} selected. Choose at least 2 agents to start a comparison.`
    : `Comparing ${agentsToShow.length} selected agents. Use ← / → to step through props. Drag any panel to orbit.`;

  if (noProps) {
    dom.compareTitle.textContent = 'No props available yet';
    dom.compareCounter.textContent = '0 / 0';
    return;
  }

  const propId = state.props[state.comparePropIndex];
  dom.comparePropSelect.value = String(state.comparePropIndex);
  dom.compareCounter.textContent = `${state.comparePropIndex + 1} / ${state.props.length}`;

  const matchingItems = state.items.filter((it) => it.prop === propId);
  const sampleTitle = matchingItems.find((it) => it.title)?.title;
  dom.compareTitle.textContent = sampleTitle ? `${propId} — ${sampleTitle}` : propId;

  if (needsAgents) return;

  // One panel per selected agent, including placeholders for unbuilt props.

  const pendingLoads = [];

  for (const agent of agentsToShow) {
    const item = matchingItems.find((it) => it.agent === agent);
    const panel = document.createElement('div');
    panel.className = 'compare-panel';

    const header = document.createElement('div');
    header.className = 'compare-panel-header';

    const badge = document.createElement('span');
    badge.className = `agent-badge ${agentColorClass(agent)}`;
    badge.textContent = agent;
    header.appendChild(badge);

    if (item) {
      const metaSummary = document.createElement('div');
      metaSummary.className = 'compare-panel-meta';
      metaSummary.textContent = `${formatNumber(item.triangles)} tris · ${formatSize(item.size_cm)}`;

      const resetBtn = document.createElement('button');
      resetBtn.type = 'button';
      resetBtn.className = 'mini-btn';
      resetBtn.textContent = 'Reset';
      resetBtn.title = 'Reset camera angle';

      const rightBox = document.createElement('div');
      rightBox.className = 'compare-panel-actions';
      rightBox.append(metaSummary, resetBtn);
      header.appendChild(rightBox);

      const viewportEl = document.createElement('div');
      viewportEl.className = 'compare-viewport';

      const statusEl = document.createElement('div');
      statusEl.className = 'viewport-status';
      statusEl.textContent = 'Loading…';
      viewportEl.appendChild(statusEl);

      panel.append(header, viewportEl);
      dom.comparePanels.appendChild(panel);

      const slot = createViewportSlot(viewportEl);
      activeSlots.push(slot);
      resetBtn.addEventListener('click', () => resetSlotCamera(slot));
      pendingLoads.push({ slot, url: item.glb, statusEl });
    } else {
      panel.classList.add('is-missing');
      const missingTag = document.createElement('span');
      missingTag.className = 'compare-panel-meta';
      missingTag.textContent = 'Missing';
      header.appendChild(missingTag);

      const placeholder = document.createElement('div');
      placeholder.className = 'compare-placeholder';
      const msg = document.createElement('p');
      msg.textContent = `not built by ${agent}`;
      placeholder.appendChild(msg);

      panel.append(header, placeholder);
      dom.comparePanels.appendChild(panel);
    }
  }

  // Wait one animation frame so panel viewports have computed dimensions for auto-framing
  requestAnimationFrame(() => {
    for (const { slot, url, statusEl } of pendingLoads) {
      if (activeSlots.includes(slot)) {
        loadGlbIntoSlot(slot, url, statusEl);
      }
    }
  });
}

// Event Listeners
dom.btnAgentsAll.addEventListener('click', () => {
  state.selectedAgents = new Set(state.agents);
  updateAgentSelection();
});
dom.btnAgentsNone.addEventListener('click', () => {
  state.selectedAgents.clear();
  updateAgentSelection();
});

dom.btnModeGallery.addEventListener('click', () => setMode('gallery'));
dom.btnModeCompare.addEventListener('click', () => setMode('compare'));

dom.propSearch.addEventListener('input', (e) => {
  state.searchQuery = e.target.value;
  renderGallery();
});

dom.sortSelect.addEventListener('change', (e) => {
  state.sortBy = e.target.value;
  renderGallery();
});

dom.btnPrevProp.addEventListener('click', () => stepCompareProp(-1));
dom.btnNextProp.addEventListener('click', () => stepCompareProp(1));
dom.comparePropSelect.addEventListener('change', (e) => {
  state.comparePropIndex = Number(e.target.value) || 0;
  renderCompareView();
});

dom.btnRefresh.addEventListener('click', () => fetchModels());

dom.btnModalClose.addEventListener('click', closeModalViewer);
dom.btnModalReset.addEventListener('click', () => resetSlotCamera(modalSlot));
dom.btnModalUpfix.addEventListener('click', () => {
  state.upFix = !state.upFix;
  dom.btnModalUpfix.textContent = state.upFix ? 'Z-up fix: on' : 'Z-up fix: off';
  if (modalSlot) applyUpFix(modalSlot);
  for (const slot of activeSlots) applyUpFix(slot);
});
dom.btnModalCompare.addEventListener('click', () => {
  if (state.modalItem) {
    openCompareForProp(state.modalItem.prop);
  }
});

dom.viewerModal.addEventListener('click', (e) => {
  if (e.target === dom.viewerModal) {
    closeModalViewer();
  }
});

window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && state.modalOpen) {
    e.preventDefault();
    closeModalViewer();
    return;
  }

  // Step through props with Left/Right arrows in Compare mode (unless typing in an input/select)
  const tag = document.activeElement?.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

  if (!state.modalOpen && state.mode === 'compare') {
    if (e.key === 'ArrowLeft') {
      e.preventDefault();
      stepCompareProp(-1);
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      stepCompareProp(1);
    }
  }
});

// Boot
fetchModels();
requestAnimationFrame(renderLoop);

// Debug/verification handle: lets a browser test assert the orientation fix is
// actually applied (world-space bbox + the rotation in force), instead of trusting
// that a model "looks upright".
window.__gallery = {
  state,
  archiveEntries: () => archiveEntries,
  loader: gltfLoader,
  modalSlot: () => (modalSlot ? {
    loadToken: modalSlot.loadToken,
    hasScene: !!modalSlot.scene,
    hasControls: !!modalSlot.controls,
    modelRoot: !!modalSlot.modelRoot,
    status: dom.modalStatus.textContent,
  } : null),
  slots: () =>
    [...(modalSlot ? [modalSlot] : []), ...activeSlots].map((s) => {
      if (!s.modelRoot) return { loaded: false };
      const b = new THREE.Box3().setFromObject(s.modelRoot);
      const sz = b.getSize(new THREE.Vector3());
      return {
        loaded: true,
        rotX: s.modelRoot.rotation.x,
        size: [sz.x, sz.y, sz.z],
      };
    }),
};
