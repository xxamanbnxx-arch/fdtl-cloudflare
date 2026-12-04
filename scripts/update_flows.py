#!/usr/bin/env python3
"""Builds public/flows.json: where money is moving across markets, with the headlines around it.
Stdlib only. Sources: Yahoo Finance daily bars (price + volume), Google News RSS (headlines, titles and links only),
CFTC positioning from public/cot-data.json, and the economic calendar already in public/calendar.json.
Every number here is computed from those sources; nothing is typed in by hand."""
import json, math, os, re, sys, time, urllib.request, urllib.parse, datetime as dt
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__)); PUB = os.path.join(HERE, '..', 'public')
UA = {'User-Agent': 'Mozilla/5.0 (FDTL.AI flows)'}

def get(url, t=25):
    for i in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t).read()
        except Exception as e:
            err = e; time.sleep(1.5)
    print('FAIL', url[:90], err, file=sys.stderr); return None

# id, name, Yahoo symbol, class, core market on the site, what the series is
ASSETS = [
 ('gold','Gold','GLD','Safe haven',1,'SPDR Gold Shares (GLD)'),
 ('silver','Silver','SLV','Safe haven',0,'iShares Silver Trust (SLV)'),
 ('tlt','US Treasuries 20y+','TLT','Safe haven',0,'iShares 20+ Year Treasury (TLT)'),
 ('usd','US Dollar','UUP','Safe haven',0,'Invesco DB US Dollar Bullish (UUP)'),
 ('us100','US100 (Nasdaq-100)','QQQ','Risk',1,'Invesco QQQ'),
 ('us500','US500 (S&P 500)','SPY','Risk',1,'SPDR S&P 500 (SPY)'),
 ('us30','US30 (Dow Jones)','DIA','Risk',1,'SPDR Dow Jones (DIA)'),
 ('smallcap','US small caps','IWM','Risk',0,'iShares Russell 2000 (IWM)'),
 ('em','Emerging markets','EEM','Risk',0,'iShares MSCI Emerging Markets (EEM)'),
 ('credit','High-yield credit','HYG','Risk',0,'iShares High Yield Corporate Bond (HYG)'),
 ('btc','Bitcoin','BTC-USD','Risk',1,'Bitcoin spot (BTC-USD)'),
 ('oil','Oil (WTI)','USO','Commodities',1,'United States Oil Fund (USO)'),
 ('copper','Copper','CPER','Commodities',0,'United States Copper Index Fund (CPER)'),
 ('energy','Energy stocks','XLE','Commodities',0,'Energy Select Sector SPDR (XLE)'),
]
CONTEXT = [('VIX (fear gauge)','^VIX','vix'),('US 10y yield','^TNX','tnx'),('Dollar index','DX-Y.NYB','dxy'),('Euro / Dollar','EURUSD=X','eurusd'),('Dollar / Yen','JPY=X','usdjpy')]
COTMAP = {'gold':'Gold (COMEX)','silver':'Silver (COMEX)','us100':'Nasdaq-100 (all CME contracts)','us500':'S&P 500 (all CME contracts)',
          'us30':'Dow Jones (all CBOT contracts)','btc':'Bitcoin (CME)','oil':'WTI Crude (NYMEX)','copper':'Copper (COMEX)','usd':'US Dollar Index','smallcap':'Russell 2000 E-mini','em':'MSCI Emerging Markets'}

