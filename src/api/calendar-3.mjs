// Economic calendar. A scheduled GitHub job saves the feed into calendar.json every 3 hours
// (the free feed refuses cloud servers, GitHub it accepts). If that file is missing we try the feed directly.
import { reply, fail, UA } from './_lib.mjs';
export default async (env) => {
  try {
    const r = await env.ASSETS.fetch(new Request('https://assets.local/calendar.json'));
    if (r.ok) { const j = await r.json(); if (j && Array.isArray(j.items) && j.items.length) return reply(j, 900); }
  } catch (e) {}
  try {
    const r = await fetch('https://nfs.faireconomy.media/ff_calendar_thisweek.json', { headers: { 'user-agent': UA } });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const items = (await r.json()).filter((e) => e.date && e.title).map((e) => ({ title: e.title, country: e.country, date: e.date, impact: e.impact, forecast: e.forecast || '', previous: e.previous || '' }));
    if (items.length) return reply({ t: Date.now(), items }, 900);
  } catch (e) { return fail('Calendar feed unavailable: ' + e.message); }
  return fail('Calendar feed unavailable');
};
