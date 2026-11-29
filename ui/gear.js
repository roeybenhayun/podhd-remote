/* Shared DOM helpers and the artwork.
 * Every pedal, amp head, cabinet and knob is drawn here from CSS and inline SVG (no bitmaps),
 * sized in em so the same element serves as a large interactive stage piece or, zoomed down,
 * as a thumbnail in the signal chain. The look of each model is derived from its category,
 * its place in the model list and its name. All artwork is original to this project.
 */
'use strict';

const $ = (sel, root = document) => root.querySelector(sel);
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style') el.style.cssText = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value' || k === 'selected' || k === 'disabled' || k === 'checked') el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(3)) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
}

const Gear = (() => {
  /* ---------- knobs ---------- */
  const KNOBS = {
    black: { cap: ['#55595f', '#16171a'], skirt: ['#2c2e33', '#0b0c0e'], ptr: '#f6f6f6' },
    cream: { cap: ['#fff7e2', '#b5a57d'], skirt: ['#3b342a', '#15110d'], ptr: '#2b2218' },
    silver: { cap: ['#f6f8fa', '#868d96'], skirt: ['#3b3e44', '#111215'], ptr: '#17181a' },
    gold: { cap: ['#f6dd93', '#93701f'], skirt: ['#2c2516', '#0f0c06'], ptr: '#221a08' },
  };
  document.body.insertAdjacentHTML('afterbegin', '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>' +
    Object.entries(KNOBS).map(([k, s]) =>
      `<linearGradient id="kn-${k}-c" x1="0.2" y1="0" x2="0.8" y2="1"><stop offset="0" stop-color="${s.cap[0]}"/><stop offset="1" stop-color="${s.cap[1]}"/></linearGradient>` +
      `<radialGradient id="kn-${k}-s" cx="0.4" cy="0.3" r="0.9"><stop offset="0" stop-color="${s.skirt[0]}"/><stop offset="1" stop-color="${s.skirt[1]}"/></radialGradient>`).join('') +
    '</defs></svg>');
  const angle = v => -135 + 270 * Math.max(0, Math.min(1, v));
  let TICKS = '';
  for (let i = 0; i <= 10; i++) {
    const r = (-135 + 27 * i) * Math.PI / 180, s = Math.sin(r), c = Math.cos(r);
    TICKS += `<line x1="${(50 + 42 * s).toFixed(1)}" y1="${(50 - 42 * c).toFixed(1)}" x2="${(50 + 47.5 * s).toFixed(1)}" y2="${(50 - 47.5 * c).toFixed(1)}"/>`;
  }
  function knobSVG(style, value, ticks) {
    const k = KNOBS[style] ? style : 'black';
    return `<svg viewBox="0 0 100 100" aria-hidden="true">` +
      (ticks ? `<g stroke="currentColor" stroke-width="2.4" stroke-linecap="round" opacity=".55">${TICKS}</g>` : '') +
      `<circle cx="50" cy="54" r="36" fill="#000" opacity=".4"/><circle cx="50" cy="50" r="36" fill="url(#kn-${k}-s)"/>` +
      `<g class="rot" transform="rotate(${angle(value).toFixed(1)} 50 50)"><circle cx="50" cy="50" r="28.5" fill="url(#kn-${k}-c)"/>` +
      `<circle cx="50" cy="50" r="28.5" fill="none" stroke="#000" stroke-opacity=".4"/><rect x="47.4" y="22.5" width="5.2" height="17" rx="2.6" fill="${KNOBS[k].ptr}"/></g></svg>`;
  }
  /* o: value 0..1, label, text(v) -> readout, style, mini, tag, onInput(v), onStart(), onEnd(), onLabel() */
  function knob(o) {
    const el = h('div', { class: 'knob' + (o.mini ? ' mini' : ''), 'data-param': o.label });
    const dial = h('div', { class: 'knob-dial' });
    dial.innerHTML = knobSVG(o.style, o.value, !o.mini);
    el.append(dial);
    if (o.mini) return el;
    const label = h(o.onLabel ? 'button' : 'div', { class: 'knob-label', onclick: o.onLabel || null }, o.label, o.tag ? h('span', { class: 'knob-tag' }, o.tag) : null);
    const readout = h('div', { class: 'knob-value' });
    el.append(label, readout);
    el.setAttribute('role', 'slider'); el.setAttribute('tabindex', '0'); el.setAttribute('aria-label', o.label);
    const rot = $('.rot', el);
    let v = o.value;
    const show = () => { rot.setAttribute('transform', `rotate(${angle(v).toFixed(1)} 50 50)`); readout.textContent = o.text(v); el.setAttribute('aria-valuetext', readout.textContent); };
    const set = nv => { v = Math.max(0, Math.min(1, nv)); show(); o.onInput(v); };
    show();
    dial.addEventListener('pointerdown', e => {
      e.preventDefault();
      dial.setPointerCapture(e.pointerId);
      const x0 = e.clientX, y0 = e.clientY, v0 = v;
      el.classList.add('turning');
      if (o.onStart) o.onStart();
      const move = ev => set(v0 + ((y0 - ev.clientY) + (ev.clientX - x0)) / 230);
      const up = () => {
        dial.removeEventListener('pointermove', move); dial.removeEventListener('pointerup', up); dial.removeEventListener('pointercancel', up);
        el.classList.remove('turning');
        if (o.onEnd) o.onEnd();
      };
      dial.addEventListener('pointermove', move); dial.addEventListener('pointerup', up); dial.addEventListener('pointercancel', up);
    });
    el.addEventListener('keydown', e => {
      const d = { ArrowUp: .01, ArrowRight: .01, ArrowDown: -.01, ArrowLeft: -.01, PageUp: .1, PageDown: -.1 }[e.key];
      if (d) { e.preventDefault(); set(v + d); }
    });
    el._set = nv => { if (o.onStart) o.onStart(); set(nv); if (o.onEnd) o.onEnd(); };      // programmatic turn (tests, accessibility tools)
    return el;
  }

  /* ---------- photos of the real gear a model is based on (gearimg.json; optional) ---------- */
  let PHOTOS = { models: {}, images: {} };
  const setPhotos = p => { PHOTOS = p && p.models && p.images ? p : { models: {}, images: {} }; };
  const photoOf = name => PHOTOS.images[PHOTOS.models[name]] || null;
  const photoKey = name => (photoOf(name) && PHOTOS.models[name]) || null;
  const photoImg = p => h('img', { src: 'gear/' + p.f, alt: '', draggable: 'false', decoding: 'sync', width: p.w, height: p.h });
  const photoCls = p => (p.cut ? ' cut' : ' card') + (p.w > p.h * 1.25 ? ' land' : '') + (p.w > p.h * 2.4 ? ' thin' : '');
  const basedOn = p => h('div', { class: 'based-on' }, 'based on ', h('b', {}, p.product));

  /* ---------- pedals ---------- */
  // [enclosure colour, ink colour, knob style]; a model takes the entry at its position in its category
  const PALETTE = {
    dynamics: [['#2b2d31', '#e8e8e8', 'silver'], ['#3a3d43', '#ffd166', 'black'], ['#e7c84f', '#1d1a10', 'black'], ['#c5362e', '#fff3e6', 'cream'], ['#2d67c7', '#f1f6ff', 'cream'],
      ['#4d8fe0', '#0d1b33', 'black'], ['#8f949c', '#101113', 'black'], ['#d7d1bd', '#3a1512', 'black'], ['#e9e2cd', '#18191b', 'gold']],
    distortion: [['#d8912f', '#1c1306', 'black'], ['#3e9a55', '#f2fff3', 'cream'], ['#e3c53c', '#1b1a0e', 'black'], ['#e06c2d', '#fffaf2', 'black'], ['#1c1c1f', '#ff6a3d', 'silver'],
      ['#7d3fa3', '#fbf2ff', 'cream'], ['#b12c2c', '#fff', 'black'], ['#c9cdd3', '#a51d19', 'black'], ['#5b3c22', '#f3dcae', 'cream'], ['#22252a', '#d7dbe0', 'silver'],
      ['#3c6fb5', '#fff', 'silver'], ['#8a1f1f', '#f4e6c4', 'gold'], ['#2f3338', '#a5ec76', 'black'], ['#d14c8b', '#fff', 'black'], ['#6f747c', '#fbe36a', 'black']],
    modulation: [['#2a4f8f', '#eaf2ff', 'cream'], ['#5a3f9e', '#f3edff', 'silver'], ['#1f7f86', '#eaffff', 'black'], ['#8fb7e8', '#0e1e36', 'black'], ['#e8862e', '#1a0f04', 'black'],
      ['#3b3f8f', '#ffd9a0', 'gold'], ['#2c2f36', '#7fc8ff', 'silver'], ['#b9c7d6', '#1b2a3a', 'black'], ['#6c2f6e', '#ffe9ff', 'cream'], ['#156a52', '#e6fff6', 'cream'], ['#4a79c9', '#fff', 'black']],
    filter: [['#6b3fa0', '#f7efff', 'silver'], ['#c9cdd3', '#32135a', 'black'], ['#2b2d31', '#c79bff', 'silver'], ['#8b5fd1', '#fff', 'black'], ['#3b7f7a', '#eafffb', 'cream'],
      ['#e6d7ff', '#2a1247', 'black'], ['#4a2a6e', '#ffd166', 'gold'], ['#7a7f88', '#f2e9ff', 'black']],
    pitch: [['#d6558f', '#fff', 'black'], ['#f1f1f1', '#b0245f', 'black'], ['#2b2d31', '#ff8fc0', 'silver']],
    eq: [['#8d949c', '#101113', 'black'], ['#2f3338', '#b9c2ff', 'silver'], ['#c9ccd1', '#1a2a5a', 'black'], ['#5a63c9', '#fff', 'cream'], ['#3a3d43', '#e8e8e8', 'silver'], ['#6b4a32', '#f6e2bd', 'cream']],
    delay: [['#2f8f4e', '#effff2', 'cream'], ['#1f2a22', '#7df0a0', 'silver'], ['#c9d8c5', '#12301a', 'black'], ['#3aa37a', '#06150e', 'black'], ['#2b2d31', '#e8e8e8', 'silver'],
      ['#6f8f3a', '#fbffe8', 'cream'], ['#8c6a3a', '#fff2d9', 'cream'], ['#d9c9a3', '#3a2a12', 'black'], ['#4f7f6a', '#fff', 'gold'], ['#16382a', '#ffd166', 'gold']],
    reverb: [['#1f8a88', '#eaffff', 'cream'], ['#bcd7d9', '#0f3134', 'black'], ['#2b3a44', '#8fe6e2', 'silver'], ['#3f6e8f', '#f1f9ff', 'cream'], ['#e9e2cd', '#145a58', 'black'],
      ['#155a63', '#ffd9a0', 'gold'], ['#6a7f86', '#fff', 'black'], ['#12303a', '#d7f6ff', 'silver']],
    volume: [['#1c1d20', '#e3e3e3', 'silver'], ['#3a3d43', '#e3e3e3', 'black']],
    wah: [['#17181a', '#e6e6e6', 'silver'], ['#2a1f14', '#f3dcae', 'cream'], ['#3a1414', '#ffd9d0', 'black'], ['#5a2f8a', '#f3e6ff', 'silver'], ['#1f2a44', '#d9e6ff', 'silver'],
      ['#b9bdc3', '#111', 'black'], ['#d7dbe0', '#7a1410', 'black'], ['#20302a', '#c9f5d9', 'cream']],
    fxloop: [['#23262b', '#c9ced6', 'silver']],
  };
  const NAMED = [[/\bred\b/i, ['#c5362e', '#fff3e6', 'cream']], [/\bblue\b/i, ['#2d67c7', '#f1f6ff', 'cream']], [/screamer/i, ['#3e9a55', '#f2fff3', 'cream']], [/chrome/i, ['#c3c7cd', '#141518', 'black']]];
  function pedalLook(catKey, index, name) {
    for (const [re, look] of NAMED) if (re.test(name || '')) return look;
    const p = PALETTE[catKey] || PALETTE.fxloop;
    return p[(index || 0) % p.length];
  }
  /* o: name, kind, catKey, index, enabled, mini, controls[], menus[], onStomp */
  function pedal(o) {
    const [body, ink] = pedalLook(o.catKey, o.index, o.name), rocker = o.catKey === 'wah' || o.catKey === 'volume';
    const press = o.mini ? 'span' : 'button', ph = photoOf(o.name);
    if (ph && o.mini) return h('span', { class: 'pedal mini photo' + photoCls(ph) }, photoImg(ph));
    if (ph) {
      return h('div', { class: `pedal photo pc-${o.catKey}${o.enabled ? ' on' : ''}` },
        h('button', { class: 'hero' + photoCls(ph), 'data-act': 'toggle', 'aria-label': 'On / off', onclick: o.onStomp || null }, photoImg(ph), h('span', { class: 'hero-state' }, h('span', { class: 'led' }), o.enabled ? 'ON' : 'OFF')),
        h('div', { class: 'pedal-plate' }, h('div', { class: 'pedal-name' }, o.name), basedOn(ph)),
        o.controls.length ? h('div', { class: 'pedal-knobs' }, o.controls) : null,
        o.menus && o.menus.length ? h('div', { class: 'pedal-menus' }, o.menus) : null);
    }
    return h('div', { class: `pedal pc-${o.catKey} ${rocker ? 'rocker' : 'stomp-box'} n${Math.min(o.controls.length, 6)}${o.mini ? ' mini' : ''}${o.enabled ? ' on' : ''}`, style: `--body:${body};--ink:${ink}` },
      h('div', { class: 'pedal-knobs' }, o.controls),
      o.menus && o.menus.length ? h('div', { class: 'pedal-menus' }, o.menus) : null,
      h('div', { class: 'pedal-plate' }, h('div', { class: 'pedal-name' }, o.name), h('div', { class: 'pedal-kind' }, o.kind)),
      rocker
        ? h(press, { class: 'treadle', 'data-act': 'toggle', 'aria-label': 'On / off', onclick: o.onStomp || null }, h('span', { class: 'led' }))
        : h('div', { class: 'pedal-foot' }, h('span', { class: 'led' }), h(press, { class: 'stomp', 'data-act': 'toggle', 'aria-label': 'On / off', onclick: o.onStomp || null })));
  }

  /* ---------- amps and cabinets ---------- */
  // tolex, grille, grille pattern, panel, ink, knob style, trim
  const L = (tolex, grille, gp, panel, ink, knob, trim) => ({ tolex, grille, gp, panel, ink, knob, trim });
  const FAMILIES = [
    [/tweed|champ/i, L('#c59a52', '#5b3a20', 'weave', '#d7dade', '#17181a', 'black', '#8a6a34')],
    [/blackface|black panel/i, L('#1a1a1d', '#aab1b7', 'sparkle', '#101113', '#f1f1f1', 'black', '#d7dade')],
    [/super o|gibtone/i, L('#6a4830', '#cdbb93', 'weave', '#dccba3', '#3a2412', 'cream', '#3a2412')],
    [/hiway/i, L('#17181a', '#6d7379', 'mesh', '#d9dcdf', '#111', 'black', '#f1f1f1')],
    [/divide|celest/i, L('#2f6f72', '#e3d7b8', 'weave', '#f1ead6', '#1d3a3c', 'cream', '#f1ead6')],
    [/phd/i, L('#141517', '#b89a66', 'weave', '#1b1c1f', '#ecd9b0', 'cream', '#b89a66')],
    [/fawn/i, L('#b9a383', '#6d4a28', 'diamond', '#7b2d26', '#f6e9cf', 'cream', '#e9dcc0')],
    [/class a|blue bell|silver bell/i, L('#161618', '#6d4a28', 'diamond', '#3a3c40', '#f0e4c8', 'cream', '#d9c48f')],
    [/brit|plexi|park|greenback|blackback|t-75|2204/i, L('#131315', '#2a2a2c', 'weave', '#c8a44c', '#17120a', 'gold', '#f4f1e8')],
    [/bomber|uber/i, L('#101012', '#1d1d20', 'mesh', '#17181a', '#f2f2f2', 'silver', '#c9ccd1')],
    [/tread/i, L('#141416', '#9aa0a7', 'plate', '#0f1011', '#f2f2f2', 'black', '#c9ccd1')],
    [/angel/i, L('#0f0f11', '#3a3c40', 'bars', '#0c0c0e', '#f2f2f2', 'silver', '#b3141a')],
    [/solo-100/i, L('#141416', '#26272a', 'mesh', '#cfd3d8', '#111', 'black', '#cfd3d8')],
    [/line 6|insane|purge|aggro|smash|octone|big bottom|xxl|doom|epic|elektrik/i, L('#15171b', '#24272d', 'mesh', '#22252b', '#f2f2f2', 'silver', '#c0392b')],
    [/flip top/i, L('#2b3d52', '#aebccb', 'sparkle', '#d9dee4', '#16202c', 'black', '#e9edf2')],
    [/svt|sv beast|cougar|rhino/i, L('#141416', '#9ea5ad', 'sparkle', '#bfc4ca', '#111', 'black', '#e3e6ea')],
    [/jazz rivet/i, L('#1b1b1d', '#22242a', 'mesh', '#bfc4ca', '#111', 'silver', '#8d949c')],
    [/panama/i, L('#131315', '#2c2d30', 'bars', '#17181a', '#f2f2f2', 'silver', '#d7dade')],
    [/mandarin/i, L('#df7a1f', '#b99a66', 'weave', '#f4f1e8', '#17181a', 'black', '#17181a')],
    [/mahadeva/i, L('#3a1f4a', '#c9b98f', 'weave', '#17181a', '#f0e4c8', 'cream', '#c9b98f')],
    [/acoustic/i, L('#a8793f', '#3a2c1c', 'mesh', '#2a2118', '#f6e9cf', 'cream', '#e9dcc0')],
  ];
  const DEFAULT_LOOK = L('#18191c', '#8d949c', 'sparkle', '#1d1f23', '#f1f1f1', 'silver', '#c9ccd1');
  function ampLook(name) {
    for (const [re, look] of FAMILIES) if (re.test(name || '')) return look;
    return DEFAULT_LOOK;
  }
  const lookStyle = k => `--tolex:${k.tolex};--grille:${k.grille};--panel:${k.panel};--ink:${k.ink};--trim:${k.trim}`;
  /* o: name, enabled, mini, controls[], onPower */
  function ampHead(o) {
    const look = ampLook(o.name), pre = / Pre$/.test(o.name), press = o.mini ? 'span' : 'button', ph = photoOf(o.name);
    if (ph && o.mini) return h('span', { class: 'amp mini photo' + photoCls(ph) }, photoImg(ph));
    if (ph) {
      return h('div', { class: `amp photo${o.enabled ? ' on' : ''}${pre ? ' pre' : ''}` },
        h('div', { class: 'hero' + photoCls(ph) }, photoImg(ph)),
        h('div', { class: 'amp-plate' }, h('div', { class: 'amp-logo' }, o.name.replace(/ Pre$/, '')), pre ? h('div', { class: 'amp-badge' }, 'PREAMP') : null, basedOn(ph)),
        h('div', { class: 'amp-panel' },
          h('button', { class: 'power', 'data-act': 'toggle', 'aria-label': 'On / off', onclick: o.onPower || null }, h('span', { class: 'led' }), h('span', { class: 'toggle' })),
          o.controls));
    }
    return h('div', { class: `amp gp-${look.gp}${o.mini ? ' mini' : ''}${o.enabled ? ' on' : ''}${pre ? ' pre' : ''}`, style: lookStyle(look) },
      h('div', { class: 'amp-handle' }),
      h('div', { class: 'amp-box' },
        h('div', { class: 'amp-grille' }, h('div', { class: 'amp-logo' }, o.name.replace(/ Pre$/, '')), pre ? h('div', { class: 'amp-badge' }, 'PREAMP') : null),
        h('div', { class: 'amp-panel' },
          h(press, { class: 'power', 'data-act': 'toggle', 'aria-label': 'On / off', onclick: o.onPower || null }, h('span', { class: 'led' }), h('span', { class: 'toggle' })),
          o.controls)));
  }
  function speakers(name) {
    const m = /^(\d)x\(?(\d+)/.exec(name || '') || /^(\d)(\d\d)\b/.exec(name || '');
    return m ? +m[1] : 1;
  }
  /* o: name, tag, mini, onclick */
  function cab(o) {
    const look = ampLook(o.name), n = speakers(o.name), cols = n === 1 ? 1 : 2, rows = Math.ceil(n / cols), ph = photoOf(o.name);
    if (ph && !o.mini) {          // o.combo: the amp above already shows this very photo (a combo amp) - only the label is repeated
      return h('button', { class: 'cab photo' + (o.combo ? ' combo' : ''), 'data-act': 'cab', onclick: o.onclick || null },
        o.combo ? null : h('span', { class: 'hero' + photoCls(ph) }, photoImg(ph)),
        o.tag ? h('span', { class: 'cab-tag' }, o.tag) : null);
    }
    return h(o.mini ? 'span' : 'button', { class: `cab gp-${look.gp} rows${Math.min(rows, 4)}${o.mini ? ' mini' : ''}`, style: lookStyle(look) + `;--sc:${cols}`, 'data-act': 'cab', onclick: o.onclick || null },
      h('span', { class: 'cab-grille' }, Array.from({ length: n }, () => h('span', { class: 'spk' }))),
      o.tag ? h('span', { class: 'cab-tag' }, o.tag) : null);
  }
  const rack = (title, controls, cls) => h('div', { class: 'rack ' + (cls || '') }, h('div', { class: 'rack-title' }, title), h('div', { class: 'rack-knobs' }, controls));

  return { knob, pedal, pedalLook, ampHead, ampLook, cab, rack, setPhotos, photoOf, photoKey, photos: () => PHOTOS };
})();