# headline themes: query, which assets it can plausibly touch, and how (used only to word the explanation carefully)
THEMES = [
 ('mideast','Middle East',"Iran OR Israel OR Gaza OR \"Red Sea\" OR Hormuz when:2d",['oil','gold','energy','tlt'],'supply risk and safe-haven demand'),
 ('russia','Russia and Ukraine',"Russia Ukraine sanctions OR ceasefire OR talks when:2d",['oil','gold','energy','tlt'],'energy supply and safe-haven demand'),
 ('trade','Trade and tariffs',"tariffs OR \"trade war\" OR \"trade deal\" China US when:2d",['us100','us500','us30','smallcap','em','copper','usd'],'growth and earnings expectations'),
 ('fed','Central banks and rates',"Federal Reserve OR ECB OR \"Bank of Japan\" rate cut OR hike OR inflation when:2d",['tlt','usd','gold','us100','us500','smallcap','credit'],'interest-rate expectations'),
 ('gold','Gold news',"gold price OR \"gold prices\" when:2d",['gold','silver'],'direct gold coverage'),
 ('crypto','Crypto and ETFs',"bitcoin OR \"bitcoin ETF\" OR crypto when:2d",['btc'],'direct crypto coverage'),
 ('oil','Oil and energy',"oil prices OR OPEC OR crude when:2d",['oil','energy'],'direct oil coverage'),
 ('stocks','Stocks and earnings',"Wall Street stocks OR S&P 500 OR Nasdaq when:2d",['us100','us500','us30','smallcap'],'direct equity coverage'),
]

DAILY247 = ('BTC-USD',)
USDVOL = ('BTC-USD',)

def bars(sym, rng='1y'):
    raw = get('https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=1d' % (urllib.parse.quote(sym), rng))
    if not raw: return None
    try:
        r = json.loads(raw)['chart']['result'][0]; q = r['indicators']['quote'][0]; ts = r['timestamp']
        rows = [(t, o, h, l, c, v or 0) for t, o, h, l, c, v in zip(ts, q['open'], q['high'], q['low'], q['close'], q['volume']) if c is not None and h is not None and l is not None]
        nowu = dt.datetime.now(dt.timezone.utc); lastd = dt.datetime.fromtimestamp(rows[-1][0], dt.timezone.utc).date()
        # drop an unfinished bar: crypto trades all day, so today's bar is always partial; US sessions end by 22:00 UTC
        if lastd >= nowu.date() and (sym in DAILY247 or nowu.hour < 22): rows = rows[:-1]
        # refuse series with holes in the last 21 bars
        if any(None in r for r in rows[-21:]): return None
        return rows if len(rows) > 70 else None
    except Exception as e:
        print('parse', sym, e, file=sys.stderr); return None

def pct(a, b): return (a / b - 1) * 100 if b else 0.0

def metrics(rows, usdvol=False):
    C = [r[4] for r in rows]; n = len(rows)
    def ret(k): return pct(C[-1], C[-1 - k]) if n > k else 0.0
    mfv = vol = 0.0; usd = 0.0
    for t, o, h, l, c, v in rows[-20:]:
        rng = h - l; m = ((c - l) - (h - c)) / rng if rng > 0 else 0.0
        mfv += m * v; vol += v; usd += m * v * (1 if usdvol else c)
    cmf = mfv / vol if vol else 0.0
    v5 = sum(r[5] for r in rows[-5:]) / 5; v60 = sum(r[5] for r in rows[-60:]) / 60
    # realised volatility (20d, daily %), used to put moves in context
    rets = [pct(C[i], C[i - 1]) for i in range(n - 20, n)]; mu = sum(rets) / 20
    vol20 = math.sqrt(sum((x - mu) ** 2 for x in rets) / 19)
    return dict(price=C[-1], d1=ret(1), d5=ret(5), d20=ret(20), d60=ret(60), cmf20=cmf, volx=(v5 / v60 if v60 else 1.0), flow_usd=usd, vol20=vol20,
                asof=dt.datetime.fromtimestamp(rows[-1][0], dt.timezone.utc).strftime('%Y-%m-%d'), spark=[round(x, 4) for x in C[-60:]])

def zs(vals):
    mu = sum(vals) / len(vals); sd = math.sqrt(sum((x - mu) ** 2 for x in vals) / (len(vals) - 1)) or 1.0
    return [(x - mu) / sd for x in vals]

def wz(vals):
    return [max(-2.0, min(2.0, x)) for x in zs(vals)]  # winsorised at +-2 so one outlier cannot dominate

