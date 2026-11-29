/* Transport, status pill and toast for the POD HD500 UI (loaded after gear.js, before app.js).
 * Globals shared with app.js: S (latest state), render().
 */
'use strict';

/* Form factor: 'tablet' or 'phone' (style.css, html[data-form]). In the app Android says which it is (its own rule:
 * the screen's shorter side is 600 dp or more); in a browser the screen is measured the same way. Either way the window
 * itself must be 600 px wide, so a tablet's narrow split-screen gets the phone layout. The window's height is not
 * asked: the on-screen keyboard must not turn a tablet into a phone. */
function formFactor() {
  const shell = window.PodBridge && window.PodBridge.formFactor ? window.PodBridge.formFactor() : '';
  const tablet = shell ? shell === 'tablet' : Math.min(screen.width, screen.height) >= 600;
  return tablet && window.innerWidth >= 600 ? 'tablet' : 'phone';
}
function applyForm() { document.documentElement.dataset.form = formFactor(); }
applyForm();
window.addEventListener('resize', applyForm);

let S = null;                 // latest state from the bridge, or a snapshot while there is no bridge (S.snapshot set)
let live = false;             // S is what the bridge says now

/* ---------- transport ----------
 * Two ways to reach the bridge, same commands and same state either way:
 *   HTTP    - a browser talking to bridge/server.py (POST /api/cmd, GET /api/events)
 *   native  - inside the phone app: window.PodBridge carries JSON over the Bluetooth link
 *             (docs/link-protocol.md). PodBridge.start(), .send(json), .asset(name);
 *             the shell calls window.podOnMessage(json) for everything coming back.
 */
const NATIVE = window.PodBridge || (() => {
  try { return window.parent !== window && window.parent.PodBridgeForTest; } catch (e) { return null; }   // framed by another origin
})() || null;
let link = NATIVE ? 'starting' : 'http';        // native only: scanning / connecting / connected / disconnected / off / denied /
                                                //   unpaired, locked (bridge found, this phone not paired with it; locked = it takes no new devices now) / pairing /
                                                //   released (the user disconnected; stays so until Connect)
const waiting = new Map(); let nextRid = 1, nameTable = null;

function cmd(c, quiet) {
  if (NATIVE) {
    if (link !== 'connected') { if (!quiet) toast('Not connected to the bridge', true); return Promise.resolve({ ok: false }); }
    if (quiet) { NATIVE.send(JSON.stringify(c)); return Promise.resolve({ ok: true }); }   // slider streams: no reply wanted
    return new Promise(resolve => {
      const rid = nextRid++;
      waiting.set(rid, resolve);
      setTimeout(() => { if (waiting.delete(rid)) resolve({ ok: false, error: 'No answer from the bridge' }); }, 5000);
      NATIVE.send(JSON.stringify(Object.assign({ rid }, c)));
    }).then(r => { if (!r.ok) toast(r.error || 'Command failed', true); return r; });
  }
  return fetch('/api/cmd', { method: 'POST', body: JSON.stringify(c) })
    .then(r => r.json()).then(r => { if (!r.ok) toast(r.error || 'Command failed', true); return r; })
    .catch(() => toast('Lost contact with the app server', true));
}
const pend = new Map(); let pendTimer = null;
function cmdThrottled(key, c) {            // slider drags: at most one message per parameter every 40 ms
  pend.set(key, c);
  if (!pendTimer) pendTimer = setTimeout(() => { pendTimer = null; for (const x of pend.values()) cmd(x, true); pend.clear(); }, 40);
}
window.podOnMessage = function (m) {       // native transport: everything the bridge or the shell sends
  if (typeof m === 'string') m = JSON.parse(m);
  if (m.t === 'link') {
    const was = link; link = m.state;
    if (link === 'connected' && was !== 'connected') NATIVE.send(JSON.stringify({ op: 'hello', v: PROTOCOL }));
    if (link !== 'connected') live = false;
    if (was === 'pairing' && link === 'unpaired') toast('Pairing did not complete', true);
    setStatus(false);
    if (S && typeof render === 'function') render();        // Setup shows the link (Disconnect / Connect)
  } else if (m.t === 'names') {
    nameTable = m;
    if (S) { S.setlists = m.setlists; S.names = m.names; render(); }
  } else if (m.t === 'state') {
    if (!nameTable) return;
    gotState(Object.assign(m, { setlists: nameTable.setlists, names: nameTable.names }));
  } else if (m.t === 'reply') {
    const done = waiting.get(m.rid);
    if (done) { waiting.delete(m.rid); done(m); } else if (!m.ok) toast(m.error || 'Command failed', true);
  }
};
function connect() {
  if (NATIVE) return NATIVE.start();
  if (location.search.includes('poll')) {       // polling instead of an open stream (automated screenshots and selftest.html)
    const poll = () => fetch('/api/state').then(r => r.json()).then(gotState).catch(() => setStatus(false));
    poll(); setInterval(poll, 200); return;
  }
  const es = new EventSource('/api/events');
  es.onmessage = e => gotState(JSON.parse(e.data));
  es.onerror = () => setStatus(false);
}
/* ---------- something to show without a bridge ----------
 * The phone app keeps the last state the bridge sent (localStorage) and shows it at start, before or
 * without a connection; sample.json stands in on a very first start. Nothing can be changed then:
 * cmd() refuses, and the note under the header says what is on screen.
 */
