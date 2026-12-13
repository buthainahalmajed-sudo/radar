"""الذهب والفضة: أسعار بالريال + العوامل المؤثرة + اتجاه عام (يتحدث مرتين يوميًا).

البيانات: Yahoo (الذهب والفضة والدولار والسندات والفائدة القصيرة) + مكتب إحصاءات العمل الأمريكي BLS (البطالة والتضخم).
مراجعة كلود الأسبوعية (توقعات البنوك، شراء البنوك المركزية، الجيوسياسة) في docs/gold_review.json.
"""
import csv, io, json, datetime as dt, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'docs' / 'gold.json'
SAR = 3.75            # الريال مربوط بالدولار
OZ = 31.1034768       # جرام في الأونصة
RIYADH = dt.timezone(dt.timedelta(hours=3))


def yahoo(tickers):
    import yfinance as yf
    raw = yf.download(list(tickers), period='14mo', interval='1d', progress=False, auto_adjust=False, group_by='ticker')
    out = {}
    for t in tickers:
        try:
            s = raw[t]['Close'].dropna()
            if len(s): out[t] = s
        except KeyError:
            pass
    return out


def bls(series):
    """بيانات مكتب إحصاءات العمل الأمريكي (رسمية ومجانية): ترجع [(YYYY-MM, قيمة)] من الأقدم للأحدث."""
    y = dt.date.today().year
    url = f'https://api.bls.gov/publicAPI/v1/timeseries/data/{series}?startyear={y - 2}&endyear={y}'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 radar'})
    d = json.loads(urllib.request.urlopen(req, timeout=40).read())
    rows = []
    for r in d['Results']['series'][0]['data']:
        if not r['period'].startswith('M') or r['period'] == 'M13':
            continue
        try:
            rows.append((f"{r['year']}-{r['period'][1:]}", float(r['value'])))
        except ValueError:
            pass  # شهر بدون بيانات
    return sorted(rows)


def fred(series):
    url = f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 radar'})
    rows = list(csv.reader(io.StringIO(urllib.request.urlopen(req, timeout=30).read().decode())))[1:]
    vals = [(r[0], float(r[1])) for r in rows if len(r) > 1 and r[1] not in ('.', '')]
    return vals


def chg(s, n):
    return round((float(s.iloc[-1]) / float(s.iloc[-1 - n]) - 1) * 100, 2) if len(s) > n else None


def factor(name, score, value, text, src):
    return {'name': name, 'score': score, 'value': value, 'text': text, 'source': src}


