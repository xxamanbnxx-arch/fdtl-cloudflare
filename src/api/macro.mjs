// Day change of ETFs that track Treasury bonds, the dollar and volatility, from Finnhub.
import { reply, fail, getJson } from './_lib.mjs';
const SYM = { Y10: 'IEF', DXY: 'UUP', VIX: 'VIXY' };
export default async () => {
  const key = process.env.FH_KEY;
  if (!key) return fail('FH_KEY is not set', 500);
  try {
    const out = {};
    await Promise.all(Object.entries(SYM).map(async ([k, s]) => {
      const q = await getJson('https://finnhub.io/api/v1/quote?symbol=' + s + '&token=' + key);
      if (q.c > 0 && q.pc > 0) out[k] = { s, c: q.c, p: q.pc };
    }));
    if (Object.keys(out).length < 3) return fail('Finnhub returned incomplete macro data');
    return reply({ t: Date.now(), m: out }, 300);
  } catch (e) { return fail('Finnhub: ' + e.message); }
};
