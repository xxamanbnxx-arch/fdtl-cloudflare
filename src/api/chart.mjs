// Price bars for the chart: open, high, low, close, volume for any listed market (Yahoo Finance, unofficial source).
import { reply, fail, getJson, UA } from './_lib.mjs';
import INSTR from '../../data/instruments.json';
const SYM = Object.fromEntries(INSTR.map((x) => [x.id, x.y]));
const FRAME = { m1: ['1m', '5d', 30], m5: ['5m', '30d', 60], h1: ['60m', '180d', 300], d1: ['1d', '10y', 900] };
export default async (env, url) => {
  const id = url.searchParams.get('s') || '', f = FRAME[url.searchParams.get('f') || 'd1'];
  if (!SYM[id] || !f) return fail('Unknown market or timeframe', 400);
  let last = null;
  for (const host of ['query1', 'query2']) {
    try {
      const j = await getJson(`https://${host}.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(SYM[id])}?interval=${f[0]}&range=${f[1]}`, { headers: { 'user-agent': UA } }, 12000);
      const r = j.chart.result[0], q = r.indicators.quote[0], ts = r.timestamp || [], dec = (q.close.find((v) => v > 0) || 1) < 5 ? 5 : 3, b = [];
      for (let i = 0; i < ts.length; i++) {
        const o = q.open[i], h = q.high[i], l = q.low[i], c = q.close[i];
        if (!(o > 0 && h > 0 && l > 0 && c > 0) || h < l) continue;
        const k = 10 ** (c < 100 ? dec : 2);
        b.push([ts[i], Math.round(o * k) / k, Math.round(h * k) / k, Math.round(l * k) / k, Math.round(c * k) / k, q.volume[i] || 0]);
      }
      if (b.length > 5) return reply({ t: Date.now(), s: id, f: url.searchParams.get('f') || 'd1', b }, f[2]);
    } catch (e) { last = e; }
  }
  return fail('No price data right now' + (last ? ': ' + last.message : ''));
};
