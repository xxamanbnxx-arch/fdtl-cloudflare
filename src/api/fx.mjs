// Day change of the eight major currencies, from seven USD pairs (Yahoo Finance).
import { reply, fail, getJson, UA } from './_lib.mjs';
const SYM = { EUR: 'EURUSD=X', GBP: 'GBPUSD=X', AUD: 'AUDUSD=X', NZD: 'NZDUSD=X', JPY: 'USDJPY=X', CAD: 'USDCAD=X', CHF: 'USDCHF=X' };
export default async () => {
  const out = {};
  await Promise.all(Object.entries(SYM).map(async ([k, s]) => {
    for (const host of ['query1', 'query2']) {
      try {
        const j = await getJson(`https://${host}.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(s)}?range=1d&interval=1d`, { headers: { 'user-agent': UA } }, 8000);
        const m = j.chart.result[0].meta;
        if (m.regularMarketPrice > 0 && m.chartPreviousClose > 0) { out[k] = { c: m.regularMarketPrice, p: m.chartPreviousClose }; return; }
      } catch (e) { /* next host */ }
    }
  }));
  if (Object.keys(out).length < 7) return fail('Yahoo returned incomplete currency data');
  return reply({ t: Date.now(), m: out }, 120);
};
