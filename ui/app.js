/* POD HD500 control UI: views and interaction.
 * gear.js draws the hardware, transport.js talks to the bridge (HTTP or the phone's Bluetooth link).
 * State lives on the bridge; this file renders it and turns gestures into commands.
 *
 * Tone view: a signal-chain row of gear (tap = select, tap twice = choose a model, swipe up/down =
 * on/off) and below it the selected piece of gear, large, with knobs you turn on the gear itself.
 */
'use strict';

let CAT = null;                               // catalog.json (models, parameters, units, menus)
const FX = new Map(), FXCAT = new Map(), FXIDX = new Map();   // fx model id -> definition / category / index in category
const ui = { view: 'tone', sel: null, setlistView: null, busy: false, pending: false, sheet: null, shownSel: null, lastTap: null };
const EMPTY_FX = 0x020DFFFF, NO_AMP = 0x0007FFFF, TEMPO_SYNC_ID = 0x3F200000;
const ZONE_NAMES = { pre: 'Before the split', a_pre: 'Path A · before amp', b_pre: 'Path B · before amp', a_post: 'Path A · after amp', b_post: 'Path B · after amp', post: 'After the mixer' };
const CHAIN_LABEL = { dynamics: 'DYN', distortion: 'DRIVE', modulation: 'MOD', filter: 'FILTER', pitch: 'PITCH', eq: 'EQ', delay: 'DELAY', reverb: 'REVERB', volume: 'VOL', wah: 'WAH', fxloop: 'LOOP' };
const FS_OPTIONS = [{ value: 0, label: 'None' }, ...[1, 2, 3, 4, 5, 6, 7, 8].map(i => ({ value: i, label: 'FS' + i })), { value: 9, label: 'EXP toe switch' }];
const slotLabel = p => String((p >> 2) + 1).padStart(2, '0') + 'ABCD'[p & 3];
const fsNumber = fs => !fs ? 0 : fs.startsWith('FS') ? +fs.slice(2) : 9;

/* ---------- value formatting (mirror of devices/hd500/patch.py fmt_value) ---------- */
function fmtKnob(p, raw) {
  const v = p.lo + raw * (p.hi - p.lo), f = p.format || 'Percent';
  if (f === 'Pan' || f === 'FXPan') return Math.abs(v) < 0.5 ? 'Center' : Math.round(Math.abs(v)) + '%' + (v < 0 ? 'L' : 'R');
  if (f === 'kHz_10ths_Off') return raw >= 1 ? 'Off' : (v / 1000).toFixed(1) + ' kHz';
  const t = v.toFixed(p.decimals || 0);
  return p.unit === '%' ? t + '%' : (t + ' ' + (p.unit || '')).trim();
}
const fmtPan = v => Math.abs(v) < 0.005 ? 'Center' : Math.round(Math.abs(v) * 100) + '%' + (v < 0 ? ' L' : ' R');
const fmtDb = v => (v > 0 ? '+' : '') + v.toFixed(1) + ' dB';
const PERCENT = { lo: 0, hi: 100, unit: '%', decimals: 0, format: 'Percent' };

/* ---------- small widgets ---------- */
function holdRender(on) { ui.busy = on; if (!on && ui.pending) { ui.pending = false; render(); } }
function selectBox(options, value, onchange, attrs) {
  return h('select', Object.assign({
    onfocus: () => { ui.busy = true; }, onblur: () => holdRender(false),
    onchange: e => { const v = e.target.value; e.target.blur(); onchange(v); },
  }, attrs || {}), options.map(o => h('option', { value: o.value, selected: String(o.value) === String(value), disabled: o.disabled }, o.label)));
}
const field = (label, control) => h('label', { class: 'field', 'data-field': label }, h('span', {}, label), control);
function slider(o) {                          // o: value,min,max,step,format(v),send(v),label
  const min = o.min ?? 0, max = o.max ?? 1, out = h('span', { class: 'val' }, o.format(o.value));
  const fill = v => ((v - min) / (max - min) * 100).toFixed(1) + '%';
  const input = h('input', {
    type: 'range', min, max, step: o.step ?? 0.001, value: o.value, style: '--fill:' + fill(o.value), 'aria-label': o.label,
    onpointerdown: () => holdRender(true),
    oninput: e => { const v = parseFloat(e.target.value); out.textContent = o.format(v); e.target.style.setProperty('--fill', fill(v)); o.send(v); },
    onchange: () => holdRender(false), onpointerup: () => holdRender(false), onpointercancel: () => holdRender(false),
  });
  return h('div', { class: 'slider', 'data-slider': o.label }, h('div', { class: 'slider-top' }, h('span', {}, o.label), out), input);
}
const lcd = (name, options, value, onchange) => h('label', { class: 'lcd', 'data-field': name }, h('span', {}, name), selectBox(options, value, onchange));
/* a knob bound to one command stream; map() turns the 0..1 knob position into the value to send */
function boundKnob(o) {
  return Gear.knob({
    value: o.value, label: o.label, style: o.style, tag: o.tag, text: o.text, onLabel: o.onLabel,
    onStart: () => holdRender(true), onEnd: () => holdRender(false), onInput: v => cmdThrottled(o.key, o.command(v)),
  });
}

function cog() {
  const s = h('span', { class: 'cog' });
  s.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="5.2" fill="none" stroke="currentColor" stroke-width="2.8" stroke-dasharray="2.05 2.03"/><circle cx="8" cy="8" r="3.6" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
  return s;
}

/* ---------- blocks ---------- */
function blockOf(key) {                       // key: fx1..fx8, amp_a, amp_b, mixer
  if (key === 'mixer') return { kind: 'mixer' };
  if (key.startsWith('amp')) { const a = S.patch.amps[key === 'amp_b' ? 1 : 0]; return { kind: 'amp', amp: a, slot: a.slot, enabled: a.enabled, empty: a.empty }; }
  const f = S.patch.fx[+key.slice(2) - 1];
  return { kind: 'fx', fx: f, slot: f.slot, enabled: f.enabled, empty: f.empty };
}
function toggleBlock(key) {
  const b = blockOf(key);
  if (b.kind !== 'mixer' && !b.empty) cmd({ op: 'enable', slot: b.slot, on: !b.enabled });
}
function select(key) { ui.sel = key; location.hash = 'tone/' + key; render(); }
function choose(key) {                        // open the model list for a block
  const b = blockOf(key);
  if (b.kind === 'fx') openSheet({ kind: 'picker', fx: b.fx.fx, cat: b.fx.category_key || 'dynamics' });
  else if (b.kind === 'amp') openSheet({ kind: 'amppicker', amp: key === 'amp_b' ? 1 : 0, pre: / Pre$/.test(b.amp.name) });
}