def main():
    y = yahoo(['GC=F', 'SI=F', 'DX-Y.NYB', '^TNX', '^IRX'])
    g, s = y['GC=F'], y.get('SI=F')
    gold_oz = float(g.iloc[-1])
    g24 = gold_oz * SAR / OZ
    prices = {
        'gold_oz_usd': round(gold_oz, 1),
        'gold_oz_sar': round(gold_oz * SAR),
        'g24': round(g24, 2), 'g22': round(g24 * 22 / 24, 2), 'g21': round(g24 * 21 / 24, 2), 'g18': round(g24 * 18 / 24, 2),
        'gold_chg': {'d': chg(g, 1), 'w': chg(g, 5), 'm': chg(g, 21), 'y': chg(g, 250)},
        'date': g.index[-1].date().isoformat(),
    }
    if s is not None:
        so = float(s.iloc[-1])
        prices.update({'silver_oz_usd': round(so, 2), 'silver_g': round(so * SAR / OZ, 2), 'silver_kg': round(so * SAR / OZ * 1000),
                       'silver_chg': {'d': chg(s, 1), 'w': chg(s, 5), 'm': chg(s, 21), 'y': chg(s, 250)},
                       'gold_silver_ratio': round(gold_oz / so, 1)})

    factors = []
    # ١) الدولار
    if 'DX-Y.NYB' in y:
        d = y['DX-Y.NYB']; c = chg(d, 21)
        sc = 1 if c < -0.5 else (-1 if c > 0.5 else 0)
        factors.append(factor('الدولار الأمريكي', sc, f'{float(d.iloc[-1]):.1f} ({c:+.1f}٪ خلال شهر)',
            {1: 'الدولار يضعف، والذهب غالبًا يرتفع لما يضعف الدولار.', -1: 'الدولار يقوى، وهذا عادةً يضغط على الذهب.', 0: 'الدولار مستقر تقريبًا، تأثيره محايد.'}[sc], 'Yahoo Finance'))
    # ٢) عائد السندات الأمريكية ١٠ سنوات
    if '^TNX' in y:
        t = y['^TNX']; now, prev = float(t.iloc[-1]), float(t.iloc[-22])
        sc = 1 if now - prev < -0.1 else (-1 if now - prev > 0.1 else 0)
        factors.append(factor('عائد السندات الأمريكية (١٠ سنوات)', sc, f'{now:.2f}٪ (قبل شهر {prev:.2f}٪)',
            {1: 'عوائد السندات تنزل، فالاحتفاظ بالذهب (اللي ما يعطي فائدة) يصير أجدى.', -1: 'عوائد السندات ترتفع، فتصير منافس أقوى للذهب.', 0: 'عوائد السندات مستقرة، تأثيرها محايد.'}[sc], 'Yahoo Finance'))
    # ٣) الفائدة الأمريكية (عائد أذونات ٣ شهور يتبع فائدة الفيدرالي وتوقعاتها)
    if '^IRX' in y:
        f = y['^IRX']; now, prev = float(f.iloc[-1]), float(f.iloc[-66])
        sc = 1 if now < prev - 0.15 else (-1 if now > prev + 0.15 else 0)
        factors.append(factor('الفائدة الأمريكية وتوقعات الفيدرالي', sc, f'{now:.2f}٪ (قبل ٣ شهور {prev:.2f}٪)',
            {1: 'الفائدة القصيرة تنزل، يعني السوق يتوقع خفض من الفيدرالي، وهذا يدعم الذهب.', -1: 'الفائدة القصيرة ترتفع، يعني تشديد، وهذا يضغط على الذهب.', 0: 'الفائدة ثابتة تقريبًا. تفاصيل اجتماع الفيدرالي الجاي في مراجعة الأسبوع.'}[sc], 'Yahoo Finance (أذونات الخزانة ٣ شهور)'))
    # ٤) البطالة
    try:
        u = bls('LNS14000000'); now, prev = u[-1][1], u[-4][1]
        sc = 1 if now > prev + 0.1 else (-1 if now < prev - 0.1 else 0)
        factors.append(factor('البطالة في أمريكا', sc, f'{now:.1f}٪ ({u[-1][0][:7]})، قبل ٣ شهور {prev:.1f}٪',
            {1: 'البطالة ترتفع، وهذا يرجّح إن الفيدرالي يخفض الفائدة، فيدعم الذهب.', -1: 'البطالة تنزل والاقتصاد قوي، فاحتمال خفض الفائدة يقل.', 0: 'البطالة مستقرة، تأثيرها محايد.'}[sc], 'مكتب إحصاءات العمل الأمريكي (BLS)'))
    except Exception as e:
        print('UNRATE', e)
    # ٥) التضخم
    try:
        c = bls('CUUR0000SA0'); cm = dict(c)
        def yoy_at(k):
            y_, m_ = k.split('-'); return (cm[k] / cm[f'{int(y_) - 1}-{m_}'] - 1) * 100
        keys = [k for k, _ in c if f"{int(k[:4]) - 1}-{k[5:]}" in cm]
        yoy, yoy_prev = yoy_at(keys[-1]), yoy_at(keys[-4])
        sc = 1 if yoy > yoy_prev + 0.2 else (-1 if yoy < yoy_prev - 0.2 else 0)
        factors.append(factor('التضخم في أمريكا', sc, f'{yoy:.1f}٪ سنويًا ({c[-1][0][:7]})، قبل ٣ شهور {yoy_prev:.1f}٪',
            {1: 'التضخم يرتفع، والناس تلجأ للذهب لحماية قيمة فلوسها.', -1: 'التضخم ينزل، فالطلب على الذهب كحماية يخف شوي.', 0: 'التضخم مستقر، تأثيره محايد.'}[sc], 'مكتب إحصاءات العمل الأمريكي (BLS)'))
    except Exception as e:
        print('CPI', e)
    # ٦) اتجاه السعر نفسه
    ma50, ma200 = float(g.rolling(50).mean().iloc[-1]), float(g.rolling(200).mean().iloc[-1])
    sc = 1 if gold_oz > ma50 > ma200 else (-1 if gold_oz < ma50 < ma200 else 0)
    factors.append(factor('اتجاه سعر الذهب (فني)', sc, f'السعر {"فوق" if gold_oz > ma50 else "تحت"} متوسط ٥٠ يوم و{"فوق" if gold_oz > ma200 else "تحت"} متوسط ٢٠٠ يوم',
        {1: 'الاتجاه العام صاعد.', -1: 'الاتجاه العام هابط.', 0: 'الاتجاه مو واضح، السعر يتذبذب.'}[sc], 'Yahoo Finance'))

    review_p = ROOT / 'docs' / 'gold_review.json'
    review = json.loads(review_p.read_text()) if review_p.exists() else {}
    for f in review.get('factors', []):  # عوامل المراجعة الأسبوعية (بنوك مركزية، جيوسياسة…)
        factors.append({**f, 'weekly': True})

    total = sum(f['score'] for f in factors)
    n = max(len(factors), 1)
    if total >= max(2, n * 0.3): outlook = ('up', 'يميل للصعود')
    elif total <= -max(2, n * 0.3): outlook = ('down', 'يميل للنزول')
    else: outlook = ('flat', 'محايد / متذبذب')
    # ===== الفضة =====
    silver = None
    if s is not None and len(s) > 200:
        so = float(s.iloc[-1]); sf = []
        shared = {'الدولار الأمريكي': 'الفضة مسعّرة بالدولار مثل الذهب، فتتأثر بنفس الطريقة.',
                  'عائد السندات الأمريكية (١٠ سنوات)': 'الفضة ما تعطي فائدة، فارتفاع عوائد السندات يضغط عليها مثل الذهب.',
                  'الفائدة الأمريكية وتوقعات الفيدرالي': 'خفض الفائدة يدعم المعادن كلها، ويدعم الطلب الصناعي على الفضة.'}
        for f in factors:
            if f['name'] in shared:
                sf.append(factor(f['name'], f['score'], f['value'], shared[f['name']] + ' ' + f['text'], f['source']))
        sf.append(factor('اتجاه الذهب', {'up': 1, 'down': -1, 'flat': 0}[outlook[0]], outlook[1],
                         'الفضة غالبًا تمشي ورا الذهب، بس حركتها أقوى: إذا طلع الذهب تطلع أكثر، وإذا نزل تنزل أكثر.', 'رادار الذهب'))
        r = gold_oz / so
        sc = 1 if r > 85 else (-1 if r < 65 else 0)
        sf.append(factor('نسبة الذهب للفضة', sc, f'{r:.0f} أونصة فضة = أونصة ذهب',
                         {1: 'النسبة عالية، يعني الفضة رخيصة مقارنة بالذهب، وتاريخيًا كانت ترجع وتعوّض الفرق.', -1: 'النسبة منخفضة، يعني الفضة غالية مقارنة بالذهب.', 0: 'النسبة في المعدل الطبيعي (٦٥ إلى ٨٥).'}[sc], 'Yahoo Finance'))
        m50, m200 = float(s.rolling(50).mean().iloc[-1]), float(s.rolling(200).mean().iloc[-1])
        sc = 1 if so > m50 > m200 else (-1 if so < m50 < m200 else 0)
        sf.append(factor('اتجاه سعر الفضة (فني)', sc, f'السعر {"فوق" if so > m50 else "تحت"} متوسط ٥٠ يوم و{"فوق" if so > m200 else "تحت"} متوسط ٢٠٠ يوم',
                         {1: 'الاتجاه العام صاعد.', -1: 'الاتجاه العام هابط.', 0: 'الاتجاه مو واضح، السعر يتذبذب.'}[sc], 'Yahoo Finance'))
        for f in review.get('silver_factors', []):
            sf.append({**f, 'weekly': True})
        st = sum(f['score'] for f in sf)
        so_ = ('up', 'يميل للصعود') if st >= 2 else (('down', 'يميل للنزول') if st <= -2 else ('flat', 'محايد / متذبذب'))
        d = s.diff(); up = d.clip(lower=0).rolling(14).mean(); dn = (-d.clip(upper=0)).rolling(14).mean()
        rsi = float(100 - 100 / (1 + up.iloc[-1] / dn.iloc[-1])) if dn.iloc[-1] else 50.0
        g_ = lambda v: round(v * SAR / OZ, 2)
        silver = {'factors': sf, 'score': st, 'outlook': so_[0], 'outlook_text': so_[1],
                  'support': sum(1 for f in sf if f['score'] > 0), 'pressure': sum(1 for f in sf if f['score'] < 0),
                  'sup_g': g_(float(s.tail(21).iloc[:-1].min())), 'res_g': g_(float(s.tail(21).iloc[:-1].max())),
                  'ma50_g': g_(m50), 'ma200_g': g_(m200), 'rsi': round(rsi, 1),
                  'hi52_g': g_(float(s.tail(250).max())), 'lo52_g': g_(float(s.tail(250).min()))}

    OUT.write_text(json.dumps({'silver': silver,
        'updated': dt.datetime.now(RIYADH).strftime('%Y-%m-%d %H:%M'), 'prices': prices, 'factors': factors,
        'score': total, 'outlook': outlook[0], 'outlook_text': outlook[1],
        'support': sum(1 for f in factors if f['score'] > 0), 'pressure': sum(1 for f in factors if f['score'] < 0),
        'review': review,
    }, ensure_ascii=False, indent=1))
    print('gold', prices['g24'], outlook[1], total)


if __name__ == '__main__':
    main()
