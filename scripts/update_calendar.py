"""Builds public/calendar.json, public/info.json and public/history.json from the TradingView economic calendar feed.
Run by the GitHub job every 3 hours. Uses only the Python standard library."""
import json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

H = {'Origin': 'https://www.tradingview.com', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36'}
PRE = {'€': '€', 'CNY': 'CNY', '$': '$', '¥': '¥', '£': '£', 'NZ$': 'NZ$', 'C$': 'C$', 'A$': 'A$', 'CHF': 'CHF '}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'public')


def get(a, b):
    u = 'https://economic-calendar.tradingview.com/events?from=%sT00:00:00.000Z&to=%sT23:59:59.000Z' % (a, b)
    for i in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=60))['result']
        except Exception as ex:
            print('retry', a, b, ex)
            time.sleep(3)
    raise SystemExit('calendar download failed')


def fmt(v, unit, scale):
    if v is None:
        return ''
    s = ('%.3f' % v).rstrip('0').rstrip('.') if isinstance(v, float) else str(v)
    s += scale or ''
    if unit == '%':
        return s + '%'
    if unit in PRE:
        neg = s.startswith('-')
        return ('-' if neg else '') + PRE[unit] + (s[1:] if neg else s)
    return s + (' ' + unit if unit else '')


def day(d):
    return d.strftime('%Y-%m-%d')


now = datetime.now(timezone.utc)
ev = get(day(now - timedelta(days=8)), day(now + timedelta(days=14)))
items, info = [], {}
for e in ev:
    u, sc = e.get('unit'), e.get('scale')
    t = e.get('ticker') or ''
    items.append({'title': e['title'], 'country': e.get('currency') or e['country'], 'date': e['date'], 'impact': {1: 'High', 0: 'Medium'}.get(e.get('importance'), 'Low'),
                  'forecast': fmt(e.get('forecast'), u, sc), 'previous': fmt(e.get('previous'), u, sc), 'actual': fmt(e.get('actual'), u, sc),
                  'ticker': t, 'period': e.get('period') or ''})
    if t and t not in info and e.get('comment') and (e.get('importance', -1) >= 0 or e['country'] == 'US'):
        info[t] = {'c': e['comment'], 's': e.get('source') or '', 'u': e.get('source_url') or ''}

# ---- add the Forex Factory events that the main feed does not have ----
import re
STOP = set('the of and a to in s'.split())
GENERIC = set('prel prelim final flash mom yoy qoq rate change index m4 s.a sa'.split())
SYN = [('adp non farm employment change', 'adp employment change'), ('non-farm employment change', 'non farm payrolls'), ('non farm employment change', 'non farm payrolls'), ('unemployment claims', 'initial jobless claims'),
       ('crude oil inventories', 'eia crude oil stocks change'), ('natural gas storage', 'eia natural gas stocks change'), ('prelim uom', 'michigan prel'), ('uom', 'michigan'),
       ('hpi', 'housing prices'), ('cpi', 'inflation'), ('m/m', 'mom'), ('y/y', 'yoy'), ('q/q', 'qoq'), ('prelim', 'prel'), ('inventories', 'stocks'), ('storage', 'stocks')]


def toks(s):
    s = s.lower().replace('non-farm', 'non farm')
    for a_, b_ in SYN:
        s = s.replace(a_, b_)
    return {w for w in re.findall(r'[a-z0-9]+', s) if w not in STOP and len(w) > 1}


def same(a_, b_):
    if not a_ or not b_:
        return 0
    core = (a_ & b_) - GENERIC
    if not core:
        return 0
    return len(a_ & b_) / min(len(a_), len(b_))


def ts(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()


ffitems = []
try:
    for f in ('ff_calendar_thisweek.json', 'ff_calendar_nextweek.json'):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request('https://nfs.faireconomy.media/' + f, headers=H), timeout=30))
            if isinstance(r, list):
                ffitems += r
        except Exception as ex:
            print('FF', f, 'skipped:', ex)