def label(c):
    # absolute reading from the sign and size of 20-day Chaikin money flow, not from the cross-sectional score
    return 'Strong buying pressure' if c >= .25 else 'Buying pressure' if c >= .10 else 'Strong selling pressure' if c <= -.25 else 'Selling pressure' if c <= -.10 else 'Neutral'

def cot_block(cot, name):
    for m in cot.get('markets', []):
        if m['n'] == name:
            g = m['g'][0]; net = [l - s for l, s in zip(g[0] if isinstance(g, list) else g['long'], g[1] if isinstance(g, list) else g['short'])] if isinstance(g, list) else g['net']
            w = net[-156:]; lo, hi = min(w), max(w); idx = round((net[-1] - lo) / (hi - lo) * 100) if hi > lo else 50
            return dict(market=name, group=m['gn'][0], date=m['d'][-1], net=net[-1], chg=net[-1] - net[-2], idx=idx)
    return None

KW = {
 'mideast': r'iran|gaza|hormuz|red sea|houthi|hezbollah|middle east|strait of|israel[- ](?:iran|hamas|strike)',
 'russia': r'russia|ukrain|putin|zelensk|kremlin|sanction|nato|ceasefire|peace talks',
 'trade': r'tariff|trade war|trade deal|trade talks|export control|trade truce',
 'fed': r'fed\b|federal reserve|powell|warsh|ecb|boj|bank of japan|bank of england|rate cut|rate hike|interest rate|inflation|cpi|treasury yield',
 'gold': r'gold|bullion|xau',
 'crypto': r'bitcoin|btc|crypto|ether|etf|stablecoin|coinbase',
 'oil': r'oil|crude|opec|brent|wti|barrel|refiner|natural gas',
 'stocks': r'stocks|wall street|s&p|nasdaq|dow\b|shares|earnings|rally|sell-off|selloff',
}
ASSET_KW = {
 'gold': r'gold|bullion|safe.haven', 'silver': r'silver', 'tlt': r'treasur|bond|yield', 'usd': r'dollar|greenback|dxy',
 'us100': r'nasdaq|tech stocks|chip|nvidia|\bai\b', 'us500': r's&p|wall street|stocks|equities', 'us30': r'\bdow\b|wall street|stocks',
 'smallcap': r'russell|small.cap', 'em': r'emerging|asian shares|china stocks|india stocks', 'credit': r'junk|high.yield|credit|spreads',
 'btc': r'bitcoin|crypto|btc', 'oil': r'\boil\b|crude|brent|wti|opec|barrel', 'copper': r'copper', 'energy': r'energy stocks|exxon|chevron|\boil\b|crude',
}
# a geopolitics or policy headline is only kept if it speaks about markets, prices or money
MARKETWORD = re.compile(r'oil|crude|gold|market|stocks|shares|yield|dollar|investor|price|safe.haven|energy|shipping|supply|sanction|tariff|bond|rate|inflation|currency|bitcoin|crypto', re.I)
NOISE = re.compile(r'^(opinion|editorial|letters?|podcast|watch|video|photos?)\b|\bpoll\b|horoscope|recipe', re.I)

def headlines(q):
    raw = get('https://news.google.com/rss/search?q=%s&hl=en-US&gl=US&ceid=US:en' % urllib.parse.quote(q))
    out = []
    if not raw: return out
    try:
        for it in ET.fromstring(raw).iter('item'):
            title = (it.findtext('title') or '').strip(); link = it.findtext('link') or ''; pd = it.findtext('pubDate')
            src = (it.findtext('source') or '').strip()
            if src and title.endswith(' - ' + src): title = title[: -len(src) - 3]
            ts = int(parsedate_to_datetime(pd).timestamp()) if pd else 0
            if link.startswith('https://') and title and sum(ord(c) < 0x250 for c in title) >= .85 * len(title): out.append(dict(t=title[:220], src=src, url=link, ts=ts))
    except Exception as e:
        print('rss', q[:30], e, file=sys.stderr)
    return out

