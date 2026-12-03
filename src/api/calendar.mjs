// This week's and next week's economic calendar (free community feed).
// Keeps the last good copy in storage so a refused request never empties the page.
import { reply, fail, UA } from './_lib.mjs';
async function grab(u) {
  const r = await fetch(u, { headers: { 'user-agent': UA, accept: 'application/json' }, cf: { cacheTtl: 1800, cacheEverything: true } });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const j = await r.json();
  if (!Array.isArray(j)) throw new Error('not a list');
  return j;
}
export default async (env) => {
  const urls = ['https://nfs.faireconomy.media/ff_calendar_thisweek.json', 'https://nfs.faireconomy.media/ff_calendar_nextweek.json'];
  const parts = await Promise.allSettled(urls.map(grab));
  let all = [];
  for (const p of parts) if (p.status === 'fulfilled') all = all.concat(p.value);
  if (all.length) {
    const items = all.filter((e) => e.date && e.title).map((e) => ({ title: e.title, country: e.country, date: e.date, impact: e.impact, forecast: e.forecast || '', previous: e.previous || '' }));
    const body = { t: Date.now(), items };
    try { if (env && env.COT) await env.COT.put('calendar', JSON.stringify(body)); } catch (e) {}
    return reply(body, 1800);
  }
  try { const old = env && env.COT && await env.COT.get('calendar', 'json'); if (old && old.items) return reply(old, 300); } catch (e) {}
  return fail('Calendar feed unavailable: ' + parts.map((p) => (p.reason && p.reason.message) || '?').join(', '));
};
