"""رادار الفرص — مسح آلي للسوق السعودي (النسخة الأولى بقواعد مبدئية).

يشتغل على GitHub Actions كل ١٥ دقيقة وقت التداول، وبعد الإغلاق للتأكيد.
القواعد هنا مبدئية، وتتحدّث بقواعد منهج بثينة بعد الدرس ١٠ ثم ٢٤.
"""
import hashlib, json, os, sys, datetime as dt, urllib.request, urllib.parse
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'docs' / 'data.json'
RIYADH = dt.timezone(dt.timedelta(hours=3))
OPEN_H, CLOSE_H = 10, 15  # جلسة التداول ١٠ الصبح إلى ٣ العصر

# ===== القواعد المبدئية (تتغير لاحقًا حسب المنهج) =====
RULES = {
    'min_value_sar': 5_000_000,   # أقل سيولة يومية بالريال (متوسط ٢٠ يوم)
    'breakout_lookback': 20,      # المقاومة = أعلى قمة آخر ٢٠ يوم
    'vol_mult': 1.5,              # الحجم لازم يكون ١.٥ ضعف المتوسط
    'rsi_max': 75,                # ما ندخل اختراق والسهم متشبع شراء
    'pullback_pct': 0.02,         # الارتداد: السعر قريب من متوسط ٥٠ بـ٢٪
    'near_pct': 0.03,             # «قريب من فرصة»: ٣٪ تحت المقاومة
    'atr_stop': 2.0,              # الوقف = الدخول ناقص ٢ × ATR
    'rr': 2.0,                    # الهدف = ضعف المخاطرة
}


def now_riyadh():
    return dt.datetime.now(RIYADH)


