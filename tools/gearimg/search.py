#!/usr/bin/env python
"""Look for freely licensed photos of the originals on Wikimedia Commons.

  .venv/bin/python -I tools/gearimg/search.py OUTDIR [key ...]

For every key in originals.ORIGINALS: run its search queries, keep up to 8 photos,
download 330 px previews to OUTDIR/thumbs/, write OUTDIR/candidates.json and
contact sheets OUTDIR/sheet-NN.png (one row per original, candidates numbered)
for choosing by eye.  Nothing is written into the repo.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv2, numpy as np
from originals import ORIGINALS

API = 'https://commons.wikimedia.org/w/api.php'
UA = {'User-Agent': 'gear-image-fetch/0.1 (personal project script)'}
PER, ROW_H, COLS = 7, 190, 7


_last = [0.0]


def get(url, tries=5, gap=1.2):
    """One request at a time, at least `gap` seconds apart; on 429 wait as told (Commons throttles bursts)."""
    for i in range(tries):
        time.sleep(max(0, _last[0] + gap - time.time()))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                _last[0] = time.time()
                return r.read()
        except urllib.error.HTTPError as e:
            _last[0] = time.time()
            if i == tries - 1: raise
            wait = int(e.headers.get('Retry-After') or 0) if e.code == 429 else 0
            time.sleep(min(90, max(wait, 10 * (i + 1))))
        except Exception:
            _last[0] = time.time()
            if i == tries - 1: raise
            time.sleep(5)


def search(q):
    p = dict(action='query', format='json', generator='search', gsrnamespace=6, gsrlimit=12, gsrsearch=q,
             prop='imageinfo', iiprop='url|size|mime|extmetadata', iiurlwidth=330,
             iiextmetadatafilter='LicenseShortName|Artist|LicenseUrl')
    d = json.loads(get(API + '?' + urllib.parse.urlencode(p)))
    pages = sorted(d.get('query', {}).get('pages', {}).values(), key=lambda x: x.get('index', 0))
    out = []
    for pg in pages:
        ii = (pg.get('imageinfo') or [{}])[0]
        if ii.get('mime') not in ('image/jpeg', 'image/png') or ii.get('width', 0) < 500: continue
        em = ii.get('extmetadata', {})
        out.append(dict(title=pg['title'], url=ii['url'], thumb=ii.get('thumburl'), page=ii.get('descriptionurl'),
                        w=ii['width'], h=ii['height'],
                        license=em.get('LicenseShortName', {}).get('value', ''),
                        license_url=em.get('LicenseUrl', {}).get('value', ''),
                        artist=em.get('Artist', {}).get('value', '')))
    return out


def sheets(out, cands):
    """Contact sheets, 6 originals per sheet."""
    ks = list(cands); cell = 230
    for s in range(0, len(ks), 6):
        rows = []
        for k in ks[s:s + 6]:
            row = np.full((ROW_H + 26, cell * COLS, 3), 32, np.uint8)
            cv2.putText(row, '%s  -  %s' % (k, ORIGINALS[k][0].encode('ascii', 'replace').decode()), (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (90, 220, 255), 1, cv2.LINE_AA)
            for i, c in enumerate(cands[k][:COLS]):
                im = cv2.imread(c.get('file', '')) if c.get('file') else None
                if im is None: continue
                sc = min((cell - 8) / im.shape[1], ROW_H / im.shape[0])
                im = cv2.resize(im, (max(1, int(im.shape[1] * sc)), max(1, int(im.shape[0] * sc))), interpolation=cv2.INTER_AREA)
                x = i * cell + 4; row[26:26 + im.shape[0], x:x + im.shape[1]] = im
                cv2.rectangle(row, (x, 26), (x + 22, 46), (0, 0, 0), -1)
                cv2.putText(row, str(i), (x + 5, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
            rows.append(row)
        cv2.imwrite('%s/sheet-%02d.png' % (out, s // 6), np.vstack(rows))
    print('sheets:', (len(ks) + 5) // 6)


def main():
    out = sys.argv[1]; keys = sys.argv[2:] or list(ORIGINALS)
    if keys == ['--sheets']: return sheets(out, json.load(open(out + '/candidates.json')))
    os.makedirs(out + '/thumbs', exist_ok=True)
    cj = out + '/candidates.json'
    cands = json.load(open(cj)) if os.path.exists(cj) else {}
    for k in keys:
        if cands.get(k) and not sys.argv[2:]: continue          # already found; empty ones are tried again
        got, seen = [], set()
        for q in ORIGINALS[k][1]:
            if len(got) >= PER: break
            try: res = search(q)
            except Exception as e: print('  search failed', q, e); continue
            for c in res:
                if c['title'] in seen or len(got) >= PER: continue
                seen.add(c['title']); got.append(c)
        for i, c in enumerate(got):
            f = '%s/thumbs/%s-%d.jpg' % (out, k, i)
            try:
                open(f, 'wb').write(get(c['thumb'])); c['file'] = f
            except Exception as e: print('  thumb failed', c['title'], e)
        cands[k] = got
        json.dump(cands, open(cj, 'w'), indent=1)
        print('%-20s %d' % (k, len(got)), flush=True)
    sheets(out, cands)


if __name__ == '__main__':
    main()
