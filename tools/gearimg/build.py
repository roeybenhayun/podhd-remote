#!/usr/bin/env python
"""Turn the chosen Commons photos (picks.json) into the images the UI uses.

  .venv/bin/python -I tools/gearimg/build.py CACHEDIR [key ...]

picks.json:  key -> {"title": "File:… on Commons", "mode": "grab" | "white" | "rect",
                     "crop": [x0, y0, x1, y1] (fractions, optional), "rot": degrees (optional)}
  grab   cut the object out of its surroundings (GrabCut inside the crop rectangle)
  white  the photo has a plain light background: remove what is connected to the border
  rect   keep the cropped rectangle as it is (no cut-out)

Writes ui/gear/<key>.webp, ui/gearimg.json (model -> image, credits)
and docs/ui/image-credits.md.  Originals are cached in CACHEDIR (not in the repo).
CACHEDIR/preview-NN.png shows the results on the app's background for checking by eye.

picks_private.json (same fields, plus "url", "page", "site" instead of "title") lists
manufacturer / shop product photos.  They are NOT freely licensed: the user asked for
them for an app only he uses.  `--free-only` leaves them out (do that before the app or
the repository is given to anyone else).
"""
import html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cv2, numpy as np
from originals import ORIGINALS, MODELS
from search import get, API

ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, 'ui', 'gear')
FREE = re.compile(r'^(cc0|cc[ -]by|public domain|pd\b|attribution|copyrighted free use|fal|gfdl|no restrictions)', re.I)
MAXDIM = 720


STEPS = (1280, 960, 500, 330)      # Commons' standard rendition widths; the original file itself is refused (429) for anonymous scripts


def info(title, width=None):
    p = dict(action='query', format='json', titles=title, prop='imageinfo', iiprop='url|size|mime|extmetadata', iiurlwidth=width or STEPS[0],
             iiextmetadatafilter='LicenseShortName|Artist|LicenseUrl|Credit')
    pg = list(json.loads(get(API + '?' + urllib.parse.urlencode(p)))['query']['pages'].values())[0]
    ii = pg['imageinfo'][0]; em = ii.get('extmetadata', {})
    if width is None and ii['width'] <= STEPS[0]:          # ask for a real rendition, one step below the original's width
        smaller = [w for w in STEPS if w < ii['width']]
        if smaller: return info(title, smaller[0])
    text = lambda k: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', em.get(k, {}).get('value', '')))).strip()
    return dict(title=pg['title'], url=ii.get('thumburl') or ii['url'], page=ii['descriptionurl'], license=text('LicenseShortName'),
                license_url=text('LicenseUrl'), artist=text('Artist') or text('Credit'))


def cut_white(im, tol=16):
    """Alpha = everything not connected to the border through near-background colour."""
    h, w = im.shape[:2]
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.int16)
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    bg = np.median(border, axis=0)
    d = np.sqrt(((lab - bg) ** 2).sum(axis=2))
    near = (d < tol).astype(np.uint8)
    n, lbl = cv2.connectedComponents(near, connectivity=4)
    edge = set(np.unique(np.concatenate([lbl[0], lbl[-1], lbl[:, 0], lbl[:, -1]]))) - {0}
    back = np.isin(lbl, list(edge)) & (near > 0)
    return np.where(back, 0, 255).astype(np.uint8)


def cut_grab(im, rect=None):
    h, w = im.shape[:2]
    small = im; sc = 1.0
    if max(h, w) > 700:
        sc = 700 / max(h, w); small = cv2.resize(im, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    m = np.zeros((sh, sw), np.uint8)
    pad = max(2, int(min(sh, sw) * .015))
    r = (pad, pad, sw - 2 * pad, sh - 2 * pad)
    cv2.grabCut(small, m, r, np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64), 6, cv2.GC_INIT_WITH_RECT)
    a = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    return cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR)


