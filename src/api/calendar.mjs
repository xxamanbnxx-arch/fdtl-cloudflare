// Economic calendar. Tries the live feed first so new results (the Actual column) show within a minute.
// If the live feed refuses us, it serves calendar.json, which a GitHub job refreshes every 3 hours.
import { reply, fail, UA } from './_lib.mjs';
const PRE = { '$': '$', '¥': '¥', '£': '£', 'NZ$': 'NZ$', 'C$': 'C$', 'A$': 'A$', CHF: 'CHF ' };
function fmt(v, unit, scale) {
  if (v === null || v === undefined) return '';
  let s = String(Math.round(v * 1000) / 1000) + (scale || '');
  if (unit === '%') return s + '%';
  if (PRE[unit]) return PRE[unit] + s;
  return s + (unit ? ' ' + unit : '');
}
const day = (d) => d.toISOString().slice(0, 10);
async function live() {
  const now = Date.now();
  const u = `https://economic-calendar.tradingview.com/events?from=${day(new Date(now - 3 * 864e5))}T00:00:00.000Z&to=${day(new Date(now + 14 * 864e5))}T23:59:59.000Z`;
  const r = await fetch(u, { headers: { origin: 'https://www.tradingview.com', 'user-agent': UA }, cf: { cacheTtl: 60, cacheEverything: true } });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const j = await r.json();
  if (!j.result || !j.result.length) throw new Error('empty');
  return j.result.map((e) => ({ title: e.title, country: e.currency || e.country, date: e.date, impact: e.importance === 1 ? 'High' : e.importance === 0 ? 'Medium' : 'Low',
    forecast: fmt(e.forecast, e.unit, e.scale), previous: fmt(e.previous, e.unit, e.scale), actual: fmt(e.actual, e.unit, e.scale), ticker: e.ticker || '', period: e.period || '' }))
    .sort((a, b) => (a.date < b.date ? -1 : 1));
}
async function saved(env) {
  const r = await env.ASSETS.fetch(new Request('https://assets.local/calendar.json'));
  if (!r.ok) throw new Error('no saved copy');
  const j = await r.json();
  if (!j || !Array.isArray(j.items) || !j.items.length) throw new Error('empty copy');
  return j;
}
export default async (env) => {
  try {
    const items = await live();
    // add the Forex Factory events the saved copy carries (the live feed does not have them)
    try { const j = await saved(env); const from = items[0] ? items[0].date : ''; for (const x of j.items) if ((x.src === 'ff' || x.src === 'derived' || x.src === 'official') && x.date >= from) items.push(x); items.sort((a, b) => (a.date < b.date ? -1 : 1)); } catch (e) {}
    return reply({ t: Date.now(), items, src: 'live' }, 60);
  } catch (e) {}
  try {
    const r = await env.ASSETS.fetch(new Request('https://assets.local/calendar.json'));
    if (r.ok) { const j = await r.json(); if (j && Array.isArray(j.items) && j.items.length) return reply({ ...j, src: 'saved' }, 300); }
  } catch (e) {}
  return fail('Calendar feed unavailable');
};