except Exception as ex:
    print('FF failed', ex)
RANK = {'Low': 1, 'Medium': 2, 'High': 3}
extra = 0
if ffitems:
    byday = {}
    for it in items:
        byday.setdefault(it['date'][:10], []).append(it)
    for f in ffitems:
        if not f.get('date') or not f.get('title'):
            continue
        d = datetime.fromisoformat(f['date']).astimezone(timezone.utc)
        iso = d.strftime('%Y-%m-%dT%H:%M:%S.000Z')
        best, bs = None, 0
        for dd in (d - timedelta(days=1), d, d + timedelta(days=1)):
            for it in byday.get(day(dd), []):
                if it['country'] != f['country'] and f['country'] != 'All':
                    continue
                if abs(ts(it['date']) - d.timestamp()) > 5400:
                    continue
                s_ = same(toks(f['title']), toks(it['title']))
                if s_ > bs:
                    bs, best = s_, it
        if best and bs >= 0.6:
            best['forecast'] = best['forecast'] or f.get('forecast') or ''
            best['previous'] = best['previous'] or f.get('previous') or ''
            if RANK.get(f.get('impact'), 0) > RANK.get(best['impact'], 0):
                best['impact'] = f['impact']
        else:
            items.append({'title': f['title'], 'country': f['country'] if f['country'] != 'All' else 'ALL', 'date': iso, 'impact': f.get('impact') if f.get('impact') in ('High', 'Medium', 'Low') else 'Low',
                          'forecast': f.get('forecast') or '', 'previous': f.get('previous') or '', 'actual': '', 'ticker': '', 'period': '', 'src': 'ff'})
            extra += 1
else:
    try:
        old = json.load(open(os.path.join(OUT, 'calendar.json'), encoding='utf-8'))['items']
        keep = [x for x in old if x.get('src') == 'ff' and x['date'] >= day(now - timedelta(days=8))]
        items += keep
        extra = len(keep)
    except Exception:
        pass
print(extra, 'extra events from Forex Factory')


# Naming / importance fixes so the calendar matches what traders expect
for it in items:
    t_ = it['title']
    if it['country'] == 'USD' and t_.lower().startswith('u6'):
        it['title'] = 'U-6 Unemployment Rate'
        it['impact'] = 'High'
        try:
            if float((it['forecast'] or '0').strip('%')) < 6:
                it['forecast'] = ''
        except Exception:
            it['forecast'] = ''
    if it['country'] == 'USD' and t_.lower() == 'nonfarm payrolls private':
        it['impact'] = 'High'

# ---- official Federal Reserve calendar: speeches, testimony, Beige Book, FOMC (federalreserve.gov) ----
def fed_official():
    from zoneinfo import ZoneInfo
    out = []
    try:
        raw = urllib.request.urlopen(urllib.request.Request('https://www.federalreserve.gov/json/calendar.json', headers=H), timeout=40).read().decode('utf-8-sig')
        fe = json.loads(raw)['events']
    except Exception as ex:
        print('Fed calendar skipped:', ex)
        return out
    lo, hi = now - timedelta(days=8), now + timedelta(days=60)
    for e in fe:
        ty = e.get('type')
        if ty not in ('Speeches', 'Testimony', 'Beige', 'FOMC'):
            continue
        dd, tm = (e.get('days') or '').strip(), (e.get('time') or '').strip()
        m = re.match(r'^(\d{1,2}):(\d\d) ([ap])\.m\.', tm)
        if not dd.isdigit() or not m or not e.get('month'):
            continue
        h = int(m.group(1)) % 12 + (12 if m.group(3) == 'p' else 0)
        try:
            loc = datetime(int(e['month'][:4]), int(e['month'][5:7]), int(dd), h, int(m.group(2)), tzinfo=ZoneInfo('America/New_York'))
        except Exception:
            continue
        u = loc.astimezone(timezone.utc)
        if not (lo <= u <= hi):
            continue
        ttl = e.get('title') or ''
        who = re.sub(r'^(Speech|Testimony|Statement|Remarks|Fed Listens)\s*[-:]\s*', '', ttl).strip()
        who = re.sub(r'^(Vice Chair for Supervision|Vice Chair|Chair|Governor|President)\s+', '', who)
        last = who.split(' ')[-1] if who else ''
        chair = 'Powell' in ttl or 'Chair' in ttl and 'Vice' not in ttl
        if ty == 'Speeches' and last:
            name, imp = 'Fed %s Speech' % last, 'High' if chair else 'Medium'
        elif ty == 'Testimony' and last:
            name, imp = 'Fed %s Testimony' % last, 'High' if chair else 'Medium'
        elif ty == 'Beige':
            name, imp = 'Fed Beige Book', 'Medium'
        elif ty == 'FOMC':
            if 'minutes' in ttl.lower():
                name, imp = 'FOMC Minutes', 'High'
            else:
                continue
        else:
            continue
        out.append({'title': name, 'country': 'USD', 'date': u.strftime('%Y-%m-%dT%H:%M:%S.000Z'), 'impact': imp, 'forecast': '', 'previous': '', 'actual': '', 'ticker': '', 'period': '', 'src': 'official'})
    return out


