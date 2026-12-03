// This week's and next week's economic calendar (free community feed).
import { reply, fail, getJson, UA } from './_lib.mjs';
export default async () => {
  const urls = ['https://nfs.faireconomy.media/ff_calendar_thisweek.json', 'https://nfs.faireconomy.media/ff_calendar_nextweek.json'];
  const parts = await Promise.allSettled(urls.map((u) => getJson(u, { headers: { 'user-agent': UA } }, 9000)));
  let all = [];
  for (const p of parts) if (p.status === 'fulfilled' && Array.isArray(p.value)) all = all.concat(p.value);
  if (!all.length) return fail('Calendar feed unavailable');
  const items = all.filter((e) => e.date && e.title).map((e) => ({ title: e.title, country: e.country, date: e.date, impact: e.impact, forecast: e.forecast || '', previous: e.previous || '' }));
  return reply({ t: Date.now(), items }, 1800);
};
