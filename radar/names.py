"""أسماء الشركات بالعربي (عشان القائمة المنسدلة في صفحة «أسهمي»). تتحدث مرة بالأسبوع."""
# المصادر: مباشر (بالعربي)، ثم تداول، ثم ياهو احتياط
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


def from_mubasher():
    out = {}
    for page in range(1, 30):
        u = 'https://www.mubasher.info/countries/sa/companies' + (f'?page={page}' if page > 1 else '')
        try:
            t = _get(u)
        except Exception as e:
            print('names: mubasher', page, e); break
        found = 0
        for code, name in re.findall(r'/stocks/(\d{4})[^"]*"[^>]*>\s*([^<]{2,80}?)\s*<', t):
            name = html.unescape(name).strip()
            if re.search(r'[\u0600-\u06FF]', name) and code not in out:
                out[code] = re.sub(r'^شركة\s+', '', name); found += 1
        if not found: break
    print('names: mubasher', len(out))
    return out


def dividends(codes):
    import yfinance as yf
    out = {}
    for c in codes:
        try:
            i = yf.Ticker(c + '.SR').info
            y = i.get('trailingAnnualDividendYield') or 0
            ex = i.get('exDividendDate')
            out[c] = [round(y * 100, 2), time.strftime('%Y-%m-%d', time.gmtime(ex)) if ex else None]
        except Exception:
            pass
    return out


def update(codes, force=False):
    old = {}
    if OUT.exists():
        try: old = json.loads(OUT.read_text())
        except Exception: old = {}
    if not force and old.get('names') and time.time() - old.get('ts', 0) < 7 * 86400 and len(old['names']) >= len(codes) * 0.9 and old.get('v') == 2:
        return
    names = dict(old.get('names', {}))
    names.update({k: v for k, v in from_mubasher().items()})
    names.update(from_tadawul())
    from names_ar import AR
    for c, n in AR.items():  # الاسم العربي المختصر يغلب الإنجليزي
        if c not in names or not re.search(r'[\u0600-\u06FF]', names[c]): names[c] = n
    missing = [c for c in codes if c not in names]
    if missing:  # احتياط: الاسم الإنجليزي من ياهو
        import yfinance as yf
        for c in missing[:300]:
            try:
                n = yf.Ticker(c + '.SR').info.get('shortName')
                if n: names[c] = n.strip()
            except Exception:
                pass
    div = dividends(codes)
    OUT.write_text(json.dumps({'ts': time.time(), 'v': 2, 'names': names, 'div': div}, ensure_ascii=False, separators=(',', ':')))
    print(f'names: {len(names)} (missing before fallback {len(missing)})')