/* ---------- thumbnails for the chain and the pickers ---------- */
function miniPedal(name, catKey, modelId, enabled, values) {
  const look = Gear.pedalLook(catKey, FXIDX.get(modelId), name);
  return Gear.pedal({ name, kind: '', catKey, index: FXIDX.get(modelId), enabled, mini: true, controls: values.slice(0, 3).map(v => Gear.knob({ mini: true, value: v, style: look[2] })) });
}
function miniAmp(name, enabled, values) {
  const look = Gear.ampLook(name);
  return Gear.ampHead({ name, enabled, mini: true, controls: values.slice(0, 5).map(v => Gear.knob({ mini: true, value: v, style: look.knob })) });
}
const wide = name => { const p = Gear.photoOf(name); return !!p && p.w > p.h * 1.25; };
const knobValues = f => f.params.filter(p => p.kind === 'knob').map(p => p.raw);
function defaultKnobs(def) { return def.params.filter(p => p.kind === 'knob').map((p, i) => [.5, .35, .65, .45, .6][i % 5]); }

/* ---------- signal chain ---------- */
function chainItem(key, label, gear, state) {
  const el = h('button', { class: 'citem' + (ui.sel === key ? ' sel' : '') + (state || ''), 'data-block': key }, h('span', { class: 'cgear' }, gear), h('span', { class: 'clabel' }, label));
  let start = null, swiped = false;
  el.addEventListener('pointerdown', e => { start = { x: e.clientX, y: e.clientY }; swiped = false; });
  el.addEventListener('pointerup', e => {
    if (start && Math.abs(e.clientY - start.y) > 26 && Math.abs(e.clientX - start.x) < 24) { swiped = true; toggleBlock(key); }
    start = null;
  });
  el.addEventListener('click', () => {
    if (swiped) return;
    const now = Date.now(), twice = ui.sel === key && ui.lastTap && ui.lastTap.key === key && now - ui.lastTap.t < 450;
    ui.lastTap = { key, t: now };
    if (twice) choose(key); else select(key);
  });
  return el;
}
function fxItem(n) {
  const f = S.patch.fx[n - 1], key = 'fx' + n;
  if (f.empty) return chainItem(key, 'ADD', h('span', { class: 'plus' }, '+'), ' empty');
  return chainItem(key, CHAIN_LABEL[f.category_key] || f.category, miniPedal(f.name, f.category_key, f.model_id, f.enabled, knobValues(f)), (wide(f.name) ? ' wide' : '') + (f.enabled ? '' : ' off'));
}
function ampItem(i) {
  const a = S.patch.amps[i], key = i ? 'amp_b' : 'amp_a', dual = S.patch.amp_position === 'paths';
  if (a.empty) return chainItem(key, dual ? 'AMP ' + a.path : 'AMP', h('span', { class: 'plus' }, '+'), ' empty wide');
  return chainItem(key, dual ? 'AMP ' + a.path : 'AMP', miniAmp(a.name, a.enabled, a.params.map(p => p.raw)), ' wide' + (a.enabled ? '' : ' off'));
}
function mixerItem() {
  const m = S.patch.mixer;
  return chainItem('mixer', 'MIXER', h('span', { class: 'mini-mixer' },
    [m.a.pan, m.b.pan].map(p => Gear.knob({ mini: true, value: (p + 1) / 2, style: 'silver' })),
    [m.a.level_db, m.b.level_db].map(l => h('span', { class: 'fader' }, h('i', { style: 'bottom:' + Math.max(0, Math.min(100, (l + 60) / 72 * 100)) + '%' })))));
}
function renderChain() {
  const lay = S.layout, pos = S.patch.amp_position, inPaths = pos === 'paths';
  const zone = z => lay[z].map(fxItem), run = (items, cls) => h('div', { class: 'run ' + (cls || '') }, items);
  const a = [...zone('a_pre'), ...(inPaths ? [ampItem(0)] : []), ...zone('a_post')];
  const b = [...zone('b_pre'), ...(inPaths ? [ampItem(1)] : []), ...zone('b_post')];
  const split = a.length || b.length;
  return h('section', { class: 'chain-wrap' }, h('div', { class: 'chain' + (split ? ' dual' : '') },
    h('span', { class: 'jack' }, 'IN'),
    run([...zone('pre'), ...(pos === 'pre' ? [ampItem(0)] : [])]),
    split ? h('div', { class: 'split' }, h('span', { class: 'lane-tag a' }, 'A'), h('span', { class: 'lane-tag b' }, 'B'), run(a, 'lane'), run(b, 'lane')) : null,
    run([mixerItem(), ...(pos === 'post' ? [ampItem(0)] : []), ...zone('post')]),
    h('span', { class: 'jack' }, 'OUT')));
}

