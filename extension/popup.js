/* SecurePassGenerator Manifest V3 popup logic.
 * - Deterministic Matte Forest Green ("forest") default hydrated before API calls.
 * - Stores settings only in chrome.storage.local; generated secrets never touch storage.
 * - Cryptographic randomness via Web Crypto (crypto.getRandomValues), zero Math.random().
 */

"use strict";

const UPPERCASE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const LOWERCASE = "abcdefghijklmnopqrstuvwxyz";
const DIGITS = "0123456789";
const DEFAULT_SYMBOLS = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";
const AMBIGUOUS = new Set("0Oo1lI|`'\"");

const MIN_LENGTH = 4;
const MAX_LENGTH = 128;
const MIN_QUANTITY = 1;
const MAX_QUANTITY = 20;
const PIN_LENGTHS = new Set([4, 6, 8]);
const FAIR_BITS = 60;
const STRONG_BITS = 90;
const METER_MAX_BITS = 128;
const MAX_ATTEMPTS = 10000;
const ONLINE_GUESSES_PER_SECOND = 10;

const DEFAULTS = Object.freeze({
  theme: "forest",
  reduced_motion: false,
  mode: "password",
  pin_length: 6,
  length: 16,
  uppercase: true,
  lowercase: true,
  digits: true,
  symbols: true,
  custom_symbols: DEFAULT_SYMBOLS,
  exclude_ambiguous: false,
  require_each: true,
  allow_repeats: true,
  quantity: 1,
  show_passwords: false,
});

/**
 * Normalize any stored theme value deterministically:
 * "swiss" -> "swiss"; "obsidian", "", null, undefined, or unknown -> "forest".
 */
function normalizeTheme(raw) {
  if (typeof raw === "string" && raw.trim().toLowerCase() === "swiss") {
    return "swiss";
  }
  return "forest";
}

// Synchronous first-paint safeguard before any async storage or DOM setup.
if (typeof document !== "undefined" && document.documentElement) {
  document.documentElement.dataset.theme = normalizeTheme(
    document.documentElement.dataset.theme
  );
}

function clampInt(value, low, high, fallback) {
  if (typeof value === "boolean" || value === null || value === undefined || value === "") {
    return fallback;
  }
  const num = typeof value === "number" ? value : Number(String(value).trim());
  if (!Number.isFinite(num)) {
    return fallback;
  }
  return Math.max(low, Math.min(high, Math.round(num)));
}

function coerceBool(value, fallback) {
  if (typeof value === "boolean") {
    return value;
  }
  if (typeof value === "string") {
    const norm = value.trim().toLowerCase();
    if (norm === "true") return true;
    if (norm === "false") return false;
  }
  return fallback;
}

/**
 * Postel's-law settings sanitizer. Strictly whitelists known preference keys
 * so generated passwords or clipboard snapshots can never enter storage.
 */
function sanitizeSettings(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const modeRaw = typeof src.mode === "string" ? src.mode.trim().toLowerCase() : "";
  const pinLen = clampInt(src.pin_length, 4, 8, DEFAULTS.pin_length);

  return {
    theme: normalizeTheme(src.theme),
    reduced_motion: coerceBool(src.reduced_motion, DEFAULTS.reduced_motion),
    mode: modeRaw === "pin" ? "pin" : "password",
    pin_length: PIN_LENGTHS.has(pinLen) ? pinLen : DEFAULTS.pin_length,
    length: clampInt(src.length, MIN_LENGTH, MAX_LENGTH, DEFAULTS.length),
    uppercase: coerceBool(src.uppercase, DEFAULTS.uppercase),
    lowercase: coerceBool(src.lowercase, DEFAULTS.lowercase),
    digits: coerceBool(src.digits, DEFAULTS.digits),
    symbols: coerceBool(src.symbols, DEFAULTS.symbols),
    custom_symbols:
      typeof src.custom_symbols === "string" ? src.custom_symbols : DEFAULTS.custom_symbols,
    exclude_ambiguous: coerceBool(src.exclude_ambiguous, DEFAULTS.exclude_ambiguous),
    require_each: coerceBool(src.require_each, DEFAULTS.require_each),
    allow_repeats: coerceBool(src.allow_repeats, DEFAULTS.allow_repeats),
    quantity: clampInt(src.quantity, MIN_QUANTITY, MAX_QUANTITY, DEFAULTS.quantity),
    show_passwords: coerceBool(src.show_passwords, DEFAULTS.show_passwords),
  };
}

