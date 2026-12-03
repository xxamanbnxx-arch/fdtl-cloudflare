// Real daily support / resistance levels for each market, from the last 20 daily candles (Yahoo Finance).
import { reply, fail, getJson, UA } from './_lib.mjs';
const SYM = { Gold: 'XAUUSD=X', US100: '^NDX', US500: '^GSPC', US30: '^DJI', BTC: 'BTC-USD', Oil: 'CL=F' };
async function one(s) {
  for (const host of ['query1', 'query2']) {
    try {
      const j = await getJson(`https://${host}.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(s)}?range=2mo&interval=1d`, { headers: { 'user-agent': UA } }, 9000);
      const r = j.chart.result[0], q = r.indicators.quote[0];
      const rows = r.timestamp.map((t, i) => ({ t, h: q.high[i], l: q.low[i], c: q.close[i] })).filter((x) => x.h > 0 && x.l > 0 && x.c > 0);
      if (rows.length < 5) continue;
      const last = rows.slice(-20);
      const prev = rows[rows.length - 2];                       // last completed session (today's bar is still forming)
      const P = (prev.h + prev.l + prev.c) / 3;
      return { hi: Math.max(...last.map((x) => x.h)), lo: Math.min(...last.map((x) => x.l)), p: P, r1: 2 * P - prev.l, s1: 2 * P - prev.h };
    } catch (e) { /* next host */ }
  }
  return null;
}
export default async () => {
  const out = {};
  await Promise.all(Object.entries(SYM).map(async ([k, s]) => { const v = await one(s); if (v) out[k] = v; }));
  if (!Object.keys(out).length) return fail('Yahoo returned no candles');
  return reply({ t: Date.now(), m: out }, 900);
};