/* ---------- stage: the selected piece of gear, large ---------- */
function stageFx(n) {
  const f = S.patch.fx[n - 1], slot = f.slot;
  const bar = h('div', { class: 'stage-bar' },
    h('button', { class: 'chip strong', 'data-act': 'model', onclick: () => choose('fx' + n) }, f.empty ? 'Add an effect' : f.name, h('span', { class: 'tri' })),
    h('button', { class: 'chip', 'data-act': 'settings', onclick: () => openSheet({ kind: 'block', fx: n }) }, ZONE_NAMES[f.zone].split(' · ')[0], f.footswitch ? ' · ' + f.footswitch.replace('EXP toe switch', 'Toe') : '', cog()));
  if (f.empty) {
    return [h('button', { class: 'socket', 'data-act': 'add', onclick: () => choose('fx' + n) }, h('span', { class: 'plus' }, '+'), h('span', {}, 'Empty slot ' + n), h('small', {}, 'Tap to add an effect')), bar];
  }
  const def = FX.get(f.model_id), defs = new Map((def ? def.params : []).map(p => [p.id, p])), look = Gear.photoOf(f.name) ? [0, 0, 'silver'] : Gear.pedalLook(f.category_key, FXIDX.get(f.model_id), f.name);
  const controls = [], menus = [];
  for (const p of f.params) {
    const d = defs.get(p.id);
    if (d && d.kind === 'menu' && d.options.length) {
      const isF = d.float, count = d.options.length, cur = isF ? d.options[Math.round(p.raw * (count - 1))].value : p.raw;
      menus.push(lcd(p.name, d.options, cur, v => {
        const i = d.options.findIndex(o => String(o.value) === v);
        cmd({ op: 'param', slot, id: p.id, float: isF, value: isF ? i / (count - 1) : +v });
      }));
    } else {
      const kd = d && d.kind === 'knob' ? d : PERCENT;
      controls.push(boundKnob({ value: p.raw, label: p.name, style: look[2], tag: p.controller ? p.controller.replace('EXP-', 'E') : null, text: v => fmtKnob(kd, v),
        key: slot + ':' + p.id, command: v => ({ op: 'param', slot, id: p.id, value: v }), onLabel: () => openSheet({ kind: 'param', fx: n, id: p.id }) }));
    }
  }
  if (def && def.params.some(p => p.id === TEMPO_SYNC_ID)) menus.push(lcd('SYNC', CAT.tempo_sync, f.tempo_sync, v => cmd({ op: 'tempo_sync', slot, note: +v })));
  return [Gear.pedal({ name: f.name, kind: f.category, catKey: f.category_key, index: FXIDX.get(f.model_id), enabled: f.enabled, controls, menus,
    onStomp: () => cmd({ op: 'enable', slot, on: !f.enabled }) }), bar];
}
function stageAmp(i) {
  const a = S.patch.amps[i], key = i ? 'amp_b' : 'amp_a', slot = a.slot, cab = a.cab;
  const bar = h('div', { class: 'stage-bar' },
    h('button', { class: 'chip strong', 'data-act': 'model', onclick: () => choose(key) }, a.empty ? 'Add an amp' : a.name, h('span', { class: 'tri' })),
    i === 0 ? h('button', { class: 'chip', 'data-act': 'settings', onclick: () => openSheet({ kind: 'ampset' }) }, { pre: 'Before the split', paths: 'Dual amps', post: 'After the mixer' }[S.patch.amp_position] || 'Position', cog()) : null);
  if (a.empty) return [h('button', { class: 'socket wide', 'data-act': 'add', onclick: () => choose(key) }, h('span', { class: 'plus' }, '+'), h('span', {}, 'No amp in path ' + a.path), h('small', {}, 'Tap to add one')), bar];
  const look = Gear.photoOf(a.name) ? { knob: 'silver' } : Gear.ampLook(a.name);
  const combo = !!Gear.photoKey(a.name) && Gear.photoKey(a.name) === Gear.photoKey(cab.name);      // amp and cab are the same combo: one photo
  const knobs = (page, style) => CAT.amp_params.filter(d => d.page === page).map(d => {
    const p = a.params.find(x => x.id === d.id);
    return p && boundKnob({ value: p.raw, label: d.name, style, text: v => fmtKnob(d, v), key: slot + ':' + d.id, command: v => ({ op: 'param', slot, id: d.id, value: v }) });
  });
  return [
    Gear.ampHead({ name: a.name, enabled: a.enabled, controls: knobs(1, look.knob), onPower: () => cmd({ op: 'enable', slot, on: !a.enabled }) }),
    Gear.cab({ name: cab.name, combo, tag: cab.name + ' · ' + cab.mic.label, onclick: () => openSheet({ kind: 'cab', amp: i }) }),
    Gear.rack('POWER AMP', knobs(2, 'black')),
    bar];
}
function stageMixer() {
  const m = S.patch.mixer;
  const strip = (k, lvl, pan) => h('div', { class: 'strip' }, h('div', { class: 'strip-name' }, 'PATH ' + k.toUpperCase()),
    boundKnob({ value: (Math.max(-60, m[k].level_db) + 60) / 72, label: 'LEVEL', style: 'silver', text: v => fmtDb(-60 + 72 * v), key: 'sys' + lvl, command: v => ({ op: 'sys', id: lvl, value: Math.round((-60 + 72 * v) * 10) / 10 }) }),
    boundKnob({ value: (m[k].pan + 1) / 2, label: 'PAN', style: 'black', text: v => fmtPan(2 * v - 1), key: 'sys' + pan, command: v => ({ op: 'sys', id: pan, value: Math.round((2 * v - 1) * 100) / 100 }) }));
  return [h('div', { class: 'console' }, h('div', { class: 'console-title' }, 'MIXER'), h('div', { class: 'strips' }, strip('a', 0x2C, 0x2E), strip('b', 0x2D, 0x2F))),
    h('p', { class: 'note soon' }, 'Variax, L6 LINK and tempo-sync / trails utilities')];
}