// -- Storage bridge (chrome.storage.local with safe fallback) ----------------

function readStoredSettings() {
  return new Promise((resolve) => {
    try {
      if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
        const keys = Object.keys(DEFAULTS);
        chrome.storage.local.get(keys, (items) => {
          if (chrome.runtime && chrome.runtime.lastError) {
            resolve({});
            return;
          }
          resolve(items || {});
        });
        return;
      }
    } catch (_err) {
      // Fall through to empty defaults.
    }
    resolve({});
  });
}

function writeStoredSettings(state) {
  const payload = sanitizeSettings(state);
  try {
    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      chrome.storage.local.set(payload);
    }
  } catch (_err) {
    // Ignore storage errors outside extension context.
  }
}

// -- Cryptographic generation & exact entropy (mirrors generator.py) ---------

function randomBelow(limit) {
  if (!Number.isInteger(limit) || limit <= 0) {
    throw new RangeError("limit must be a positive integer");
  }
  if (limit === 1) {
    return 0;
  }
  const buf = new Uint32Array(1);
  const max = Math.floor(0x100000000 / limit) * limit;
  let value;
  do {
    crypto.getRandomValues(buf);
    value = buf[0];
  } while (value >= max);
  return value % limit;
}

function sanitizeCustomSymbols(raw, taken, excludeAmbiguous) {
  if (typeof raw !== "string") {
    return "";
  }
  const seen = new Set();
  let out = "";
  for (const ch of raw) {
    const code = ch.codePointAt(0);
    if (code < 0x21 || code === 0x7f || /\s/.test(ch)) {
      continue;
    }
    if (seen.has(ch) || (taken && taken.has(ch))) {
      continue;
    }
    if (excludeAmbiguous && AMBIGUOUS.has(ch)) {
      continue;
    }
    seen.add(ch);
    out += ch;
  }
  return out;
}

function buildSets(opts) {
  const sets = [];
  if (opts.uppercase) sets.push(UPPERCASE);
  if (opts.lowercase) sets.push(LOWERCASE);
  if (opts.digits) sets.push(DIGITS);
  if (opts.symbols) {
    const taken = new Set(sets.join(""));
    sets.push(sanitizeCustomSymbols(opts.custom_symbols, taken, false));
  }
  if (opts.exclude_ambiguous) {
    return sets.map((group) => [...group].filter((ch) => !AMBIGUOUS.has(ch)).join(""));
  }
  return sets;
}

function findPasswordProblem(opts, quantity) {
  const sets = buildSets(opts);
  if (sets.length === 0) {
    return "Enable at least one character set.";
  }
  if (opts.symbols && (!opts.custom_symbols || opts.custom_symbols.length === 0)) {
    return "Symbols are enabled, but the custom symbol set is empty.";
  }
  if (sets.includes("")) {
    return "The custom symbol set has no usable characters. Spaces, excluded look-alikes, and characters from other enabled sets are ignored.";
  }
  if (!Number.isInteger(opts.length)) {
    return `Length must be a whole number from ${MIN_LENGTH} to ${MAX_LENGTH}.`;
  }
  if (opts.require_each && opts.length >= 0 && opts.length < sets.length) {
    return `Length ${opts.length} is too short for one character from each of the ${sets.length} enabled sets.`;
  }
  if (opts.length < MIN_LENGTH || opts.length > MAX_LENGTH) {
    return `Length must be a whole number from ${MIN_LENGTH} to ${MAX_LENGTH}.`;
  }
  const poolSize = sets.reduce((sum, s) => sum + s.length, 0);
  if (!opts.allow_repeats && opts.length > poolSize) {
    return `Length ${opts.length} is more than the ${poolSize} different characters available. Shorten it or allow repeats.`;
  }
  if (!Number.isInteger(quantity) || quantity < MIN_QUANTITY || quantity > MAX_QUANTITY) {
    return `Quantity must be a whole number from ${MIN_QUANTITY} to ${MAX_QUANTITY}.`;
  }
  return null;
}

function bigIntPerm(n, k) {
  if (k > n || k < 0) return 0n;
  let result = 1n;
  for (let i = 0; i < k; i += 1) {
    result *= BigInt(n - i);
  }
  return result;
}

function bigIntPow(base, exp) {
  let result = 1n;
  let b = BigInt(base);
  let e = BigInt(exp);
  while (e > 0n) {
    if (e & 1n) result *= b;
    b *= b;
    e >>= 1n;
  }
  return result;
}