fedn = 0
for x in fed_official():
    tk = x['title'].lower().replace('fed ', '').replace(' speech', '').replace(' testimony', '').split(' ')[-1]
    if any(i['country'] == 'USD' and abs(ts(i['date']) - ts(x['date'])) <= 10800 and (tk in i['title'].lower() or x['title'].lower() in i['title'].lower()) for i in items):
        continue
    items.append(x)
    fedn += 1
print(fedn, 'events from the official Federal Reserve calendar')

# Importance levels and names matched to the reference calendars (list built from Myfxbook, non-EUR events whose rating is the same everywhere)
try:
    IMAP = json.load(open(os.path.join(OUT, '..', 'data', 'impact-map.json'), encoding='utf-8'))
except Exception:
    IMAP = {}
RENAME = {('USD', 'interest rate'): 'Fed Interest Rate Decision', ('CAD', 'interest rate'): 'BoC Interest Rate Decision', ('GBP', 'interest rate'): 'BoE Interest Rate Decision',
          ('JPY', 'interest rate'): 'BoJ Interest Rate Decision', ('USD', 'cpi seasonally adjusted'): 'CPI s.a', ('USD', 'core consumer prices'): 'Core CPI s.a'}
ALIAS = {('USD', 'real average weekly earnings mom'): 'real earnings mom', ('USD', 'cleveland fed cpi mom'): 'cleveland cpi mom'}
changed = 0
for it in items:
    t0 = it['title'].lower().strip()
    nt = RENAME.get((it['country'], t0))
    if nt:
        it['title'] = nt
        t0 = nt.lower()
    t1 = re.sub(r'\s+(prel|final|flash|revised|adv|2nd est|3rd est|allotted at high|bid-to-cover|total accepted|sa)$', '', t0)
    t1 = ALIAS.get((it['country'], t1), t1)
    k = it['country'] + '|' + t1
    if k in IMAP and IMAP[k] != it['impact']:
        it['impact'] = IMAP[k]
        changed += 1
print(changed, 'importance levels matched to the reference calendar')