/* ---------- sheets (panels sliding up from the bottom) ---------- */
function openSheet(s) { ui.sheet = s; renderSheet(); }
function closeSheet() { ui.sheet = null; holdRender(false); renderSheet(); }
const SHEETS = {
  picker(s) {
    const cat = CAT.fx_categories.find(c => c.key === s.cat) || CAT.fx_categories[0], f = S.patch.fx[s.fx - 1];
    return ['Choose an effect · slot ' + s.fx, [
      h('div', { class: 'chips' }, CAT.fx_categories.map(c => h('button', { class: 'chip' + (c.key === cat.key ? ' active' : ''), 'data-cat': c.key, onclick: () => openSheet({ kind: 'picker', fx: s.fx, cat: c.key }) }, c.name))),
      h('div', { class: 'pick-grid' }, cat.models.map(m => h('button', { class: 'pick' + (m.id === f.model_id ? ' cur' : ''), 'data-model': m.id,
        onclick: () => { cmd({ op: 'model', slot: f.slot, model: m.id }); closeSheet(); } }, h('span', { class: 'pick-gear' + (wide(m.name) ? ' wide' : '') }, miniPedal(m.name, cat.key, m.id, true, defaultKnobs(m))), h('span', { class: 'pick-name' }, m.name)))),
    ]];
  },
  amppicker(s) {
    const a = S.patch.amps[s.amp], list = CAT.amps.filter(m => / Pre$/.test(m.name) === !!s.pre);
    return ['Choose an amp · path ' + a.path, [
      h('div', { class: 'chips' },
        h('button', { class: 'chip' + (!s.pre ? ' active' : ''), 'data-cat': 'full', onclick: () => openSheet({ kind: 'amppicker', amp: s.amp, pre: false }) }, 'Amps'),
        h('button', { class: 'chip' + (s.pre ? ' active' : ''), 'data-cat': 'pre', onclick: () => openSheet({ kind: 'amppicker', amp: s.amp, pre: true }) }, 'Preamps only'),
        h('button', { class: 'chip danger', 'data-model': NO_AMP, onclick: () => { cmd({ op: 'model', slot: a.slot, model: NO_AMP }); closeSheet(); } }, 'No amp')),
      h('div', { class: 'pick-grid amps' }, list.map(m => h('button', { class: 'pick' + (m.id === a.model_id ? ' cur' : ''), 'data-model': m.id,
        onclick: () => { cmd({ op: 'model', slot: a.slot, model: m.id }); closeSheet(); } }, h('span', { class: 'pick-gear' }, miniAmp(m.name, true, [.5, .4, .6, .55, .65])), h('span', { class: 'pick-name' }, m.name.replace(/ Pre$/, ''))))),
    ]];
  },
  block(s) {
    const n = s.fx, f = S.patch.fx[n - 1], list = S.layout[f.zone], idx = list.indexOf(n);
    return [f.empty ? 'Slot ' + n : f.name, [
      h('div', { class: 'fields' },
        field('Position', selectBox(Object.entries(ZONE_NAMES).map(([value, label]) => ({ value, label })), f.zone, v => cmd({ op: 'move', fx: n, zone: v, index: 99 }))),
        field('Order in that section', h('div', { class: 'row' },
          h('button', { class: 'btn', 'data-act': 'earlier', disabled: idx <= 0, onclick: () => cmd({ op: 'move', fx: n, zone: f.zone, index: idx - 1 }) }, '‹ Earlier'),
          h('button', { class: 'btn', 'data-act': 'later', disabled: idx >= list.length - 1, onclick: () => cmd({ op: 'move', fx: n, zone: f.zone, index: idx + 1 }) }, 'Later ›'))),
        !f.empty && field('Footswitch', selectBox(FS_OPTIONS, fsNumber(f.footswitch), v => cmd({ op: 'footswitch', slot: f.slot, fs: +v })))),
      h('div', { class: 'row end' },
        h('button', { class: 'btn', 'data-act': 'model', onclick: () => choose('fx' + n) }, f.empty ? 'Add an effect' : 'Change effect'),
        !f.empty && h('button', { class: 'btn danger', 'data-act': 'remove', onclick: () => { cmd({ op: 'model', slot: f.slot, model: EMPTY_FX }); closeSheet(); } }, 'Remove')),
    ]];
  },
  ampset() {
    return ['Amp position', [h('div', { class: 'fields' },
      field('Amp position', selectBox([{ value: 'pre', label: 'Before the split' }, { value: 'paths', label: 'In path A (dual-amp layout)' }, { value: 'post', label: 'After the mixer' }],
        S.patch.amp_position, v => cmd({ op: 'amp_position', position: v })))),
    h('p', { class: 'note soon' }, 'DT amp class / topology / mode')]];
  },
  cab(s) {
    const a = S.patch.amps[s.amp], cab = a.cab;
    const k = (label, id, raw) => boundKnob({ value: raw, label, style: 'black', text: v => fmtKnob(PERCENT, v), key: 'sys' + id, command: v => ({ op: 'sys', id, value: v }) });
    const shot = (name, cls) => { const p = Gear.photoOf(name); return p && h('figure', { class: 'shot ' + cls }, h('img', { src: 'gear/' + p.f, alt: '' }), h('figcaption', {}, p.product)); };
    const shots = [shot(cab.name, 'cab-shot'), shot(cab.mic.label, 'mic-shot')].filter(Boolean);
    return ['Cabinet & microphone · amp ' + a.path, [
      shots.length ? h('div', { class: 'shots' }, shots) : null,
      h('div', { class: 'fields' },
        field('Cab model', selectBox(CAT.cabs.map(m => ({ value: m.id, label: m.name })), cab.model_id, v => cmd({ op: 'model', slot: cab.slot, model: +v }))),
        field('Microphone', selectBox(CAT.mics, cab.mic.value, v => cmd({ op: 'sys', id: 0x34 + s.amp, value: +v })))),
      Gear.rack('CAB', [k('E.R.', 0x32 + s.amp, cab.er), cab.params.map(p => k(p.name, p.sys_id, p.raw))], 'in-sheet'),
    ]];
  },
  param(s) {
    const f = S.patch.fx[s.fx - 1], p = f.params.find(x => x.id === s.id);
    if (!p) return ['Parameter', [h('p', { class: 'note' }, 'This parameter is no longer there.')]];
    const d = (FX.get(f.model_id) || { params: [] }).params.find(x => x.id === p.id), kd = d && d.kind === 'knob' ? d : PERCENT;
    const ctl = p.controller ? +p.controller.slice(-1) : 0, key = f.slot + ':' + p.id;
    const sl = (label, fieldName, value) => slider({ value, label, format: v => fmtKnob(kd, v),
      send: v => cmdThrottled(key + fieldName, Object.assign({ op: 'param', slot: f.slot, id: p.id, value: v }, fieldName === 'value' ? {} : { field: fieldName })) });
    return [f.name + ' · ' + p.name, [
      sl('Value', 'value', p.raw),
      h('div', { class: 'fields' }, field('Expression pedal', selectBox([{ value: 0, label: 'Not assigned' }, { value: 1, label: 'EXP-1' }, { value: 2, label: 'EXP-2' }], ctl,
        v => cmd({ op: 'controller', slot: f.slot, id: p.id, controller: +v })))),
      ctl ? [sl('Heel (pedal back)', 'heel', p.heel ?? p.raw), sl('Toe (pedal forward)', 'toe', p.toe ?? p.raw)] : h('p', { class: 'note' }, 'Assign a pedal to sweep this parameter between a heel and a toe value.'),
    ]];
  },
  tempo() {
    const bpm = S.patch.tempo_bpm, set = v => cmd({ op: 'tempo', bpm: Math.max(30, Math.min(240, v)) });
    return ['Tempo', [
      h('div', { class: 'tempo-row' },
        h('button', { class: 'btn round', 'data-act': 'minus', onclick: () => set(Math.round(bpm) - 1) }, '−'),
        h('input', { id: 'bpm', type: 'number', min: 30, max: 240, step: 0.1, inputmode: 'decimal', value: bpm.toFixed(1), 'aria-label': 'Tempo in BPM',
          onfocus: () => { ui.busy = true; }, onblur: () => holdRender(false),
          onchange: e => { const v = parseFloat(e.target.value); e.target.blur(); if (v >= 30 && v <= 240) set(v); } }),
        h('button', { class: 'btn round', 'data-act': 'plus', onclick: () => set(Math.round(bpm) + 1) }, '+')),
      h('button', { class: 'tap', id: 'tap', onclick: tapTempo }, 'TAP'),
      h('p', { class: 'note' }, 'Delays and modulations with tempo sync follow this tempo.'),
    ]];
  },
  more() {
    return ['Preset', [
      h('div', { class: 'fields' }, field('Name (16 characters)', h('div', { class: 'row' },
        h('input', { id: 'rename', type: 'text', maxlength: 16, value: S.patch.name, onfocus: () => { ui.busy = true; }, onblur: () => { ui.busy = false; } }),
        h('button', { class: 'btn', 'data-act': 'rename', onclick: () => { const n = $('#rename').value.trim(); if (n && n !== S.patch.name) cmd({ op: 'rename', name: n }); closeSheet(); } }, 'Rename')))),
      h('p', { class: 'note' }, 'Save and Revert are at the top of the screen. They light up when this preset has changes that are not saved.'),
      h('div', { class: 'row end' },
        h('button', { class: 'btn', 'data-act': 'save', onclick: () => openSheet({ kind: 'save' }) }, 'Save a copy…'),
        (S.backups || []).length ? h('button', { class: 'btn', 'data-act': 'restore', onclick: () => openSheet({ kind: 'restore', scope: 'preset' }) }, 'Restore this slot from a backup…') : null),
    ]];
  },
  save(s) {                                   // s.name / s.setlist / s.preset: what was chosen in this sheet so far
    const dest = s.setlist ?? S.setlist, slot = s.preset ?? S.preset, here = dest === S.setlist && slot === S.preset;
    const typed = () => ($('#save-name') ? $('#save-name').value.trim() : '') || S.patch.name, holds = S.names[dest][slot] || '(unnamed)';
    return ['Save this tone', [
      h('div', { class: 'fields' }, field('Name (16 characters)',
        h('input', { id: 'save-name', type: 'text', maxlength: 16, value: s.name ?? S.patch.name, onfocus: () => { ui.busy = true; }, onblur: () => { ui.busy = false; }, oninput: e => { s.name = e.target.value; } }))),
      h('div', { class: 'savebox', 'data-act': 'box-pod' }, h('h3', {}, 'On the POD'),
        h('div', { class: 'fields' },
          field('Set list', selectBox(S.setlists.map((n, i) => ({ value: i, label: n })), dest, v => { s.setlist = +v; renderSheet(); })),
          field('Slot', selectBox(S.names[dest].map((n, p) => ({ value: p, label: slotLabel(p) + ' · ' + (n || '—') + (dest === S.setlist && p === S.preset ? '  (this one)' : '') })), slot, v => { s.preset = +v; renderSheet(); }))),
        h('p', { class: 'note', 'data-act': 'save-note' }, !S.allow_store ? 'Saving to the POD is switched off on this bridge.'
          : here ? 'Replaces what the POD has stored in this slot. It is kept there when the POD is switched off.'
            : 'Replaces “' + holds + '” in ' + S.setlists[dest] + ' ' + slotLabel(slot) + '. The POD then switches to that slot.'),
        h('button', { class: 'btn primary wide', 'data-act': 'save-pod', disabled: !S.allow_store, onclick: () => cmd({ op: 'store', setlist: dest, preset: slot, name: typed() }).then(r => {
          if (r && r.ok) { toast('Saved to the POD · ' + S.setlists[r.setlist] + ' ' + slotLabel(r.preset)); closeSheet(); }
        }) }, 'Save to the POD · ' + slotLabel(slot))),
      h('div', { class: 'savebox', 'data-act': 'box-app' }, h('h3', {}, 'In the app'),
        h('p', { class: 'note' }, 'Keeps a copy under Presets → My tones. It uses no POD slot, and every device paired with ' + LINK_NAME + ' sees it.'),
        h('button', { class: 'btn wide', 'data-act': 'save-app', onclick: () => cmd({ op: 'tone_save', name: typed() }).then(r => {
          if (r && r.ok) { toast('Saved to My tones · ' + r.name); closeSheet(); }
        }) }, 'Save to My tones')),
    ]];
  },
  revert() {
    return ['Revert changes?', [
      h('p', {}, 'The POD loads ' + slotLabel(S.preset) + ' again as it is stored. Everything changed since then is undone.'),
      h('div', { class: 'row end' },
        h('button', { class: 'btn', 'data-act': 'cancel', onclick: closeSheet }, 'Keep editing'),
        h('button', { class: 'btn danger', 'data-act': 'revert-yes', onclick: () => { cmd({ op: 'reload' }); closeSheet(); } }, 'Revert')),
    ]];
  },
  restore(s) {                                // s.backup / s.scope
    const list = S.backups || [], bid = s.backup ?? (list[0] || {}).id, scope = s.scope || 'preset';
    if (!list.length) return ['Restore from a backup', [h('p', { class: 'note' }, 'There is no backup yet. Make one in Setup.')]];
    const scopes = [{ value: 'preset', label: 'This slot · ' + S.setlists[S.setlist] + ' ' + slotLabel(S.preset) },
      { value: 'setlist', label: 'This set list · ' + S.setlists[S.setlist] + ' (64 presets)' }, { value: 'all', label: 'Everything · all 8 set lists (512 presets)' }];
    return ['Restore from a backup', [
      h('div', { class: 'fields' },
        field('Backup', selectBox(list.map(b => ({ value: b.id, label: backupLabel(b) })), bid, v => { s.backup = v; renderSheet(); })),
        field('What to restore', selectBox(scopes, scope, v => { s.scope = v; renderSheet(); }))),
      h('p', { class: 'note' }, 'The presets stored on the POD are replaced by the ones in the backup; presets that are the same already are left alone. Changes to the current preset that are not saved are lost.'),
      h('div', { class: 'row end' },
        h('button', { class: 'btn', 'data-act': 'cancel', onclick: closeSheet }, 'Cancel'),
        h('button', { class: 'btn danger', 'data-act': 'restore-yes', disabled: !S.allow_store || !!S.task, onclick: () => cmd({ op: 'restore', backup: bid, scope }).then(r => { if (r && r.ok) closeSheet(); }) },
          scope === 'preset' ? 'Restore this slot' : scope === 'setlist' ? 'Restore 64 presets' : 'Restore 512 presets')),
    ]];
  },
  tonedel(s) {
    return ['Delete “' + s.name + '”?', [
      h('p', {}, 'It is removed from My tones. Presets stored on the POD are not touched.'),
      h('div', { class: 'row end' },
        h('button', { class: 'btn', 'data-act': 'cancel', onclick: closeSheet }, 'Keep it'),
        h('button', { class: 'btn danger', 'data-act': 'tone-delete-yes', onclick: () => { cmd({ op: 'tone_delete', id: s.id }); closeSheet(); } }, 'Delete')),
    ]];
  },
};
function renderSheet() {
  const root = $('#sheet-root');
  if (!ui.sheet || !S) { root.replaceChildren(); return; }
  const old = $('.sheet-body', root), keep = old && root.dataset.kind === ui.sheet.kind ? old.scrollTop : 0;
  const [title, body] = SHEETS[ui.sheet.kind](ui.sheet), fresh = !old;
  root.dataset.kind = ui.sheet.kind;
  root.replaceChildren(h('div', { class: 'backdrop', onclick: closeSheet }),
    h('div', { class: 'sheet sheet-' + ui.sheet.kind + (fresh ? ' enter' : ''), role: 'dialog', 'aria-label': title },
      h('div', { class: 'sheet-head' }, h('h2', {}, title), h('button', { class: 'iconbtn', 'data-act': 'close', 'aria-label': 'Close', onclick: closeSheet }, '✕')),
      h('div', { class: 'sheet-body' }, body)));
  $('.sheet-body', root).scrollTop = keep;
}
const taps = [];
function tapTempo(e) {
  const now = performance.now();
  if (taps.length && now - taps[taps.length - 1] > 2000) taps.length = 0;
  taps.push(now); if (taps.length > 5) taps.shift();
  if (taps.length >= 2) cmd({ op: 'tempo', bpm: Math.max(30, Math.min(240, 60000 / ((taps[taps.length - 1] - taps[0]) / (taps.length - 1)))) });
}