function log2BigInt(n) {
  if (n <= 0n) return 0;
  const bitLen = n.toString(2).length;
  if (bitLen <= 53) {
    return Math.log2(Number(n));
  }
  const shift = BigInt(bitLen - 53);
  const top = Number(n >> shift);
  return Math.log2(top) + (bitLen - 53);
}

/** Exact inclusion-exclusion count matching generator.count_passwords(). */
function countValidPasswords(opts) {
  const sets = buildSets(opts);
  const sizes = sets.map((s) => s.length);
  const countFrom = (poolSize) =>
    opts.allow_repeats ? bigIntPow(poolSize, opts.length) : bigIntPerm(poolSize, opts.length);

  if (!opts.require_each) {
    return countFrom(sizes.reduce((a, b) => a + b, 0));
  }
  const k = sizes.length;
  let total = 0n;
  for (let mask = 0; mask < (1 << k); mask += 1) {
    let remaining = 0;
    let omitted = 0;
    for (let i = 0; i < k; i += 1) {
      if (mask & (1 << i)) {
        omitted += 1;
      } else {
        remaining += sizes[i];
      }
    }
    const term = countFrom(remaining);
    total = omitted % 2 === 0 ? total + term : total - term;
  }
  return total;
}

function estimatePasswordEntropy(opts) {
  return log2BigInt(countValidPasswords(opts));
}

function strengthLabel(bits) {
  if (bits < FAIR_BITS) return "weak";
  if (bits < STRONG_BITS) return "fair";
  return "strong";
}

function drawUniform(allowRepeats, pool, length) {
  if (allowRepeats) {
    let out = "";
    for (let i = 0; i < length; i += 1) {
      out += pool[randomBelow(pool.length)];
    }
    return out;
  }
  const remaining = [...pool];
  let out = "";
  for (let i = 0; i < length; i += 1) {
    const idx = randomBelow(remaining.length);
    out += remaining[idx];
    remaining.splice(idx, 1);
  }
  return out;
}

function coversEverySet(candidate, sets) {
  return sets.every((group) => {
    for (const ch of candidate) {
      if (group.includes(ch)) return true;
    }
    return false;
  });
}

function generatePassword(opts) {
  const sets = buildSets(opts);
  const pool = sets.join("");
  for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt += 1) {
    const candidate = drawUniform(opts.allow_repeats, pool, opts.length);
    if (!opts.require_each || coversEverySet(candidate, sets)) {
      return candidate;
    }
  }
  throw new Error("Could not generate a password matching every required set.");
}

function generatePin(length) {
  let out = "";
  for (let i = 0; i < length; i += 1) {
    out += DIGITS[randomBelow(10)];
  }
  return out;
}

function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 1) return "under a second";
  if (seconds < 60) return `~${Math.round(seconds)} seconds`;
  if (seconds < 3600) return `~${Math.round(seconds / 60)} minutes`;
  if (seconds < 86400) return `~${Math.round(seconds / 3600)} hours`;
  return `~${Math.round(seconds / 86400)} days`;
}

// -- Popup UI Controller -----------------------------------------------------

