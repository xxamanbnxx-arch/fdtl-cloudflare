// Adds new weekly CFTC releases to the COT data set. Source: CFTC public reporting API, futures only.
const URL_BASE = 'https://publicreporting.cftc.gov/resource/';
const DS = { tff: 'gpe5-46if', dis: '72hh-3qpy', leg: '6dca-aqww' };
const F = {
  tff: [['lev_money_positions_long', 'lev_money_positions_short'], ['asset_mgr_positions_long', 'asset_mgr_positions_short'],
        ['dealer_positions_long_all', 'dealer_positions_short_all'], ['other_rept_positions_long', 'other_rept_positions_short'],
        ['nonrept_positions_long_all', 'nonrept_positions_short_all']],
  dis: [['m_money_positions_long_all', 'm_money_positions_short_all'], ['prod_merc_positions_long', 'prod_merc_positions_short'],
        ['swap_positions_long_all', 'swap__positions_short_all'], ['other_rept_positions_long', 'other_rept_positions_short'],
        ['nonrept_positions_long_all', 'nonrept_positions_short_all']],
  leg: [['noncomm_positions_long_all', 'noncomm_positions_short_all'], ['comm_positions_long_all', 'comm_positions_short_all'],
        ['nonrept_positions_long_all', 'nonrept_positions_short_all']],
};

async function pull(kind, codes, after, fetchFn) {
  const sel = ['report_date_as_yyyy_mm_dd', 'cftc_contract_market_code', 'open_interest_all', ...F[kind].flat()].join(',');
  const where = `cftc_contract_market_code in (${codes.map((c) => `'${c}'`).join(',')}) AND report_date_as_yyyy_mm_dd > '${after}T00:00:00.000'`;
  const by = {};
  for (let off = 0; ; off += 20000) {
    const u = new URL(URL_BASE + DS[kind] + '.json');
    u.searchParams.set('$select', sel); u.searchParams.set('$where', where);
    u.searchParams.set('$order', 'report_date_as_yyyy_mm_dd'); u.searchParams.set('$limit', '20000'); u.searchParams.set('$offset', String(off));
    const r = await fetchFn(u.toString());
    if (!r.ok) throw new Error('CFTC ' + kind + ' HTTP ' + r.status);
    const rows = await r.json();
    if (!Array.isArray(rows)) throw new Error('CFTC ' + kind + ' error');
    for (const x of rows) (by[x.cftc_contract_market_code] ||= {})[x.report_date_as_yyyy_mm_dd.slice(0, 10)] = x;
    if (rows.length < 20000) return by;
  }
}

// Returns { added, asof }. Mutates j. Throws (and changes nothing useful) if anything is inconsistent.
export async function refreshCot(j, fetchFn = fetch) {
  const mk = j.markets;
  const start = mk.map((x) => x.d[x.d.length - 1]).sort()[0];
  const codes = mk.map((x) => x.code);
  const [tff, dis, leg] = await Promise.all(['tff', 'dis', 'leg'].map((k) => pull(k, codes, start, fetchFn)));
  const src = { tff, dis, leg };
  const copy = JSON.parse(JSON.stringify(mk));
  let added = 0;
  for (const x of copy) {
    const nat = src[x.rep][x.code] || {}, lg = src.leg[x.code] || {};
    for (const d of Object.keys(nat).filter((d) => lg[d]).sort()) {
      if (d <= x.d[x.d.length - 1]) continue;
      const r = nat[d], l = lg[d];
      x.d.push(d); x.oi.push(parseInt(r.open_interest_all, 10));
      F[x.rep].forEach(([a, b], gi) => { x.g[gi][0].push(parseInt(r[a], 10)); x.g[gi][1].push(parseInt(r[b], 10)); });
      F.leg.forEach(([a, b], gi) => { x.leg.g[gi][0].push(parseInt(l[a], 10)); x.leg.g[gi][1].push(parseInt(l[b], 10)); });
      added++;
    }
    const n = x.d.length;
    const ok = x.oi.length === n && x.g.every(([a, b]) => a.length === n && b.length === n) && x.leg.g.every(([a, b]) => a.length === n && b.length === n)
      && x.g.every(([a, b]) => a.concat(b).every(Number.isFinite)) && x.oi.every(Number.isFinite);
    if (!ok) throw new Error('Inconsistent data for ' + x.n);
  }
  if (!added) return { added: 0, asof: j.asof };
  j.markets = copy;
  j.asof = copy.map((x) => x.d[x.d.length - 1]).sort().pop();
  return { added, asof: j.asof };
}
