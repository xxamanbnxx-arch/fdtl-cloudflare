// FDTL.AI on Cloudflare: serves the page, the live-data endpoints and the weekly COT updater from one place.
import { reply, fail } from './api/_lib.mjs';
import { refreshCot } from './api/_cot.mjs';
import calendar from './api/calendar.mjs';
import chart from './api/chart.mjs';
import fx from './api/fx.mjs';
import flowBrief from './api/flow-brief.mjs';
import levels from './api/levels.mjs';
import macro from './api/macro.mjs';
import news from './api/news.mjs';
import pricesTd from './api/prices-td.mjs';
import pricesYf from './api/prices-yf.mjs';

const ROUTES = {
  '/api/calendar': calendar, '/api/chart': chart, '/api/fx': fx, '/api/flow-brief': flowBrief, '/api/levels': levels, '/api/macro': macro,
  '/api/news': news, '/api/prices-td': pricesTd, '/api/prices-yf': pricesYf,
};

async function cot(env) {
  try {
    if (!env.COT) return reply({}, 300);
    const j = await env.COT.get('data', 'json');
    return reply(j || {}, j ? 600 : 300);
  } catch (e) { return fail('store: ' + e.message, 500); }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/$/, '');
    if (request.method === 'POST' && url.pathname === '/') return new Response('ok'); // old form post, not needed here
    const handler = path === '/api/cot' ? () => cot(env) : ROUTES[path];
    if (!handler) return env.ASSETS.fetch(request);
    if (request.method !== 'GET') return fail('GET only', 405);
    const cache = caches.default, key = new Request(url.origin + path + (path === '/api/chart' ? url.search : ''), { method: 'GET' });
    const hit = await cache.match(key);
    if (hit) return hit;
    const res = await handler(env, url);
    if (res.status === 200) ctx.waitUntil(cache.put(key, res.clone()));
    return res;
  },

  // Runs Friday, Saturday and Monday every hour. Does nothing when there is no new CFTC release.
  async scheduled(event, env, ctx) {
    if (!env.COT) { console.log('COT storage not connected yet'); return; }
    let j = await env.COT.get('data', 'json');
    if (!j) {
      const r = await env.ASSETS.fetch(new Request('https://assets.local/cot-data.json'));
      if (!r.ok) throw new Error('Could not load the starting COT data');
      j = await r.json();
    }
    const res = await refreshCot(j);
    if (res.added) await env.COT.put('data', JSON.stringify(j));
    console.log('COT update:', JSON.stringify(res));
  },
};