function createController() {
  const state = Object.assign({}, DEFAULTS);
  let currentSecrets = [];
  let drawerOpen = false;
  let copyTimer = null;
  let lastProblem = null;

  const $ = (id) => document.getElementById(id);

  function applyTheme(themeName) {
    const normalized = normalizeTheme(themeName);
    state.theme = normalized;
    document.documentElement.dataset.theme = normalized;
    const btn = $("theme-toggle");
    if (btn) {
      btn.textContent = normalized === "swiss" ? "Swiss" : "Forest";
      btn.setAttribute(
        "aria-label",
        normalized === "swiss" ? "Theme: Swiss. Click for Forest." : "Theme: Forest. Click for Swiss."
      );
    }
  }

  function applyReducedMotion(reduced) {
    state.reduced_motion = Boolean(reduced);
    document.documentElement.dataset.reducedMotion = state.reduced_motion ? "true" : "false";
    const btn = $("motion-toggle");
    if (btn) {
      btn.textContent = state.reduced_motion ? "Static" : "Motion";
      btn.setAttribute("aria-pressed", state.reduced_motion ? "true" : "false");
    }
  }

  function syncControlsFromState() {
    $("mode-password").setAttribute("aria-selected", state.mode === "password" ? "true" : "false");
    $("mode-pin").setAttribute("aria-selected", state.mode === "pin" ? "true" : "false");
    $("password-controls").hidden = state.mode !== "password";
    $("pin-controls").hidden = state.mode !== "pin";
    $("password-policy-fields").hidden = state.mode !== "password";
    $("pin-warning").hidden = state.mode !== "pin";
    $("strength-track").hidden = state.mode === "pin";
    $("output-heading").textContent = state.mode === "pin" ? "PIN" : "PASSWORD";

    $("length-slider").value = String(state.length);
    $("length-number").value = String(state.length);
    $("opt-uppercase").checked = state.uppercase;
    $("opt-lowercase").checked = state.lowercase;
    $("opt-digits").checked = state.digits;
    $("opt-symbols").checked = state.symbols;
    $("opt-ambiguous").checked = state.exclude_ambiguous;
    $("opt-custom-symbols").value = state.custom_symbols;
    $("opt-custom-symbols").disabled = !state.symbols;
    $("reset-symbols-btn").disabled = !state.symbols;
    $("opt-require-each").checked = state.require_each;
    $("opt-allow-repeats").checked = state.allow_repeats;
    $("opt-quantity").value = String(state.quantity);

    document.querySelectorAll(".pin-choice").forEach((el) => {
      const len = Number(el.dataset.pinLength);
      el.setAttribute("aria-checked", len === state.pin_length ? "true" : "false");
    });

    updateDrawerSummary();
    applyMask();
  }

  function updateDrawerSummary() {
    const summaryEl = $("drawer-summary");
    if (!summaryEl) return;
    if (state.mode === "pin") {
      summaryEl.textContent = `Qty ${state.quantity}`;
      return;
    }
    const parts = [
      state.require_each ? "Each set" : "Any set",
      state.allow_repeats ? "Repeats" : "No repeats",
      `Qty ${state.quantity}`,
    ];
    summaryEl.textContent = parts.join(" · ");
  }

  function applyMask() {
    const field = $("output-field");
    const revealBtn = $("reveal-toggle");
    const inputType = state.show_passwords ? "text" : "password";
    field.type = inputType;
    revealBtn.textContent = state.show_passwords ? "Hide" : "Show";
    document.querySelectorAll(".batch-input").forEach((el) => {
      el.type = inputType;
    });
  }

  function shakeError() {
    if (state.reduced_motion) return;
    const banner = $("error-banner");
    banner.classList.remove("notice-shake");
    // Force reflow so rapid invalid triggers replay cleanly.
    void banner.offsetWidth;
    banner.classList.add("notice-shake");
  }

  function readNumericInput(id) {
    const raw = $(id).value.trim();
    if (!/^-?\d+$/.test(raw)) return NaN;
    return Number.parseInt(raw, 10);
  }

  function evaluateAndRegenerate(shouldRegenerate) {
    const qty = readNumericInput("opt-quantity");
    let problem = null;

    if (state.mode === "pin") {
      if (!Number.isInteger(qty) || qty < MIN_QUANTITY || qty > MAX_QUANTITY) {
        problem = `Quantity must be a whole number from ${MIN_QUANTITY} to ${MAX_QUANTITY}.`;
      }
    } else {
      const len = readNumericInput("length-number");
      const checkOpts = Object.assign({}, state, { length: len });
      problem = findPasswordProblem(checkOpts, qty);
    }

    const banner = $("error-banner");
    const copyBtn = $("copy-btn");
    const regenBtn = $("regen-btn");
    const readout = $("entropy-readout");
    const meter = $("strength-fill");

    if (problem) {
      banner.textContent = problem;
      banner.hidden = false;
      copyBtn.disabled = true;
      regenBtn.disabled = true;
      readout.textContent = "Invalid policy";
      readout.dataset.tone = "weak";
      meter.style.width = "0%";
      meter.dataset.tone = "weak";
      if (problem !== lastProblem) {
        shakeError();
      }
      lastProblem = problem;
      return;
    }

    lastProblem = null;
    banner.hidden = true;
    regenBtn.disabled = false;
    state.quantity = qty;
    if (state.mode === "password") {
      state.length = readNumericInput("length-number");
      $("length-slider").value = String(state.length);
    }
    updateDrawerSummary();

    if (state.mode === "pin") {
      const bits = state.pin_length * Math.log2(10);
      const expectedSec = (Math.pow(10, state.pin_length) / 2) / ONLINE_GUESSES_PER_SECOND;
      readout.textContent = `${(Math.floor(bits * 10) / 10).toFixed(1)} bits · Online ${formatDuration(expectedSec)}`;
      readout.dataset.tone = "";
    } else {
      const bits = estimatePasswordEntropy(state);
      const label = strengthLabel(bits);
      const floored = (Math.floor(bits * 10) / 10).toFixed(1);
      readout.textContent = `${floored} bits · ${label[0].toUpperCase()}${label.slice(1)}`;
      readout.dataset.tone = label;
      meter.style.width = `${Math.min(100, (bits / METER_MAX_BITS) * 100)}%`;
      meter.dataset.tone = label;
    }

    if (shouldRegenerate) {
      generateAndRender();
    }
    copyBtn.disabled = currentSecrets.length === 0;
  }

  function generateAndRender() {
    const results = [];
    for (let i = 0; i < state.quantity; i += 1) {
      if (state.mode === "pin") {
        results.push(generatePin(state.pin_length));
      } else {
        results.push(generatePassword(state));
      }
    }
    currentSecrets = results;
    $("output-field").value = results[0] || "";
    renderBatch(results.slice(1));
    applyMask();
  }

  function renderBatch(extras) {
    const container = $("batch-container");
    container.textContent = "";
    if (extras.length === 0) {
      container.hidden = true;
      return;
    }
    extras.forEach((secret, idx) => {
      const row = document.createElement("div");
      row.className = "batch-row";

      const indexEl = document.createElement("span");
      indexEl.className = "batch-index";
      indexEl.textContent = String(idx + 2).padStart(2, "0");

      const input = document.createElement("input");
      input.type = state.show_passwords ? "text" : "password";
      input.className = "batch-input";
      input.readOnly = true;
      input.value = secret;
      input.setAttribute("aria-label", `Generated item ${idx + 2}`);

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn-ghost btn-sm";
      btn.textContent = "Copy";
      btn.addEventListener("click", () => copyText(secret, btn));

      row.appendChild(indexEl);
      row.appendChild(input);
      row.appendChild(btn);
      container.appendChild(row);
    });
    container.hidden = false;
  }

  async function copyText(text, triggerButton) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
    } catch (_err) {
      const helper = document.createElement("textarea");
      helper.value = text;
      helper.setAttribute("readonly", "");
      helper.style.position = "fixed";
      helper.style.opacity = "0";
      document.body.appendChild(helper);
      helper.select();
      document.execCommand("copy");
      helper.remove();
    }

    $("status-line").textContent = "Copied to clipboard";
    if (triggerButton) {
      const original = triggerButton.dataset.baseLabel || triggerButton.textContent;
      triggerButton.dataset.baseLabel = original;
      triggerButton.textContent = "Copied";
      if (triggerButton.id === "copy-btn") {
        clearTimeout(copyTimer);
        copyTimer = setTimeout(() => {
          triggerButton.textContent = original;
        }, 1200);
      } else {
        setTimeout(() => {
          triggerButton.textContent = original;
        }, 1100);
      }
    }
  }

  function setDrawerOpen(open) {
    drawerOpen = Boolean(open);
    $("drawer-toggle").setAttribute("aria-expanded", drawerOpen ? "true" : "false");
    $("drawer-sign").textContent = drawerOpen ? "\u2212" : "+";
    $("drawer-panel").dataset.open = drawerOpen ? "true" : "false";
  }

  function bindEvents() {
    $("theme-toggle").addEventListener("click", () => {
      const next = state.theme === "forest" ? "swiss" : "forest";
      applyTheme(next);
      writeStoredSettings(state);
    });

    $("motion-toggle").addEventListener("click", () => {
      applyReducedMotion(!state.reduced_motion);
      writeStoredSettings(state);
    });

    $("mode-password").addEventListener("click", () => {
      if (state.mode === "password") return;
      state.mode = "password";
      syncControlsFromState();
      writeStoredSettings(state);
      evaluateAndRegenerate(true);
    });

    $("mode-pin").addEventListener("click", () => {
      if (state.mode === "pin") return;
      state.mode = "pin";
      syncControlsFromState();
      writeStoredSettings(state);
      evaluateAndRegenerate(true);
    });

    $("reveal-toggle").addEventListener("click", () => {
      state.show_passwords = !state.show_passwords;
      applyMask();
      writeStoredSettings(state);
    });

    $("copy-btn").addEventListener("click", () => {
      if (currentSecrets.length > 0) {
        copyText(currentSecrets[0], $("copy-btn"));
      }
    });

    $("regen-btn").addEventListener("click", () => {
      evaluateAndRegenerate(true);
    });

    $("length-slider").addEventListener("input", (event) => {
      $("length-number").value = event.target.value;
      evaluateAndRegenerate(true);
      writeStoredSettings(state);
    });

    $("length-number").addEventListener("input", () => {
      evaluateAndRegenerate(true);
      writeStoredSettings(state);
    });

    const boolBindings = [
      ["opt-uppercase", "uppercase"],
      ["opt-lowercase", "lowercase"],
      ["opt-digits", "digits"],
      ["opt-symbols", "symbols"],
      ["opt-ambiguous", "exclude_ambiguous"],
      ["opt-require-each", "require_each"],
      ["opt-allow-repeats", "allow_repeats"],
    ];
    for (const [id, key] of boolBindings) {
      $(id).addEventListener("change", (event) => {
        state[key] = Boolean(event.target.checked);
        if (key === "symbols") {
          $("opt-custom-symbols").disabled = !state.symbols;
          $("reset-symbols-btn").disabled = !state.symbols;
        }
        evaluateAndRegenerate(true);
        writeStoredSettings(state);
      });
    }

    $("opt-custom-symbols").addEventListener("input", (event) => {
      state.custom_symbols = event.target.value;
      evaluateAndRegenerate(true);
      writeStoredSettings(state);
    });

    $("reset-symbols-btn").addEventListener("click", () => {
      state.custom_symbols = DEFAULT_SYMBOLS;
      $("opt-custom-symbols").value = DEFAULT_SYMBOLS;
      evaluateAndRegenerate(true);
      writeStoredSettings(state);
    });

    document.querySelectorAll(".pin-choice").forEach((el) => {
      el.addEventListener("click", () => {
        const len = Number(el.dataset.pinLength);
        if (!PIN_LENGTHS.has(len)) return;
        state.pin_length = len;
        syncControlsFromState();
        evaluateAndRegenerate(true);
        writeStoredSettings(state);
      });
    });

    $("drawer-toggle").addEventListener("click", () => {
      setDrawerOpen(!drawerOpen);
    });

    const nudgeQuantity = (delta) => {
      const current = readNumericInput("opt-quantity");
      const base = Number.isInteger(current) ? current : state.quantity;
      const next = Math.max(MIN_QUANTITY, Math.min(MAX_QUANTITY, base + delta));
      $("opt-quantity").value = String(next);
      evaluateAndRegenerate(true);
      writeStoredSettings(state);
    };

    $("qty-dec").addEventListener("click", () => nudgeQuantity(-1));
    $("qty-inc").addEventListener("click", () => nudgeQuantity(1));
    $("opt-quantity").addEventListener("input", () => {
      evaluateAndRegenerate(true);
      writeStoredSettings(state);
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && event.target.tagName !== "BUTTON") {
        event.preventDefault();
        evaluateAndRegenerate(true);
      } else if (event.altKey && event.key.toLowerCase() === "t") {
        event.preventDefault();
        const next = state.theme === "forest" ? "swiss" : "forest";
        applyTheme(next);
        writeStoredSettings(state);
      } else if (event.altKey && event.key.toLowerCase() === "h") {
        event.preventDefault();
        state.show_passwords = !state.show_passwords;
        applyMask();
        writeStoredSettings(state);
      }
    });
  }

  /**
   * Hydrate theme at the very top of initialization inside try/finally so no
   * storage or API failure can ever block deterministic first-paint theming.
   */
  async function init() {
    let hydratedTheme = "forest";
    let loaded = Object.assign({}, DEFAULTS);
    try {
      const raw = await readStoredSettings();
      loaded = sanitizeSettings(raw);
      hydratedTheme = normalizeTheme(raw && raw.theme);
    } catch (_err) {
      hydratedTheme = "forest";
      loaded = Object.assign({}, DEFAULTS);
    } finally {
      Object.assign(state, loaded, { theme: hydratedTheme });
      applyTheme(hydratedTheme);
      applyReducedMotion(state.reduced_motion);
    }

    syncControlsFromState();
    bindEvents();
    evaluateAndRegenerate(true);
  }

  return { init, applyTheme, state };
}

// Export pure helpers when loaded inside non-browser test harnesses (e.g. JSC).
if (typeof globalThis !== "undefined") {
  globalThis.__PWGEN_EXT__ = {
    DEFAULTS,
    normalizeTheme,
    sanitizeSettings,
    sanitizeCustomSymbols,
    buildSets,
    findPasswordProblem,
    countValidPasswords,
    estimatePasswordEntropy,
    generatePassword,
    generatePin,
    createController,
  };
}

if (typeof document !== "undefined" && document.getElementById && document.getElementById("output-field")) {
  const controller = createController();
  controller.init();
}