const SNAP_KEY = 'podhd.snapshot.1';
let snapTimer = null;
let pod = 'unknown';          // what the bridge says about the POD: 'on', 'starting' (switched on, not answering yet), 'off'
let bridgeUp = false, bridgeMode = '';        // the bridge itself is heard (whatever the POD does); 'usb' or 'demo'
function gotState(s) {
  pod = s.pod || (s.ready === false ? 'starting' : 'on');      // bridges before 0.2.21 have no "pod"
  bridgeMode = s.mode;
  if (pod !== 'on') {           // the bridge is there, the POD is not: keep what is on screen, nothing can be changed
    live = false;
    setStatus(true);
    if (S) render();
    return;
  }
  S = s; live = true; setStatus(true); render();
  if (NATIVE && !snapTimer) snapTimer = setTimeout(() => {
    snapTimer = null;
    try { localStorage.setItem(SNAP_KEY, JSON.stringify(Object.assign({}, S, { snapshot: 'last', task: null, message: '', error: '' }))); } catch (e) { /* storage off or full */ }
  }, 1500);
}
function showSnapshot() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(SNAP_KEY)); } catch (e) { /* none, or storage off */ }
  (saved && saved.patch ? Promise.resolve(saved) : loadJson('sample.json')).then(s => {
    if (S || !s || !s.patch) return;            // the bridge was quicker
    S = s; setStatus(false); render();
  }).catch(() => {});
}
let toastTimer = null, lastMessage = null;      // lastMessage: the bridge's message already seen (null: none yet, so an old one is not announced at start)
function toast(text, isError) {
  const t = $('#toast');
  t.textContent = text; t.className = 'toast' + (isError ? ' err' : ''); t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, isError ? 6000 : 3500);
}
const LINK_NAME = 'PODHD Link';             // the bridge's Bluetooth name
const APP_VERSION = NATIVE && NATIVE.version ? NATIVE.version() : '';      // the phone app's own version (a browser shows the UI version the bridge serves)
const PROTOCOL = '2.2';                     // what this UI speaks, MAJOR.MINOR; keep equal to PROTOCOL in bridge/versions.py (history there)
const LINK_TEXT = { starting: 'Starting…', scanning: 'Searching…', connecting: 'Connecting…', connected: 'Loading…', off: 'Bluetooth is off',
  denied: 'Bluetooth not allowed', unpaired: 'Not paired', locked: 'Not paired', pairing: 'Pairing…', released: 'Disconnected' };
function linkNote() {                       // the line under the header while there is no live link: [text, button label, action]
  if (bridgeUp && (!NATIVE || link === 'connected') && pod !== 'on') {
    const there = NATIVE ? LINK_NAME + ' is connected' : 'The bridge is running';
    return [pod === 'starting' ? there + ' · the POD HD500 is starting…' : there + ' · the POD HD500 is switched off, or not plugged into it'];
  }
  if (NATIVE && NATIVE.pair) {
    if (link === 'released' && NATIVE.connect) return ['Disconnected from ' + LINK_NAME + ' · another device can use it now', 'Connect', () => NATIVE.connect()];
    if (link === 'unpaired') return [LINK_NAME + ' found · this ' + formFactor() + ' is not paired with it yet', 'Pair', () => NATIVE.pair()];
    if (link === 'locked') return [LINK_NAME + ' is not open for pairing. Switch the bridge off and on and pair within 3 minutes, or tap “Pair another device” in Setup on a paired device.', 'Try again', () => NATIVE.pair()];
    if (link === 'pairing') return ['Pairing with ' + LINK_NAME + '… confirm it on this ' + formFactor()];
    if (link === 'off' && NATIVE.enableBluetooth) return ['Bluetooth is off', 'Turn on', () => NATIVE.enableBluetooth()];
  }
  return ['Not connected · showing ' + (S.snapshot === 'sample' ? 'a sample preset' : 'the last preset received')];
}
/* Two lights in the header: the link to the bridge (Bluetooth in the app, the network in a browser) and the POD
 * behind it. The POD's is grey while the link is down - nothing is known about it then. */
function setStatus(up) {
  bridgeUp = up;
  const el = $('#status'), text = $('#status-text'), note = $('#offline-note');
  const linkUp = up && (!NATIVE || link === 'connected'), on = linkUp && live, demo = bridgeMode === 'demo';
  note.hidden = on || !S;
  if (!note.hidden) {
    const [words, label, action] = linkNote();
    if (note.dataset.key !== words) {         // rebuilt only when it says something new: a tap on its button must not be lost
      note.dataset.key = words;
      note.className = 'offline-note' + (label || words.length > 60 ? ' act' : '');
      note.textContent = '';
      note.append(Object.assign(document.createElement('span'), { textContent: words }));
      if (label) note.append(Object.assign(document.createElement('button'), { textContent: label, onclick: action }));
    }
  }
  el.className = 'status ' + (linkUp ? (demo ? 'demo' : 'usb') : 'down');
  text.textContent = linkUp ? (NATIVE ? 'BT' : 'Bridge') : NATIVE ? (LINK_TEXT[link] || 'Disconnected') : 'Disconnected';
  const p = !linkUp ? 'unknown' : demo ? 'demo' : pod;
  $('#pod').className = 'status pod ' + p;
  $('#pod-text').textContent = { demo: 'Demo', starting: 'POD starting', off: 'POD off' }[p] || 'POD';
}