# Follow-ups that always come with a central-bank rate decision (statement, press conference, projections)
CB = {
    'USD': [('FOMC Statement', 0, 'High', 'statement'), ('Fed Press Conference', 30, 'High', 'press')],
    'AUD': [('RBA Rate Statement', 0, 'Medium', 'statement'), ('RBA Press Conference', 60, 'Medium', 'press')],
    'NZD': [('RBNZ Rate Statement', 0, 'Medium', 'statement'), ('RBNZ Press Conference', 60, 'Medium', 'press')],
    'CAD': [('BoC Rate Statement', 0, 'Medium', 'statement'), ('BoC Press Conference', 45, 'Medium', 'press')],
    'EUR': [('ECB Press Conference', 45, 'High', 'press')],
    'CHF': [('SNB Press Conference', 60, 'Medium', 'press')],
}
derived = 0
for it in list(items):
    if it['country'] not in CB or it.get('src') == 'derived':
        continue
    t_ = it['title'].lower()
    if 'interest rate' not in t_ or any(w in t_ for w in ('projection', 'deposit', 'facility', 'margin', 'lending')):
        continue
    if it['impact'] not in ('High', 'Medium'):
        continue
    if it['country'] == 'EUR' and 'ecb' not in t_ and 'decision' not in t_:
        continue
    base = ts(it['date'])
    rules = list(CB[it['country']])
    if it['country'] == 'USD' and int(it['date'][5:7]) in (3, 6, 9, 12):
        rules.insert(1, ('FOMC Economic Projections', 0, 'High', 'projections'))
    for name, off, imp, key in rules:
        when = base + off * 60
        if any(x['country'] == it['country'] and abs(ts(x['date']) - when) <= 5400 and key in x['title'].lower() for x in items):
            continue
        iso = datetime.fromtimestamp(when, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
        items.append({'title': name, 'country': it['country'], 'date': iso, 'impact': imp, 'forecast': '', 'previous': '', 'actual': '', 'ticker': '', 'period': '', 'src': 'derived'})
        derived += 1
print(derived, 'central-bank follow-ups added')
items.sort(key=lambda x: x['date'])
wanted = {e.get('ticker') for e in ev if e.get('ticker')}

def build_history():
    from concurrent.futures import ThreadPoolExecutor
    start = datetime(2010, 1, 1, tzinfo=timezone.utc)
    slices, cur = [], start
    while cur < now:
        nxt = min(cur + timedelta(days=9), now)
        slices.append((day(cur), day(nxt)))
        cur = nxt + timedelta(days=1)
    hist = {}
    with ThreadPoolExecutor(6) as ex:
        for res in ex.map(lambda ab: get(*ab), slices):
            for e in res:
                t = e.get('ticker')
                if t in wanted and e.get('actual') is not None:
                    u, sc = e.get('unit'), e.get('scale')
                    hist.setdefault(t, {})[e['date']] = [e['date'][:10], e.get('period') or '', fmt(e.get('actual'), u, sc), fmt(e.get('forecast'), u, sc), fmt(e.get('previous'), u, sc)]
    return {t: [v[k] for k in sorted(v)] for t, v in hist.items()}


def build_prices():
    syms = {'Gold': 'GC=F', 'US100': '^NDX', 'US500': '^GSPC', 'US30': '^DJI', 'BTC': 'BTC-USD', 'Oil': 'CL=F'}
    out = {}
    for name, s in syms.items():
        u = 'https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=1262304000&period2=%d&interval=1d' % (s, int(time.time()) + 86400)
        for i in range(3):
            try:
                j = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40))['chart']['result'][0]
                break
            except Exception as ex:
                print('retry', s, ex)
                time.sleep(3)
        else:
            return None
        d, c = [], []
        for ts, cl in zip(j['timestamp'], j['indicators']['quote'][0]['close']):
            if cl is not None:
                d.append(ts // 86400)
                c.append(round(cl, 2))
        out[name] = {'d': d, 'c': c}
    return out


def save(name, obj):
    os.makedirs(OUT, exist_ok=True)
    json.dump(obj, open(os.path.join(OUT, name), 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)


if len(sys.argv) > 1 and sys.argv[1] == 'history':
    h = build_history()
    if not h:
        raise SystemExit('no history')
    save('history.json', h)
    print(len(h), 'histories')
    raise SystemExit(0)

if not items:
    raise SystemExit('no events')
save('calendar.json', {'t': int(time.time() * 1000), 'items': items})
save('info.json', info)
p = build_prices()
if p:
    save('prices.json', p)
print(len(items), 'events,', len(info), 'descriptions, prices', 'ok' if p else 'skipped')