/* ---------- views ---------- */
function viewTone() {
  if (!ui.sel) { const first = S.patch.fx.find(f => !f.empty); ui.sel = S.patch.amps[0].empty && first ? 'fx' + first.fx : 'amp_a'; }
  const sel = ui.sel, gear = sel === 'mixer' ? stageMixer() : sel === 'amp_a' ? stageAmp(0) : sel === 'amp_b' ? stageAmp(1) : stageFx(+sel.slice(2));
  return [renderChain(), h('section', { class: 'stage-scroll' }, h('div', { class: 'stage', 'data-stage': sel }, gear))];
}
function presetButtons(setlist) {
  return S.names[setlist].map((name, p) => h('button', { class: (setlist === S.setlist && p === S.preset ? 'cur' : ''), 'data-preset': p,
    onclick: () => { cmd({ op: 'select', setlist, preset: p }); } }, h('span', { class: 's' }, slotLabel(p)), h('span', { class: 'n' }, name || '—')));
}
const fmtWhen = t => t ? new Date(t * 1000).toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
const backupLabel = b => (b.original ? 'Safety backup' : 'Backup') + (b.when ? ' · ' + fmtWhen(b.when) : b.original ? ' · the preset library' : '');
function tonesList() {                        // "My tones": copies kept on the bridge, not in a POD slot
  const list = S.tones || [];
  if (!list.length) return [h('p', { class: 'note', 'data-act': 'tones-empty' }, 'Nothing here yet. Save (at the top, when a preset has changes) or ⋮ → Save a copy… can keep a tone here without using a POD slot.')];
  return [h('p', { class: 'note' }, 'Tap a tone to load it into the current slot. It only plays from there; save it to the POD to keep it in a slot.'),
    h('div', { class: 'tlist' }, list.map(t => h('div', { class: 'trow', 'data-tone': t.id },
      h('button', { class: 'tload', onclick: () => cmd({ op: 'tone_load', id: t.id }).then(r => {
        if (!r || !r.ok) return;
        toast('Loaded “' + t.name + '” · not stored on the POD yet');
        ui.view = 'tone'; ui.sel = null; location.hash = 'tone'; render();
      }) }, h('span', { class: 'n' }, t.name || '(unnamed)'), h('span', { class: 's' }, fmtWhen(t.saved))),
      h('button', { class: 'iconbtn', 'data-act': 'tone-delete', 'aria-label': 'Delete ' + t.name, onclick: () => openSheet({ kind: 'tonedel', id: t.id, name: t.name }) }, '✕'))))];
}
function viewPresets() {
  const sl = ui.setlistView ?? S.setlist, tones = sl === 'tones';
  return [h('div', { class: 'page' }, h('div', { class: 'chips' },
    S.setlists.map((n, i) => h('button', { class: 'chip' + (i === sl ? ' active' : ''), 'data-setlist': i, onclick: () => { ui.setlistView = i; render(); } }, n)),
    h('button', { class: 'chip mine' + (tones ? ' active' : ''), 'data-setlist': 'tones', onclick: () => { ui.setlistView = 'tones'; render(); } }, 'My tones' + ((S.tones || []).length ? ' · ' + S.tones.length : ''))),
    tones ? tonesList() : [h('div', { class: 'pgrid' }, presetButtons(sl)), h('p', { class: 'note soon' }, 'Renaming set lists')])];
}
const tagOf = f => h('span', { class: 'tag cat-' + f.category_key }, f.name);
function viewControllers() {
  const fx = S.patch.fx.filter(f => !f.empty);
  const fsRows = FS_OPTIONS.slice(1).map(o => {
    const mine = fx.filter(f => fsNumber(f.footswitch) === o.value);
    return h('tr', {}, h('td', { class: 'k' }, o.label), h('td', {}, mine.length ? mine.map(tagOf) : h('span', { class: 'note' }, '—')));
  });
  const assign = fx.map(f => h('tr', { 'data-fx': f.fx }, h('td', {}, tagOf(f)), h('td', {}, selectBox(FS_OPTIONS, fsNumber(f.footswitch), v => cmd({ op: 'footswitch', slot: f.slot, fs: +v })))));
  const pedals = [1, 2].map(n => {
    const rows = [];
    for (const f of fx) for (const p of f.params) if (p.controller === 'EXP-' + n) {
      const d = (FX.get(f.model_id) || { params: [] }).params.find(x => x.id === p.id), kd = d && d.kind === 'knob' ? d : PERCENT;
      rows.push(h('tr', {}, h('td', {}, tagOf(f)), h('td', {}, p.name), h('td', {}, fmtKnob(kd, p.heel) + ' → ' + fmtKnob(kd, p.toe)),
        h('td', {}, h('button', { class: 'btn small', onclick: () => { ui.view = 'tone'; ui.sel = 'fx' + f.fx; ui.sheet = { kind: 'param', fx: f.fx, id: p.id }; render(); } }, 'Edit'))));
    }
    const pos = S.pedals[String(n)];
    return h('div', {}, h('h3', {}, 'EXP-' + n, pos != null ? h('span', { class: 'note' }, '  ' + Math.round(pos * 100) + '%') : null),
      pos != null ? h('div', { class: 'meter' }, h('i', { style: 'width:' + pos * 100 + '%' })) : null,
      rows.length ? h('table', { class: 'table' }, rows) : h('p', { class: 'note' }, 'Nothing assigned.'));
  });
  return [h('div', { class: 'page' },
    h('div', { class: 'card' }, h('h2', {}, 'Footswitches'), h('table', { class: 'table' }, fsRows)),
    h('div', { class: 'card' }, h('h2', {}, 'Assign a block to a footswitch'), h('table', { class: 'table' }, assign)),
    h('div', { class: 'card' }, h('h2', {}, 'Expression pedals'), pedals, h('p', { class: 'note' }, 'To assign a parameter, tap the name under its knob.')),
    h('div', { class: 'card' }, h('h2', {}, 'MIDI assign'), h('p', { class: 'note soon' }, 'Footswitch and pedal MIDI messages')))];
}
function bluetoothCard() {                    // phone / tablet app only
  const off = link === 'released', on = bridgeUp && link === 'connected', can = !!NATIVE.disconnect;      // the link, whether or not the POD is on
  const state = on ? 'Connected to ' + LINK_NAME : off ? 'Disconnected from ' + LINK_NAME : (LINK_TEXT[link] || 'Not connected');
  return h('div', { class: 'card', 'data-act': 'bluetooth' }, h('h2', {}, 'Bluetooth'),
    h('p', { 'data-act': 'link-state' }, h('span', { class: 'dot ' + (on ? 'on' : '') }), state),
    h('p', { class: 'note' }, LINK_NAME + ' talks to one device at a time and only to paired ones. Disconnect this ' + formFactor() + ' to let another paired device use it.'),
    h('div', { class: 'btnrow' },
      !can ? null : off ? h('button', { class: 'btn', 'data-act': 'connect', onclick: () => NATIVE.connect() }, 'Connect')
        : h('button', { class: 'btn', 'data-act': 'disconnect', onclick: () => NATIVE.disconnect() }, 'Disconnect'),
      h('button', { class: 'btn', 'data-act': 'pairing', disabled: !on, onclick: () => cmd({ op: 'pairing' }).then(r => {
        if (!r || !r.ok) return;
        ui.pairOpenUntil = Date.now() + r.seconds * 1000;
        toast(LINK_NAME + ' takes a new device for the next ' + Math.round(r.seconds / 60) + ' minutes');
        render();
      }) }, 'Pair another device')),
    ui.pairOpenUntil > Date.now() ? h('p', { class: 'note', 'data-act': 'pair-hint' }, on
      ? 'Pairing is open. Now tap Disconnect here, then start the app on the other device and tap Pair there.'
      : 'Pairing is open. Start the app on the other device and tap Pair there.') : null);
}
function backupCard() {
  const t = S.task, list = S.backups || [], safe = list.find(b => b.original), more = list.filter(b => !b.original);
  return h('div', { class: 'card', 'data-act': 'backups' }, h('h2', {}, 'Backup'),
    safe ? h('p', { 'data-act': 'safety' }, h('span', { class: 'dot on' }), h('b', {}, 'Safety backup'), safe.when ? ' · ' + fmtWhen(safe.when) : '')
      : h('p', { 'data-act': 'safety', class: 'warn' }, h('span', { class: 'dot' }), 'No safety backup yet. Nothing can be saved to the POD until there is one.'),
    h('p', { class: 'note' }, safe ? 'All 512 presets as they were before this app saved anything to the POD. The app never changes or deletes it, so the POD can always be put back to that state.'
      : 'It reads all 512 presets from the POD and keeps them on ' + LINK_NAME + '. It is made once and never changed afterwards.'),
    h('div', { class: 'btnrow' },
      h('button', { class: 'btn', 'data-act': 'backup', disabled: !!t, onclick: () => cmd({ op: 'backup' }) }, t ? t.name + '…' : safe ? 'Make another backup' : 'Make the safety backup'),
      h('button', { class: 'btn', 'data-act': 'restore', disabled: !!t || !list.length, onclick: () => openSheet({ kind: 'restore', scope: 'preset' }) }, 'Restore…')),
    t ? h('div', { class: 'progress' }, h('i', { style: 'width:' + (100 * t.done / t.total) + '%' })) : null,
    more.length ? h('p', { class: 'note', 'data-act': 'more-backups' }, more.length + (more.length === 1 ? ' more backup' : ' more backups') + ' on ' + LINK_NAME + ', the latest from ' + fmtWhen(more[0].when) + '.') : null,
    S.message ? h('p', { class: 'note' }, S.message) : null);
}
function viewSetup() {
  const inp = S.patch.inputs, c = CAT.inputs, t = S.task;
  const opts = (list, current) => list.map(o => ({ value: o.value, label: o.label + (o.placeholder ? ' · placeholder' : ''), disabled: !!o.placeholder && o.value !== current }));
  const src = [...c.source];
  if (!src.some(o => o.value === inp.input1.value)) src.push({ value: inp.input1.value, label: inp.input1.label, placeholder: true });
  // Versions of the major components (tools/version.sh, bridge/versions.py). In the phone app the bridge's numbers are
  // only shown while it is connected; in a browser everything comes from the bridge that serves this page.
  const there = !NATIVE || live || (bridgeUp && link === 'connected'), known = v => v == null || v === '' ? 'unknown' : String(v);
  const line = (label, value, dim) => h('p', dim ? { class: 'note' } : {}, label + ' ', dim ? value : h('b', {}, value));
  const major = v => String(v == null ? '' : v).split('.')[0];
  const clash = NATIVE && live && major(S.protocol) !== major(PROTOCOL);      // a different minor number is fine
  return [h('div', { class: 'page' },
    h('div', { class: 'card about', 'data-act': 'about' }, h('h2', {}, 'Versions'),
      line('App', known(NATIVE ? APP_VERSION : S.ui_version)),
      there ? line('Bridge', known(S.bridge_version)) : line('Bridge', 'not connected', true),
      line('Protocol', PROTOCOL),
      clash ? h('p', { class: 'note warn' }, 'The bridge speaks protocol ' + known(S.protocol) + ', this app ' + PROTOCOL + '. Update the older of the two, or some things will not work.') : null),
    h('div', { class: 'card' }, h('h2', {}, 'Inputs (this preset)'), h('div', { class: 'fields' },
      field('Input 1 source', selectBox(opts(src, inp.input1.value), inp.input1.value, v => cmd({ op: 'sys', id: 0x36, value: +v }))),
      field('Input 2 source', selectBox(opts([...c.source2_extra, ...c.source], inp.input2.value), inp.input2.value, v => cmd({ op: 'sys', id: 0x37, value: +v }))),
      field('Guitar in-Z', selectBox(c.guitar_in_z, inp.guitar_in_z.value, v => cmd({ op: 'sys', id: 0x55, value: +v })))),
      h('p', { class: 'note' }, 'Guitar is the supported source for now; Mic, Aux and Variax are placeholders.')),
    backupCard(),
    h('div', { class: 'card' }, h('h2', {}, 'Device'),
      h('p', { 'data-act': 'pod-state' }, S.mode === 'demo' ? 'Demo mode: a simulated POD HD500 loaded with the preset backup. Nothing is sent to hardware.'
        : !live ? 'The POD HD500 is not reachable right now.' : 'The bridge is connected to the POD HD500 over USB.'),
      h('button', { class: 'btn', 'data-act': 'refresh', onclick: () => cmd({ op: 'refresh' }) }, 'Re-read current preset from the POD')),
    NATIVE ? bluetoothCard() : null,
    h('div', { class: 'card', 'data-act': 'open-source' }, h('h2', {}, 'Open source'),
      h('p', {}, 'This app, its bridge and the description of the POD HD500 protocol are open source under the MIT licence.'),
      h('p', { class: 'note' }, 'Source: github.com/roeybenhayun/podhd-remote. It is an independent project, not a Line 6 product.')),
    credits())];
}
function credits() {
  const im = Object.values(Gear.photos().images);
  if (!im.length) return null;
  // The list is long (one line per photo), so it stays folded until the header row is pressed.
  const open = !!ui.creditsOpen;
  return h('div', { class: 'card credits' + (open ? ' open' : '') },
    h('button', { class: 'fold', 'data-act': 'credits', 'aria-expanded': String(open), onclick: () => { ui.creditsOpen = !open; render(); } },
      h('h2', {}, 'Photo credits'), h('span', { class: 'count' }, im.length + (im.length === 1 ? ' photo' : ' photos')), h('span', { class: 'chev' }, open ? 'Hide' : 'Show')),
    h('p', { class: 'note' }, 'Photos show the original gear a model is based on. Product names and trademarks belong to their owners and are used only to identify the gear; no affiliation or endorsement.'),
    open ? h('ul', {}, im.map(i => h('li', {}, h('b', {}, i.product), ' — ', i.free === false ? 'photo from ' + (i.artist || 'the web') + ', © its owner, private use only'
      : [i.artist || 'unknown author', ', ', i.license || ''], i.changed ? ' (' + i.changed + ')' : '', h('small', {}, i.page || '')))) : null);
}

