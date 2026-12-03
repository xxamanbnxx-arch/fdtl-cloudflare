// Gold and Bitcoin from Twelve Data, plus ETF stand-ins for the indices and oil (used only if Yahoo is down).
// The key lives in the Netlify setting TD_KEY and is never sent to the browser.
import { reply, fail, getJson } from './_lib.mjs';
const SYM = { Gold: 'XAU/USD', BTC: 'BTC/USD', US100: 'QQQ', US500: 'SPY', US30: 'DIA', Oil: 'USO' };
export default async () => {
  const key = process.env.TD_KEY;
  if (!key) return fail('TD_KEY is not set', 500);
  try {
    const j = await getJson('https://api.twelvedata.com/quote?symbol=' + encodeURIComponent(Object.values(SYM).join(',')) + '&apikey=' + key);
    const out = {};
    for (const [k, s] of Object.entries(SYM)) {
      const q = j[s];
      const c = q && parseFloat(q.close), p = q && parseFloat(q.previous_close);
      if (c > 0) out[k] = { c, p: p > 0 ? p : c, s: k === 'Gold' || k === 'BTC' ? null : s };
    }
    if (!Object.keys(out).length) return fail('Twelve Data returned no prices (limit reached?)');
    return reply({ t: Date.now(), m: out }, 900);
  } catch (e) { return fail('Twelve Data: ' + e.message); }
};
