// Market headlines from Finnhub (general + crypto), merged and trimmed.
import { reply, fail, getJson } from './_lib.mjs';
export default async () => {
  const key = process.env.FH_KEY;
  if (!key) return fail('FH_KEY is not set', 500);
  try {
    const parts = await Promise.allSettled(['general', 'crypto'].map((c) => getJson('https://finnhub.io/api/v1/news?category=' + c + '&token=' + key)));
    let all = [];
    for (const p of parts) if (p.status === 'fulfilled' && Array.isArray(p.value)) all = all.concat(p.value);
    if (!all.length) return fail('Finnhub returned no headlines');
    const seen = new Set();
    const items = all.sort((a, b) => b.datetime - a.datetime).filter((n) => n.headline && !seen.has(n.id) && seen.add(n.id)).slice(0, 120)
      .map((n) => ({ id: n.id, datetime: n.datetime, headline: n.headline, summary: String(n.summary || '').slice(0, 300), source: n.source, url: n.url }));
    return reply({ t: Date.now(), items }, 60);
  } catch (e) { return fail('Finnhub: ' + e.message); }
};