/* ---------- render ---------- */
function renderTop() {
  $('#slot').textContent = slotLabel(S.preset);
  $('#pname').textContent = S.patch.name || '(unnamed)';
  const bar = $('#editbar'), top = document.querySelector('.top'), inTop = document.documentElement.dataset.form === 'tablet';
  if (inTop !== (bar.parentNode === top)) { if (inTop) top.insertBefore(bar, $('#status')); else top.after(bar); }
  bar.hidden = !(live && (!NATIVE || link === 'connected'));       // always there while the bridge listens; lit when there is something to save
  bar.classList.toggle('dirty', !!S.dirty);
  $('#edit-text').textContent = S.dirty ? 'Unsaved changes' : 'No changes';
  $('#save-btn').disabled = $('#revert-btn').disabled = !S.dirty;
  $('#edited').hidden = !S.dirty || !bar.hidden;
  $('#bpm-text').textContent = S.patch.tempo_bpm.toFixed(Math.abs(S.patch.tempo_bpm - Math.round(S.patch.tempo_bpm)) < 0.05 ? 0 : 1);
  document.querySelector('.beat').style.animationDuration = (60 / S.patch.tempo_bpm).toFixed(3) + 's';
  for (const b of document.querySelectorAll('#tabs button')) b.classList.toggle('active', b.dataset.view === ui.view);
  document.querySelector('.app').dataset.view = ui.view;
  if (S.error) toast(S.error, true);
  const stamp = S.message + '#' + (S.message_n || 0);
  if (S.message && live && stamp !== lastMessage) { if (lastMessage !== null) toast(S.message); }
  if (live) lastMessage = stamp;
}
function render() {
  if (!S || !CAT) return;
  renderTop();
  if (ui.busy) { ui.pending = true; return; }
  const content = $('#content'), chain = $('.chain-wrap', content), stage = $('.stage-scroll', content);
  const keepX = chain ? chain.scrollLeft : 0, keepY = stage && ui.shownSel === ui.sel ? stage.scrollTop : 0, pageY = content.scrollTop;
  const views = { tone: viewTone, presets: viewPresets, controllers: viewControllers, setup: viewSetup };
  content.className = 'view-' + ui.view;
  content.replaceChildren(...(views[ui.view] || viewTone)());
  content.scrollTop = ui.view === 'tone' ? 0 : pageY;
  const c2 = $('.chain-wrap', content);
  if (c2) {
    c2.scrollLeft = keepX;
    const selEl = $('.citem.sel', c2);
    if (selEl && ui.shownSel !== ui.sel) c2.scrollLeft = Math.max(0, selEl.getBoundingClientRect().left - c2.getBoundingClientRect().left + c2.scrollLeft - (c2.clientWidth - selEl.offsetWidth) / 2);
    $('.stage-scroll', content).scrollTop = keepY;
    ui.shownSel = ui.sel;
  }
  renderSheet();
}
function readHash() {
  const [view, sel, sheet] = location.hash.replace('#', '').split('/');
  if (['tone', 'presets', 'controllers', 'setup'].includes(view)) ui.view = view;
  if (sel) ui.sel = sel;
  if (sheet && SHEETS[sheet]) {               // deep link to a sheet (used for screenshots): #tone/fx7/picker
    const n = sel && sel.startsWith('fx') ? +sel.slice(2) : 1, amp = sel === 'amp_b' ? 1 : 0;
    ui.sheet = { kind: sheet, fx: n, amp, cat: null, pre: false };
  }
}