def tidy(a):
    """Largest blob only, holes filled, soft edge."""
    a = (a > 127).astype(np.uint8)
    k = max(3, int(min(a.shape) * .006) | 1)
    a = cv2.morphologyEx(a, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(a, connectivity=8)
    if n > 1:
        big = st[1:, cv2.CC_STAT_AREA]; keep = [i + 1 for i, v in enumerate(big) if v >= big.max() * .04]
        a = np.isin(lbl, keep).astype(np.uint8)
    inv = 1 - a; n, lbl = cv2.connectedComponents(inv, connectivity=4)
    edge = set(np.unique(np.concatenate([lbl[0], lbl[-1], lbl[:, 0], lbl[:, -1]])))
    holes = (inv > 0) & ~np.isin(lbl, list(edge))
    a[holes] = 1
    a = cv2.erode(a * 255, np.ones((3, 3), np.uint8))
    return cv2.GaussianBlur(a, (0, 0), 1.1)


PRIVATE = 'not free - (c) its owner, private use only'


def read_image(path):
    """(BGR image, the file's own alpha or None). Transparent areas become white in the BGR image."""
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if im is None: return None, None
    if im.dtype != np.uint8: im = (im / 257).astype(np.uint8)
    if im.ndim == 2: im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    own = None
    if im.shape[2] == 4:
        own = np.ascontiguousarray(im[:, :, 3])
        a = im[:, :, 3:4].astype(np.float32) / 255
        im = (im[:, :, :3] * a + 255 * (1 - a)).astype(np.uint8)
    return np.ascontiguousarray(im), own


def process(key, pick, cache):
    private = 'url' in pick
    if private:
        meta = dict(title=pick.get('site', ''), url=pick['url'], page=pick.get('page', pick['url']), license=PRIVATE, license_url='',
                    artist=pick.get('site', ''), fetched=pick['url'])
        ext = os.path.splitext(urllib.parse.urlparse(pick['url']).path)[1].lower()
        have = [f for f in sorted(os.listdir(cache)) if f.startswith(key + '-priv.') and os.path.getsize(os.path.join(cache, f))]
        src = os.path.join(cache, have[0] if have else key + '-priv' + (ext if ext in ('.jpg', '.jpeg', '.png', '.webp', '.gif') else '.img'))
        if not have:
            req = urllib.request.Request(pick['url'], headers={'User-Agent': 'Mozilla/5.0'})
            open(src, 'wb').write(urllib.request.urlopen(req, timeout=40).read())
    else:
        meta_f = os.path.join(cache, key + '.json')
        meta = json.load(open(meta_f)) if os.path.exists(meta_f) else None
        if not meta or meta['title'] != pick['title']:
            meta = info(pick['title']); json.dump(meta, open(meta_f, 'w'))
        if not FREE.search(meta['license']):
            print('  %s: licence %r is not on the free list - skipped' % (key, meta['license'])); return None
        src = os.path.join(cache, key + '-src' + os.path.splitext(urllib.parse.urlparse(meta['url']).path)[1].lower())
        if not os.path.exists(src) or not os.path.getsize(src) or meta.get('fetched') != meta['url']:
            data = get(meta['url'], gap=3)
            open(src, 'wb').write(data); meta['fetched'] = meta['url']; json.dump(meta, open(meta_f, 'w'))
    im, own = read_image(src)
    if im is None: print('  %s: cannot read %s' % (key, src)); return None
    if pick.get('rot'):
        k = int(pick['rot'] // 90) % 4
        im = np.ascontiguousarray(np.rot90(im, k=k)); own = None if own is None else np.ascontiguousarray(np.rot90(own, k=k))
    h, w = im.shape[:2]
    x0, y0, x1, y1 = pick.get('crop') or [0, 0, 1, 1]
    im = im[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    if own is not None: own = own[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    mode = pick.get('mode', 'grab'); changed = ['cropped'] if pick.get('crop') else []
    if mode == 'rect':
        out = im; cut = False
    else:
        if mode == 'alpha' and own is None: print('  %s: mode alpha but the file has no transparency' % key); return None
        a = own if mode == 'alpha' else tidy(cut_white(im, pick.get('tol', 16)) if mode == 'white' else cut_grab(im))   # alpha: the file's own transparency
        ys, xs = np.where(a > 8)
        if not len(ys): print('  %s: nothing left after cut-out' % key); return None
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        out = np.dstack([im, a])[y0:y1, x0:x1]; cut = True; changed.append('background removed' if mode != 'alpha' else 'trimmed')
    sc = min(1, MAXDIM / max(out.shape[:2]))
    if sc < 1: out = cv2.resize(out, (round(out.shape[1] * sc), round(out.shape[0] * sc)), interpolation=cv2.INTER_AREA)
    os.makedirs(OUT, exist_ok=True)
    cv2.imwrite(os.path.join(OUT, key + '.webp'), out, [cv2.IMWRITE_WEBP_QUALITY, 86])
    return dict(f=key + '.webp', w=out.shape[1], h=out.shape[0], cut=cut, product=ORIGINALS[key][0], artist=meta['artist'][:90], license=meta['license'],
                license_url=meta['license_url'], page=meta['page'], title=meta['title'], changed=', '.join(changed + ['resized']), note=pick.get('note', ''), free=not private)


def preview(images, cache):
    keys = sorted(images); cell = 250
    for s in range(0, len(keys), 24):
        part = keys[s:s + 24]; rows = (len(part) + 5) // 6
        sheet = np.full((rows * (cell + 22), 6 * cell, 3), (14, 12, 11), np.uint8)
        for i, k in enumerate(part):
            im = cv2.imread(os.path.join(OUT, images[k]['f']), cv2.IMREAD_UNCHANGED)
            sc = min((cell - 16) / im.shape[1], (cell - 16) / im.shape[0])
            im = cv2.resize(im, (max(1, int(im.shape[1] * sc)), max(1, int(im.shape[0] * sc))), interpolation=cv2.INTER_AREA)
            y = (i // 6) * (cell + 22) + 20 + (cell - 16 - im.shape[0]) // 2; x = (i % 6) * cell + (cell - im.shape[1]) // 2
            roi = sheet[y:y + im.shape[0], x:x + im.shape[1]]
            if im.shape[2] == 4:
                al = im[:, :, 3:4].astype(np.float32) / 255
                roi[:] = (im[:, :, :3] * al + roi * (1 - al)).astype(np.uint8)
            else: roi[:] = im
            cv2.putText(sheet, k, ((i % 6) * cell + 6, (i // 6) * (cell + 22) + 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (90, 220, 255), 1, cv2.LINE_AA)
        cv2.imwrite('%s/preview-%02d.png' % (cache, s // 24), sheet)
    print('preview sheets:', (len(keys) + 23) // 24)


def main():
    args = [a for a in sys.argv[1:] if a != '--free-only']
    cache = args[0]; os.makedirs(cache, exist_ok=True)
    picks = json.load(open(os.path.join(HERE, 'picks.json')))
    priv_f = os.path.join(HERE, 'picks_private.json')
    if '--free-only' not in sys.argv and os.path.exists(priv_f):
        picks.update(json.load(open(priv_f)))                     # a private pick replaces a Commons one for the same original
    idx_f = os.path.join(ROOT, 'ui', 'gearimg.json')
    images = json.load(open(idx_f))['images'] if os.path.exists(idx_f) else {}
    images = {k: v for k, v in images.items() if k in picks}
    for key in (args[1:] or picks):
        r = process(key, picks[key], cache)
        if r: images[key] = r; print('%-20s %4dx%-4d %s  %s' % (key, r['w'], r['h'], 'cut ' if r['cut'] else 'rect', r['license']), flush=True)
        else: images.pop(key, None)
    for f in os.listdir(OUT):
        if f.endswith('.webp') and f[:-5] not in images: os.remove(os.path.join(OUT, f))
    models = {m: k for m, k in sorted(MODELS.items()) if k in images}
    json.dump(dict(models=models, images={k: images[k] for k in sorted(images)}), open(idx_f, 'w'), indent=1, ensure_ascii=False)
    with open(os.path.join(ROOT, 'docs', 'ui', 'image-credits.md'), 'w') as f:
        f.write('# Photo credits\n\nPhotos of the original gear shown in the UI (`ui/gear/`). Made by `tools/gearimg/build.py` from\n'
                '`tools/gearimg/picks.json` and `picks_private.json` - do not edit by hand.\n\n## Freely licensed (Wikimedia Commons)\n\n'
                'Used under the licences listed; each was changed as noted.\n\n'
                '| Image | Shows | Author | Licence | Changes | Source |\n|---|---|---|---|---|---|\n')
        for k in sorted(k for k in images if images[k].get('free', True)):
            i = images[k]
            f.write('| `%s` | %s | %s | %s | %s | [%s](%s) |\n' % (i['f'], i['product'] + (' - ' + i['note'] if i.get('note') else ''), i['artist'].replace('|', '/'), i['license'], i['changed'], i['title'].replace('|', '/'), i['page']))
        private = sorted(k for k in images if not images[k].get('free', True))
        if private:
            f.write('\n## Not freely licensed - private use only\n\nManufacturer and shop product photos, added at the user\'s request for an app only he uses '
                    '(journal 15). They belong to their owners.\n**Leave them out before the app or this repository is given to anyone else:** '
                    '`tools/gearimg/build.py CACHEDIR --free-only`.\n\n| Image | Shows | Taken from | Changes |\n|---|---|---|---|\n')
            for k in private:
                i = images[k]
                f.write('| `%s` | %s | [%s](%s) | %s |\n' % (i['f'], i['product'] + (' - ' + i['note'] if i.get('note') else ''), i['artist'] or 'web', i['page'], i['changed']))
    print('%d images, %d models with a photo, %d kB' % (len(images), len(models), sum(os.path.getsize(os.path.join(OUT, i['f'])) for i in images.values()) // 1024))
    preview(images, cache)


if __name__ == '__main__':
    main()