def main():
    now = int(time.time())
    data = {}
    for a in ASSETS:
        rows = bars(a[2]); time.sleep(.3)
        if rows: data[a[0]] = metrics(rows, a[2] in USDVOL)
        else: print('no data', a[0], file=sys.stderr)
    if len(data) < 8: print('too little market data, keeping old file', file=sys.stderr); sys.exit(1)
    ids = [a for a in ASSETS if a[0] in data]
    zc = wz([data[a[0]]['cmf20'] for a in ids]); z20 = wz([data[a[0]]['d20'] / max(data[a[0]]['vol20'], .1) for a in ids]); z5 = wz([data[a[0]]['d5'] / max(data[a[0]]['vol20'], .1) for a in ids])
    for i, a in enumerate(ids):
        d = data[a[0]]; d['z'] = {'cmf': round(zc[i], 2), 'mom20': round(z20[i], 2), 'mom5': round(z5[i], 2)}
        d['score'] = round(.5 * zc[i] + .3 * z20[i] + .2 * z5[i], 2); d['label'] = label(d['cmf20'])
    order = sorted(ids, key=lambda a: -data[a[0]]['score'])
    for r, a in enumerate(order): data[a[0]]['rank'] = r + 1

    ctx = []
    for nme, sym, cid in CONTEXT:
        rows = bars(sym, '6mo'); time.sleep(.3)
        if rows: ctx.append(dict(name=nme, id=cid, price=round(rows[-1][4], 4), d1=round(pct(rows[-1][4], rows[-2][4]), 2), d5=round(pct(rows[-1][4], rows[-6][4]), 2)))
    vix = next((c for c in ctx if c['id'] == 'vix'), None)

    RISK_B = ('us500', 'us100', 'smallcap', 'em', 'credit', 'btc'); SAFE_B = ('gold', 'tlt')
    rk = [data[i]['cmf20'] for i in RISK_B if i in data]; sf = [data[i]['cmf20'] for i in SAFE_B if i in data]
    rc = sum(rk) / len(rk); sc = sum(sf) / len(sf); diff = round(rc - sc, 3)
    regime = dict(score=diff, label='Leaning toward risk' if diff > .08 else 'Leaning toward safety' if diff < -.08 else 'No clear rotation',
                  risk_cmf=round(rc, 3), safe_cmf=round(sc, 3), risk_basket=[i for i in RISK_B if i in data], safe_basket=[i for i in SAFE_B if i in data], vix=vix)

    cot = {}
    try: cot = json.load(open(os.path.join(PUB, 'cot-data.json')))
    except Exception as e: print('cot', e, file=sys.stderr)

    themes = []
    for tid, title, q, assets, how in THEMES:
        hs = [h for h in headlines(q) if h['ts'] >= now - 3 * 86400 and not NOISE.search(h['t']) and re.search(KW[tid], h['t'], re.I) and (tid not in ('mideast','russia','trade','fed') or MARKETWORD.search(h['t']))]; time.sleep(.5)
        seen = set(); uniq = []
        for h in sorted(hs, key=lambda x: -x['ts']):
            k = re.sub(r'\W+', '', h['t'].lower())[:60]
            if k in seen: continue
            seen.add(k); uniq.append(h)
        themes.append(dict(id=tid, title=title, assets=assets, how=how, heads=uniq[:6]))

    events = []
    try:
        cal = json.load(open(os.path.join(PUB, 'calendar.json')))['items']
        for e in cal:
            ts = int(dt.datetime.fromisoformat(e['date'].replace('Z', '+00:00')).timestamp())
            if now <= ts <= now + 4 * 86400 and e.get('impact') == 'High' and (e.get('country') or e.get('currency')) in ('USD','EUR','GBP','JPY','CNY','CAD','AUD','CHF','NZD'): events.append(dict(ts=ts, cur=e.get('country') or e.get('currency'), title=e.get('title') or e.get('event')))
        events = sorted(events, key=lambda x: x['ts'])[:8]
    except Exception as e: print('calendar', e, file=sys.stderr)

    out_assets = []
    for a in ids:
        d = data[a[0]]; tl = [t for t in themes if a[0] in t['assets'] and t['heads']]
        c = cot_block(cot, COTMAP[a[0]]) if a[0] in COTMAP else None
        rel = 'ahead of' if d['score'] > .3 else 'behind' if d['score'] < -.3 else 'in line with'
        why = []
        why.append('Last session %+.1f%%, 5 days %+.1f%%, 20 trading days %+.1f%%. 20-day buying/selling pressure is %+.2f; its relative strength ranks #%d of %d, %s the group.' % (d['d1'], d['d5'], d['d20'], d['cmf20'], d['rank'], len(ids), rel))
        if d['d5'] * d['cmf20'] < 0 and abs(d['cmf20']) >= .08 and abs(d['d5']) > .5 * d['vol20']: why.append('Short-term and 20-day readings disagree: the last 5 days are %+.1f%% while 20-day buying/selling pressure is %s. A single week against the 20-day reading is not a confirmed change.' % (d['d5'], 'negative' if d['cmf20'] < 0 else 'positive'))
        if d['volx'] >= 1.25: why.append('Volume over the last 5 days is %.0f%% above its 60-day average.' % ((d['volx'] - 1) * 100))
        elif d['volx'] <= .8: why.append('Volume over the last 5 days is %.0f%% below its 60-day average (the window can include holiday weeks, which lower volume everywhere).' % ((1 - d['volx']) * 100))
        if abs(d['d5']) > 1.5 * d['vol20'] * math.sqrt(5): why.append('The last 5 days (%+.1f%%) are large compared with the recent typical daily swing of %.1f%%.' % (d['d5'], d['vol20']))
        if c: why.append('Large-trader positioning (%s, as of %s): net %s contracts, %s this week. On a 0 to 100 scale of the last three years that net position is at %d (%s).' % (c['group'], c['date'], format(c['net'], '+,'), format(c['chg'], '+,'), c['idx'], 'near its 3-year high' if c['idx'] >= 90 else 'near its 3-year low' if c['idx'] <= 10 else 'not at an extreme'))
        news = []
        for t in themes:
            for h in t['heads']:
                if re.search(ASSET_KW.get(a[0], r'$^'), h['t'], re.I) and not any(n['url'] == h['url'] for n in news): news.append(dict(h, theme=t['title']))
        news = sorted(news, key=lambda x: -x['ts'])[:3]
        out_assets.append(dict(id=a[0], name=a[1], cls=a[3], core=bool(a[4]), **d, cot=c, themes=[t['id'] for t in tl], news=news, why=why))
    out_assets.sort(key=lambda x: x['rank'])

    top_in = out_assets[:3]; top_out = out_assets[-3:][::-1]
    heads = []
    heads.append('%s: average 20-day buying/selling pressure is %+.2f for the risk basket against %+.2f for gold and Treasuries.' % (regime['label'], regime['risk_cmf'], regime['safe_cmf']))
    heads.append('Highest relative strength: %s. Lowest: %s.' % (', '.join(x['name'] for x in top_in), ', '.join(x['name'] for x in top_out)))
    asof = min(d['asof'] for d in data.values()); asof_max = max(d['asof'] for d in data.values())
    json.dump(dict(t=now, asof=asof, asof_max=asof_max, headlines_ok=any(t['heads'] for t in themes), regime=regime, assets=out_assets, themes=themes, context=ctx, events=events, summary=heads,
                   method=dict(universe=len(out_assets))),
              open(os.path.join(PUB, 'flows.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    print('flows.json written:', len(out_assets), 'assets,', sum(len(t['heads']) for t in themes), 'headlines, regime', regime['label'])

if __name__ == '__main__': main()