def session_fraction(t):
    """كم مضى من الجلسة (لتقدير حجم اليوم كامل وهو لسا مفتوح)."""
    mins = (t.hour - OPEN_H) * 60 + t.minute
    return min(max(mins / ((CLOSE_H - OPEN_H) * 60), 0.05), 1.0)


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def atr(df, n=14):
    pc = df['Close'].shift()
    tr = pd.concat([df['High'] - df['Low'], (df['High'] - pc).abs(), (df['Low'] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def plan(entry, a):
    stop = round(entry - RULES['atr_stop'] * a, 2)
    target = round(entry + RULES['rr'] * (entry - stop), 2)
    return stop, target


def analyze(code, df, frac, live):
    """يرجع (إشارة أو None، مرشح قريب أو None، آخر سعر)."""
    df = df.dropna(subset=['Close'])
    if len(df) < 210:
        return None, None, None
    c, h, l, v = df['Close'], df['High'], df['Low'], df['Volume']
    last = float(c.iloc[-1])
    sma50, sma200 = c.rolling(50).mean(), c.rolling(200).mean()
    vol20 = v.iloc[-21:-1].mean()
    value20 = (c * v).iloc[-21:-1].mean()
    if not np.isfinite(value20) or value20 < RULES['min_value_sar']:
        return None, None, last
    vol_today = float(v.iloc[-1]) / (frac if live else 1.0)
    vol_ratio = vol_today / vol20 if vol20 else 0
    r = float(rsi(c).iloc[-1]); a = float(atr(df).iloc[-1])
    uptrend = last > sma200.iloc[-1] and sma50.iloc[-1] > sma200.iloc[-1]
    resistance = float(h.iloc[-RULES['breakout_lookback'] - 1:-1].max())
    base = {'code': code, 'price': round(last, 2), 'rsi': round(r, 1), 'vol_ratio': round(vol_ratio, 2),
            'chart': f'https://www.tradingview.com/chart/?symbol=TADAWUL:{code}'}

    if uptrend and last > resistance and vol_ratio >= RULES['vol_mult'] and r < RULES['rsi_max']:
        stop, target = plan(last, a)
        return {**base, 'type': 'اختراق', 'level': round(resistance, 2), 'entry': round(last, 2), 'stop': stop, 'target': target,
                'why': f'اتجاه صاعد (فوق متوسط ٥٠ و٢٠٠)، واخترق مقاومة {resistance:.2f} بحجم {vol_ratio:.1f}× المتوسط'}, None, last

    s50 = float(sma50.iloc[-1])
    if uptrend and float(l.iloc[-1]) <= s50 * (1 + RULES['pullback_pct']) and last > s50 and last > float(c.iloc[-2]) and r < 60:
        stop, target = plan(last, a)
        return {**base, 'type': 'ارتداد', 'level': round(s50, 2), 'entry': round(last, 2), 'stop': stop, 'target': target,
                'why': f'اتجاه صاعد، ونزل لمتوسط ٥٠ ({s50:.2f}) وارتد منه'}, None, last

    if uptrend and resistance * (1 - RULES['near_pct']) <= last <= resistance:
        return None, {**base, 'level': round(resistance, 2), 'gap_pct': round((resistance / last - 1) * 100, 1),
                      'why': 'اتجاه صاعد وقريب من المقاومة، ننتظر اختراق بحجم'}, last
    return None, None, last


def fetch(codes):
    import yfinance as yf
    tick = [f'{c}.SR' for c in codes]
    raw = yf.download(tick, period='14mo', interval='1d', group_by='ticker', threads=True, progress=False, auto_adjust=False)
    out = {}
    for c, t in zip(codes, tick):
        try:
            df = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
            if df['Close'].notna().sum():
                out[c] = df
        except KeyError:
            pass
    for c in [c for c in codes if c not in out]:  # إعادة محاولة للي فشل تحميله
        try:
            df = yf.download(f'{c}.SR', period='14mo', interval='1d', progress=False, auto_adjust=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if len(df) and df['Close'].notna().sum():
                out[c] = df
        except Exception as e:
            print('fail', c, e)
    return out


def parse_holdings(s):
    """HOLDINGS سر في GitHub بالشكل: 2222:28.5:26.9:32,1120 (الرمز:الدخول:الوقف:الهدف)."""
    res = {}
    for part in filter(None, (s or '').replace(' ', '').split(',')):
        f = part.split(':') + [''] * 3
        res[f[0]] = {k: (float(x) if x else None) for k, x in zip(['entry', 'stop', 'target'], f[1:4])}
    return res


def telegram(msg):
    tok, chat = os.getenv('TG_TOKEN'), os.getenv('TG_CHAT')
    if not tok or not chat:
        print('[telegram غير مفعّل]\n' + msg); return
    data = urllib.parse.urlencode({'chat_id': chat, 'text': msg, 'disable_web_page_preview': 'true'}).encode()
    try:
        urllib.request.urlopen(f'https://api.telegram.org/bot{tok}/sendMessage', data, timeout=20)
    except Exception as e:
        print('telegram error', e)


def fmt_signal(s, status):
    return (f"📡 {status}: {s['type']} — {s['code']}\n"
            f"السعر {s['price']} ﷼ | الدخول {s['entry']} | الوقف {s['stop']} | الهدف {s['target']}\n"
            f"السبب: {s['why']}\n{s['chart']}")


def main(mode):
    t = now_riyadh()
    codes = [x.strip() for x in (ROOT / 'tickers.txt').read_text().split() if x.strip()]
    holdings = parse_holdings(os.getenv('HOLDINGS', ''))
    state = json.loads(DATA.read_text()) if DATA.exists() else {'signals': [], 'candidates': [], 'updated': None}
    today = t.date().isoformat()
    live = mode == 'live'
    frac = session_fraction(t) if live else 1.0

    data = fetch(sorted(set(codes) | set(holdings)))
    last_dates = [df.dropna(subset=['Close']).index[-1].date().isoformat() for df in data.values() if len(df.dropna(subset=['Close']))]
    if mode == 'test':  # تجربة: نحلل آخر جلسة ونرسل ملخص بدون ما نغيّر الصفحة
        today = max(last_dates)
    elif today not in last_dates:
        print('السوق مقفل اليوم أو ما فيه بيانات جديدة'); return

    signals, cands, prices = [], [], {}
    for c in codes:
        if c not in data: continue
        try:
            sig, cand, last = analyze(c, data[c], frac, live)
        except Exception as e:
            print('skip', c, e); continue
        if last is not None: prices[c] = last
        if sig: signals.append(sig)
        if cand: cands.append(cand)

    if mode == 'test':
        lines = [f"✅ الرادار شغال. حمّلت {len(data)} سهم.", f"آخر جلسة {today}: {len(signals)} إشارة، و{len(cands)} سهم قريب من فرصة."]
        for s in signals[:5]:
            lines.append(f"• {s['type']} {s['code']}: دخول {s['entry']} | وقف {s['stop']} | هدف {s['target']}")
        lines.append('(رسالة تجربة. التشغيل الحقيقي يبدأ وقت التداول)')
        telegram('\n'.join(lines)); print('\n'.join(lines)); return

    old = {(s['code'], s['date']): s for s in state['signals']}
    kept = [s for s in state['signals'] if s['date'] != today]  # إشارات الأيام السابقة
    new_today = []
    for s in signals:
        key = (s['code'], today)
        prev = old.get(key)
        status = 'مؤكد' if mode == 'close' else 'مبدئي'
        rec = {**s, 'date': today, 'status': status, 'time': t.strftime('%H:%M')}
        if prev is None:
            telegram(fmt_signal(rec, status))
        elif mode == 'close' and prev.get('status') != 'مؤكد':
            telegram(f"✅ تأكدت بالإغلاق: {s['type']} — {s['code']} عند {s['price']} ﷼")
            rec['time'] = prev.get('time')
        else:
            rec['time'] = prev.get('time')
        new_today.append(rec)
    if mode == 'close':  # إشارات اليوم اللي ما ثبتت بالإغلاق تنلغي
        for key, prev in old.items():
            if key[1] == today and key[0] not in {s['code'] for s in signals} and prev.get('status') != 'ملغاة':
                new_today.append({**prev, 'status': 'ملغاة'})
                telegram(f"✖️ انلغت: {prev['type']} — {prev['code']} (ما ثبت الإغلاق)")

    # متابعة الإشارات المفتوحة من الأيام السابقة: وصلت الهدف أو الوقف؟
    for s in kept:
        p = prices.get(s['code'])
        if p is None or s.get('status') not in ('مؤكد', 'مبدئي'): continue
        s['now'] = round(p, 2)  # السعر الحين لشريط السعر في الصفحة
        if p >= s['target']:
            s['status'] = 'وصل الهدف'; telegram(f"🎯 وصل الهدف: {s['code']} عند {p:.2f} ﷼")
        elif p <= s['stop']:
            s['status'] = 'ضرب الوقف'; telegram(f"🛑 ضرب الوقف: {s['code']} عند {p:.2f} ﷼")

    # أسهمك (سرية، ما تنعرض في الصفحة): تنبيه بالوقف والهدف بس
    alerts = state.get('holding_alerts', {})
    for c, hdg in holdings.items():
        p = prices.get(c)
        if p is None and c in data and len(data[c].dropna(subset=['Close'])):
            p = float(data[c].dropna(subset=['Close'])['Close'].iloc[-1])
        if p is None: continue
        for kind, lvl, cond, icon in (('stop', hdg['stop'], lambda: p <= hdg['stop'], '🛑'), ('target', hdg['target'], lambda: p >= hdg['target'], '🎯')):
            k = hashlib.sha1(f'{c}:{kind}:{today}'.encode()).hexdigest()[:12] + ':' + today  # مشفّر عشان أسهمك ما تبان
            if lvl and cond() and k not in alerts:
                alerts[k] = True
                telegram(f"{icon} سهمك {c}: السعر {p:.2f} ﷼ وصل {'الوقف' if kind == 'stop' else 'الهدف'} ({lvl})")

    state = {
        'updated': t.strftime('%Y-%m-%d %H:%M'), 'mode': mode, 'rules': RULES,
        'signals': sorted(new_today + kept, key=lambda s: (s['date'], s.get('time') or ''), reverse=True)[:150],
        'candidates': sorted(cands, key=lambda x: x['gap_pct'])[:25],
        'holding_alerts': {k: v for k, v in alerts.items() if k.endswith(today)},
    }
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    print(f"تم: {len(signals)} إشارة، {len(cands)} مرشح")


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'live')
