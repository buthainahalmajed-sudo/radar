"""فرص خارج السوق: تجميع أخبار يومي من Google News (مجاني) لكل نوع فرصة.

ينكتب الناتج في docs/news.json، والمراجعة الأسبوعية (أفضل الفرص) في docs/picks.json.
"""
import json, re, datetime as dt, urllib.request, urllib.parse, html
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'docs' / 'news.json'
KEEP_DAYS = 30

CATEGORIES = {
    'اكتتابات': ['اكتتاب جديد السوق السعودية', 'طرح عام أولي تداول', 'اكتتاب نمو السوق الموازية', 'موافقة هيئة السوق المالية طرح'],
    'صناديق وصكوك': ['صندوق ريت جديد طرح', 'طرح صندوق استثمار عقاري', 'صكوك صح ادخار', 'طرح صكوك للأفراد السعودية'],
    'عقار': ['مزاد أراضي الرياض', 'مزاد عقاري إلكتروني', 'مخطط سكني جديد طرح', 'الهيئة العامة للعقار مساهمة عقارية'],
    'منصات استثمار': ['منصة تمويل جماعي عقاري مرخصة', 'منصة استثمار جديدة هيئة السوق المالية تصريح', 'تقنية مالية تصريح البنك المركزي السعودي', 'منصة ادخار واستثمار جديدة السعودية'],
}


def fetch(q):
    url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({'q': f'{q} when:7d', 'hl': 'ar', 'gl': 'SA', 'ceid': 'SA:ar'})
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 radar'})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=30).read())
    items = []
    for it in root.iter('item'):
        title = html.unescape(it.findtext('title') or '').strip()
        src = it.find('source')
        source = (src.text or '').strip() if src is not None else ''
        if source and title.endswith(' - ' + source):
            title = title[: -len(source) - 3]
        try:
            date = parsedate_to_datetime(it.findtext('pubDate')).date().isoformat()
        except Exception:
            date = dt.date.today().isoformat()
        items.append({'title': title, 'link': it.findtext('link'), 'source': source, 'date': date})
    return items


SAUDI = re.compile(r'السعود|تداول|نمو|الرياض|جدة|الدمام|مكة|المدينة|الخبر|المملكة|هيئة السوق المالية|البنك المركزي السعودي|ساما|الهيئة العامة للعقار|إنفاذ|وافي|(?<!\w)صح(?!\w)')
BLOCK = re.compile(r'مصر|دبي|الإمارات|أبوظبي|الكويت|قطر|البحرين|عمان|الأردن|المغرب|الهند|اليابان|الأميركي|الأمريكي|بيتكوين|فوركس|زوج|البورصة|إندونيسيا|فيتنام')
BLOCK_SRC = re.compile(r'VT Markets|FXStreet|Investing\.com|XS\.com|Exness|IG', re.I)
CAT_KW = {
    'اكتتابات': re.compile(r'اكتتاب|طرح|إدراج|نمو'),
    'صناديق وصكوك': re.compile(r'صندوق|صناديق|صكوك|ريت|(?<!\w)صح(?!\w)'),
    'عقار': re.compile(r'مزاد|أرض|أراض|مخطط|عقار|وحدات|مساهمة'),
    'منصات استثمار': re.compile(r'منصة|منصات|تمويل جماعي|تقنية مالية|تصريح|ترخيص|ادخار'),
}


def relevant(x):
    t = x['title']
    return bool(SAUDI.search(t)) and not BLOCK.search(t) and not BLOCK_SRC.search(x.get('source', '')) and bool(CAT_KW[x['cat']].search(t))


def norm(t):
    return re.sub(r'[^\w]+', '', t)[:60]


def main():
    old = json.loads(OUT.read_text()) if OUT.exists() else {'items': []}
    cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    items = [x for x in old.get('items', []) if x['date'] >= cutoff and relevant(x)]
    seen = {norm(x['title']) for x in items}
    added = 0
    for cat, queries in CATEGORIES.items():
        for q in queries:
            try:
                for x in fetch(q):
                    k = norm(x['title'])
                    if k in seen or x['date'] < cutoff or not relevant({**x, 'cat': cat}):
                        continue
                    seen.add(k); items.append({**x, 'cat': cat, 'added': dt.date.today().isoformat()}); added += 1
            except Exception as e:
                print('skip', q, e)
    items.sort(key=lambda x: x['date'], reverse=True)
    OUT.write_text(json.dumps({'updated': dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime('%Y-%m-%d %H:%M'),
                               'items': items[:400]}, ensure_ascii=False, indent=1))
    print(f'أُضيف {added} خبر، المجموع {len(items)}')


if __name__ == '__main__':
    main()
