"""أسماء الشركات بالعربي (عشان القائمة المنسدلة في صفحة «أسهمي»). تتحدث مرة بالأسبوع."""
import json, re, time, html, urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'docs' / 'names.json'
PAGES = ['https://www.saudiexchange.sa/Resources/Reports-v2/Weekly_ar.html',
         'https://www.saudiexchange.sa/Resources/Reports-v2/DetailedDaily_ar.html']


def _get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'ar'})
    return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'ignore')


def from_tadawul():
    out = {}
    for u in PAGES:
        try:
            t = _get(u)
        except Exception as e:
            print('names: tadawul', u, e); continue
        for code, name in re.findall(r'<td[^>]*>\s*(\d{4})\s*</td>\s*<td[^>]*>(.*?)</td>', t, re.S):
            name = html.unescape(re.sub(r'<[^>]+>', '', name)).strip()
            if name and not name.replace('.', '').replace(',', '').isdigit():
                out.setdefault(code, name)
    return out


def update(codes, force=False):
    old = {}
    if OUT.exists():
        try: old = json.loads(OUT.read_text())
        except Exception: old = {}
    if not force and old.get('names') and time.time() - old.get('ts', 0) < 7 * 86400 and len(old['names']) >= len(codes) * 0.9:
        return
    names = dict(old.get('names', {}))
    names.update(from_tadawul())
    missing = [c for c in codes if c not in names]
    if missing:  # احتياط: الاسم الإنجليزي من ياهو
        import yfinance as yf
        for c in missing[:300]:
            try:
                n = yf.Ticker(c + '.SR').info.get('shortName')
                if n: names[c] = n.strip()
            except Exception:
                pass
    OUT.write_text(json.dumps({'ts': time.time(), 'names': names}, ensure_ascii=False, separators=(',', ':')))
    print(f'names: {len(names)} (missing before fallback {len(missing)})')