/* ---------- static controls ---------- */
$('#tabs').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { ui.view = b.dataset.view; ui.sheet = null; location.hash = ui.view; render(); } });
$('#prev').onclick = () => S && cmd({ op: 'select', preset: (S.preset + 63) % 64 });
$('#next').onclick = () => S && cmd({ op: 'select', preset: (S.preset + 1) % 64 });
$('#preset-title').onclick = () => { ui.view = ui.view === 'presets' ? 'tone' : 'presets'; ui.setlistView = null; location.hash = ui.view; render(); };
$('#tempo-pill').onclick = () => S && openSheet({ kind: 'tempo' });
$('#more').onclick = () => S && openSheet({ kind: 'more' });
$('#save-btn').onclick = () => S && openSheet({ kind: 'save' });
$('#revert-btn').onclick = () => S && openSheet({ kind: 'revert' });
window.addEventListener('resize', () => { if (S && CAT) renderTop(); });
window.addEventListener('hashchange', () => { readHash(); render(); });
window.addEventListener('keydown', e => { if (e.key === 'Escape' && ui.sheet) closeSheet(); });

const loadJson = name => NATIVE && NATIVE.asset ? Promise.resolve(NATIVE.asset(name)).then(t => JSON.parse(t)) : fetch(name).then(r => r.json());
Promise.all([loadJson('catalog.json'), loadJson('gearimg.json').catch(() => null)]).then(([c, photos]) => {
  CAT = c; Gear.setPhotos(photos);
  for (const cat of c.fx_categories) cat.models.forEach((m, i) => { FX.set(m.id, m); FXCAT.set(m.id, cat); FXIDX.set(m.id, i); });
  readHash(); connect();
  if (NATIVE) showSnapshot();
});
