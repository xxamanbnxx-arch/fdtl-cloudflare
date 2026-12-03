// Real Nasdaq-100, S&P 500, Dow and WTI oil levels from Yahoo Finance (unofficial source, so the page keeps a fallback).
import { reply, fail, getJson, UA } from './_lib.mjs';
const SYM = { US100: '^NDX', US500: '^GSPC', US30: '^DJI', Oil: 'CL=F' };
export default async () => {
  const out = {};
  await Promise.all(Object.entries(SYM).map(async ([k, s]) => {
    for (const host of ['query1', 'query2']) {
      try {
        const j = await getJson(`https://${host}.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(s)}?range=1d&interval=1d`, { headers: { 'user-agent': UA } }, 8000);
        const m = j.chart.result[0].meta;
        if (m.regularMarketPrice > 0) { out[k] = { c: m.regularMarketPrice, p: m.chartPreviousClose || m.regularMarketPrice }; return; }
      } catch (e) { /* try the next host */ }
    }
  }));
  if (!Object.keys(out).length) return fail('Yahoo returned no prices');
  return reply({ t: Date.now(), m: out }, 60);
};
