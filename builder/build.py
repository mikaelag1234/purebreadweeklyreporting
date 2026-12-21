#!/usr/bin/env python3
"""Builds a static copy of the Purebread Head Office Weekly Reporting dashboard.

Ports the dashboard's own calcs (store_rank, store_total, store_trend, prod_week,
tagged, itemGoals, nitro_stores, campaign_now, campaign_share) to Python and
renders one self-contained index.html.

Inputs (in data/): store_daily.json, targets.json, labour.json, goals.json,
shopify.json ({day: [net_sales, orders]}), campaign_items.json, and optionally
wins.json / actions.json (rows from the Google Sheet import).
Usage: build.py TODAY_YYYY-MM-DD OUT_DIR
"""
import base64, datetime as D, html, json, os, re, sys

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
load = lambda n, d=None: json.load(open(os.path.join(DATA, n))) if os.path.exists(os.path.join(DATA, n)) else d

TODAY = sys.argv[1] if len(sys.argv) > 1 else D.date.today().isoformat()
OUT = sys.argv[2] if len(sys.argv) > 2 else '.'

def add(s, n): return (D.date.fromisoformat(s) + D.timedelta(days=n)).isoformat()
def mon(s): d = D.date.fromisoformat(s); return (d - D.timedelta(days=d.weekday())).isoformat()
def days_between(a, b): return (D.date.fromisoformat(b) - D.date.fromisoformat(a)).days
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
def short(s): d = D.date.fromisoformat(s); return f'{MON[d.month-1]} {d.day}'
DOW = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
def r0(v): return int(round(v)) if v is not None else None
def r1(v): return round(v * 10) / 10 if v is not None else None
def pct(a, b): return r1((a - b) / b * 100) if b else None

# Week logic, same as the dashboard: the week shown is this Monday's week once it has a day in it,
# otherwise last week, running through yesterday.
yesterday = add(TODAY, -1)
this_monday = mon(TODAY)
WK = this_monday if yesterday >= this_monday else add(this_monday, -7)
# After close on Sunday, pass --through-today so the week runs through today.
LAST_DAY = TODAY if '--through-today' in sys.argv and D.date.fromisoformat(TODAY).weekday() == 6 else yesterday
THROUGH = min(add(WK, 6), LAST_DAY)

store_daily = load('store_daily.json')
for r in store_daily: r['day'] = str(r['day'])[:10]
targets = load('targets.json')
labour = load('labour.json')
goals = load('goals.json')
shop = load('shopify.json', {})
items = load('campaign_items.json', [])
wins = load('wins.json', [])
actions = load('actions.json', [])

BURDEN = 0.0507 + 0.02282 + 0.0135
STORES = [('Purebread 5th', 'P5', '5th (P5)'), ('Purebread YVR', 'YVR', 'YVR'), ('Purebread Whistler Village', 'Whistler', 'Whistler Village'),
          ('Purebread Squamish', 'Squamish', 'Squamish'), ('Purebread Broadway', 'Broadway', 'Broadway'),
          ('Purebread Gastown', 'Hastings', 'Gastown (Hastings)'), ('Purebread Function Junction', 'Function', 'Function Junction')]
SEVEN = [s[0] for s in STORES]
PUSH = [s[2] for s in STORES]
lab_amt = lambda r: float(r.get('push_labour') if r.get('push_labour') is not None else (r.get('labour') or 0))

# ---- store_rank
last = max(r['day'] for r in store_daily)
end = THROUGH
if last >= WK and last < end: end = last
n = days_between(WK, end) + 1
LW, LY = add(WK, -7), add(WK, -364)
inR = lambda d, s: s <= d <= add(s, n - 1)
rank = []
for store, name, push in STORES:
    s = slw = sly = 0.0; o = olw = oly = 0; t = 0.0; lab = 0.0; ld = set()
    for r in store_daily:
        if r['store'] != store: continue
        if inR(r['day'], WK): s += r['net_sales']; o += r['orders']
        elif inR(r['day'], LW): slw += r['net_sales']; olw += r['orders']
        elif inR(r['day'], LY): sly += r['net_sales']; oly += r['orders']
    for r in targets:
        if r['store'] == store and inR(r['date'], WK): t += float(r['target'] or 0)
    for r in labour:
        if r['location'] == push and inR(r['date'], WK): lab += lab_amt(r); ld.add(r['date'])
    sL = sum(r['net_sales'] for r in store_daily if r['store'] == store and inR(r['day'], WK) and r['day'] in ld)
    loaded = lab * (1 + BURDEN) if ld else None
    rank.append(dict(store=store, name=name, sales=r0(s), sales_lw=r0(slw), wow_d=r0(s - slw), wow_p=pct(s, slw),
                     sales_ly=r0(sly), yoy_d=r0(s - sly), yoy_p=pct(s, sly), target=r0(t) if t else None,
                     vs_target_d=r0(s - t) if t else None, vs_target_p=pct(s, t) if t else None,
                     txn=o, txn_lw=olw, txn_ly=oly, txn_wow_p=pct(o, olw), txn_yoy_p=pct(o, oly),
                     labour=r0(loaded) if loaded is not None else None,
                     labour_pct=r1(loaded / sL * 100) if loaded is not None and sL else None,
                     labour_vs_target=r0(loaded - 0.2 * sL) if loaded is not None and sL else None,
                     labour_sales=r0(sL), labour_days=len(ld), days=n))
rank.sort(key=lambda r: -r['sales'])

# ---- store_total
S = lambda k: sum((r[k] or 0) for r in rank)
s, slw, sly, t, o, olw, oly = S('sales'), S('sales_lw'), S('sales_ly'), S('target'), S('txn'), S('txn_lw'), S('txn_ly')
labRows = [r for r in rank if r['labour'] is not None]
labT = sum(r['labour'] for r in labRows); labS = sum(r['labour_sales'] for r in labRows)
total = dict(sales=s, sales_lw=slw, wow_d=s - slw, wow_p=pct(s, slw), sales_ly=sly, yoy_d=s - sly, yoy_p=pct(s, sly),
             target=t or None, vs_target_d=(s - t) if t else None, vs_target_p=pct(s, t) if t else None,
             txn=o, txn_wow=o - olw, txn_yoy=o - oly, txn_wow_p=pct(o, olw), txn_yoy_p=pct(o, oly),
             labour_vs_target=r0(labT - 0.2 * labS) if labRows and labS else None,
             labour=labT if labRows else None, labour_pct=r1(labT / labS * 100) if labRows and labS else None,
             labour_sales=labS, labour_days=max([r['labour_days'] for r in rank] + [0]))

# ---- store_trend (13 weeks)
trend = []
for i in range(12, -1, -1):
    w = add(WK, -7 * i); e = end if i == 0 else add(w, 6)
    nn = days_between(w, e) + 1
    ss = sum(r['net_sales'] for r in store_daily if w <= r['day'] <= e and r['store'] in SEVEN)
    tt = sum(float(r['target'] or 0) for r in targets if w <= r['date'] <= e and r['store'] in SEVEN)
    ll = 0.0; ldd = set()
    for r in labour:
        if w <= r['date'] <= e and r['location'] in PUSH: ll += lab_amt(r); ldd.add(r['date'])
    trend.append(dict(week=w, sales=r0(ss), target=r0(tt) if tt else None,
                      labour_pct=round(ll * (1 + BURDEN) / ss * 1000) / 10 if len(ldd) == nn and ss else None, partial=(i == 0 and nn < 7)))

# ---- prod_week
pend = THROUGH
pn = days_between(WK, pend) + 1
lab = lablw = hrs = 0.0; d1 = set(); d2 = set()
for r in labour:
    if r['location'] != 'Production': continue
    if WK <= r['date'] <= pend: lab += lab_amt(r); hrs += float(r.get('hours') or 0); d1.add(r['date'])
    elif LW <= r['date'] <= add(LW, pn - 1): lablw += lab_amt(r); d2.add(r['date'])
L = lab * (1 + BURDEN) if d1 else None
Llw = lablw * (1 + BURDEN) if d2 else None
base = total['labour_sales'] if len(d1) == total['labour_days'] and total['labour_sales'] else total['sales']
def shop_sum(a, b, pick=None): return sum(v[0] for d, v in shop.items() if a <= d <= b and (not pick or pick(d)))
sh_s = shop_sum(WK, pend); sh_lw = shop_sum(LW, add(LW, pn - 1)); sh_L = shop_sum(WK, pend, lambda d: d in d1)
sh_o = sum(v[1] for d, v in shop.items() if WK <= d <= pend)
prod = dict(sales=total['sales'], vs_target_p=total['vs_target_p'], wow_p=total['wow_p'], vs_target_d=total['vs_target_d'], wow_d=total['wow_d'],
            labour_vs_target=r0(L - 0.15 * base) if L is not None and base else None,
            labour=r0(L) if L is not None else None, hours=r0(hrs) if d1 else None,
            labour_pct=r1(L / base * 100) if L is not None and base else None,
            labour_pct_lw=r1(Llw / total['sales_lw'] * 100) if Llw is not None and total['sales_lw'] else None,
            shop=r0(sh_s), shop_orders=sh_o, shop_wow_d=r0(sh_s - sh_lw), shop_wow_p=pct(sh_s, sh_lw),
            sales_with_shop=r0(total['sales'] + sh_s),
            labour_pct_with_shop=r1(L / (base + sh_L) * 100) if L is not None and base else None)

# ---- Campaigns
matchers = [(re.compile(g['square_match'], re.I), g) for g in goals if g.get('square_match')]
tagged = []
for r in items:
    hit = next((g for rx, g in matchers if rx.search(r['item'] or '')), None)
    tagged.append(dict(week=r['week'], store=r['store'], item=r['item'], campaign=hit['campaign'] if hit else 'Other holiday',
                       plan_item=hit['item'] if hit else '', sales=r['sales'], units=r['units']))

# The holiday menu launched at every store on Dec 1; Purebread 5th started early, on Nov 16.
# Stray holiday sales at other stores before their Dec 1 launch week are left out.
_launch = lambda st: '2026-11-16' if st == 'Purebread 5th' else '2026-11-30'
tagged = [r for r in tagged if not (r['campaign'] in ('Holiday features', 'Holiday drinks') and '2026-11-01' <= r['week'] < _launch(r['store']))]

# Campaign week: the selected week if complete, otherwise the week before.
CW = WK  # campaign tables show the current week, live through today

def phases(g):
    out = []
    for i in (1, 2):
        s_, e_, t_ = g.get(f'p{i}_start'), g.get(f'p{i}_end'), g.get(f'p{i}_goal')
        if s_ and e_ and t_ and float(t_) > 0: out.append((s_, e_, float(t_)))
    return out
def exp_(g, d):
    tot = 0.0
    for s_, e_, t_ in phases(g):
        dd = days_between(s_, e_) + 1
        done = min(dd, max(0, days_between(s_, d) + 1))
        tot += t_ * done / dd
    return tot

def item_goals(campaigns, total_label):
    wk = CW; end_, prev, lw = min(add(wk, 6), TODAY), add(wk, -1), add(wk, -7)
    gs = [g for g in goals if g['campaign'] in campaigns]
    def mk(label, lst, in_total):
        starts = sorted(g['p1_start'] for g in lst if g.get('p1_start'))
        sw = mon(starts[0] if starts else wk)
        names = [g['item'] for g in lst]
        dg = float(lst[0].get('daily_goal') or 0) if len(lst) == 1 else 0
        if dg:
            startD = lst[0].get('p1_start') or '2026-12-14'
            first = mon(startD); on = first <= wk
            tdu = ts = u2 = s2 = l2 = 0.0; st2 = set()
            for r in tagged:
                if r['plan_item'] not in names: continue
                if on and first <= r['week'] <= wk: tdu += r['units']; ts += r['sales']
                if r['week'] == wk:
                    u2 += r['units']; s2 += r['sales']
                    if r['units'] > 0: st2.add(r['store'])
                elif r['week'] == lw: l2 += r['sales']
            g = dg * (days_between(first, end_) + 1) if on else dg * 7
            pc = r1(tdu / g * 100)
            return dict(item=label, where=('Starts ' + short(startD)) if not on else (list(st2)[0] + ' only' if len(st2) == 1 else (f'{len(st2)} stores' if st2 else 'Not sold this week')),
                        goal=g, to_date=r0(tdu), to_date_sales=r0(ts), pct=pc, expected=g if on else 0, gap=r0(tdu - g) if on else 0,
                        status=('Starts ' + short(startD)) if not on else ('Ahead' if pc >= 100 else 'Slightly behind' if pc >= 80 else 'Behind'),
                        wk_units=r0(u2), wk_target=dg * 7, wk_sales=r0(s2), wow_d=r0(s2 - l2), wow_p=pct(s2, l2), total=in_total)
        toDate = toDateS = u = s_ = slw_ = 0.0; st = set()
        for r in tagged:
            if r['plan_item'] not in names: continue
            if sw <= r['week'] <= wk: toDate += r['units']; toDateS += r['sales']
            if r['week'] == wk:
                u += r['units']; s_ += r['sales']
                if r['units'] > 0: st.add(r['store'])
            elif r['week'] == lw: slw_ += r['sales']
        goalSum = sum(float(g.get('goal') or 0) for g in lst); goal = goalSum if goalSum > 0 else None
        expected = sum(exp_(g, end_) for g in lst) if goal else None
        wkT = sum(exp_(g, end_) - exp_(g, prev) for g in lst) if goal else None
        pace = r1(toDate / expected * 100) if expected else None
        return dict(item=label, where=list(st)[0] + ' only' if len(st) == 1 else (f'{len(st)} stores' if st else 'Not sold this week'),
                    goal=goal, to_date=r0(toDate), to_date_sales=r0(toDateS), pct=r1(toDate / goal * 100) if goal else None,
                    expected=r0(expected) if expected is not None else None, gap=r0(toDate - expected) if expected is not None else None,
                    status='No goal set' if not goal else 'Not started' if wk < sw else 'Ahead' if pace >= 100 else 'Slightly behind' if pace >= 80 else 'Behind',
                    wk_units=r0(u), wk_target=r0(wkT) if wkT is not None else None, wk_sales=r0(s_), wow_d=r0(s_ - slw_), wow_p=pct(s_, slw_), total=in_total)
    rows = [mk(g['item'], [g], False) for g in gs]
    if total_label: rows.append(mk(total_label, gs, True))
    return rows

drinks = item_goals(['Holiday drinks'], 'All holiday drinks')
features = item_goals(['Holiday features'], 'All holiday features')
soup = [dict(r, item='Roasted Tomato Soup') for r in item_goals(['Soup'], None)]

NITRO_STORES = [dict(store='Purebread 5th', name='Purebread E 5th', launch='2026-11-16', weekday=0, weekend=0),
                # Whistler goals (Dec 20): Goal 1, 200 a week through Dec 31; Goal 2, 300 a week through Jan 31. Spread evenly by day.
                dict(store='Purebread Whistler Village', name='Purebread Whistler Village', launch='2026-12-15', weekday=0, weekend=0,
                     weekly=[('2026-12-31', 200), ('2027-01-31', 300), ('2099-12-31', 300)])]
def nitro_goal(s_, frm, to):
    if not s_['launch'] or (not s_['weekday'] and not s_.get('weekly')): return None
    tot = 0; d = s_['launch'] if frm < s_['launch'] else frm
    while d <= to:
        if s_.get('weekly'):
            tot += next(per for until, per in s_['weekly'] if d <= until) / 7
        else:
            tot += s_['weekend'] if D.date.fromisoformat(d).weekday() >= 5 else s_['weekday']
        d = add(d, 1)
    return round(tot)
nitro = []
wk = CW; nend, nlw = min(add(wk, 6), TODAY), add(wk, -7)
for s_ in NITRO_STORES:
    rows = [r for r in tagged if r['campaign'] == 'Nitro' and r['store'] == s_['store']]
    launch = s_['launch']; lmon = mon(launch)
    u = sa = wu = ws = ls = 0.0
    for r in rows:
        if lmon <= r['week'] <= wk: u += r['units']; sa += r['sales']
        if r['week'] == wk: wu += r['units']; ws += r['sales']
        elif r['week'] == nlw: ls += r['sales']
    started = launch <= nend
    lwg = nitro_goal(s_, launch, add(lmon, 6))
    goal = nitro_goal(s_, launch, nend) if started else lwg
    wkGoal = nitro_goal(s_, wk, nend) if started else lwg
    stS = sum(x['net_sales'] for x in store_daily if x['store'] == s_['store'] and wk <= x['day'] <= nend)
    nitro.append(dict(store=s_['name'], launch=short(launch),
                      status=('Launches ' + short(launch)) if not started else ('—' if goal is None else 'Ahead' if u >= goal else 'Slightly behind' if u >= goal * 0.8 else 'Behind'),
                      to_date_units=r0(u) if started else None, to_date_sales=r0(sa) if started else None, goal=goal,
                      gap=None if goal is None or not started else r0(u - goal), pct=r1(u / goal * 100) if goal and started else None,
                      wk_units=r0(wu) if started else None, wk_target=wkGoal or None, wk_sales=r0(ws) if started else None,
                      wow_d=r0(ws - ls) if started else None, wow_p=pct(ws, ls) if started else None,
                      share_of_store=r1(ws / stS * 100) if started and stS else None))

# campaign_now (Sales to Date)
now = {}
for c in ['Holiday drinks', 'Holiday features', 'Nitro', 'Soup']:
    st = sorted(g['p1_start'] for g in goals if g['campaign'] == c and g.get('p1_start'))
    sw = mon(st[0]) if st else '0000-00-00'
    now[c] = (sum(r['sales'] for r in tagged if r['campaign'] == c and r['week'] >= sw), sum(r['units'] for r in tagged if r['campaign'] == c and r['week'] >= sw))
for s_ in NITRO_STORES:
    now['Nitro ' + s_['name']] = (sum(r['sales'] for r in tagged if r['campaign'] == 'Nitro' and r['store'] == s_['store'] and r['week'] >= mon(s_['launch'])),
                                  sum(r['units'] for r in tagged if r['campaign'] == 'Nitro' and r['store'] == s_['store'] and r['week'] >= mon(s_['launch'])))

# campaign_share
lastWk = add(mon(add(last, 1)), -7)
storeWeek = {}
for r in store_daily: k = (r['store'], mon(r['day'])); storeWeek[k] = storeWeek.get(k, 0) + r['net_sales']
def start_of(c, d):
    st = sorted(g['p1_start'] for g in goals if g['campaign'] == c and g.get('p1_start')); return st[0] if st else d
def share(camp, store, launch):
    sw = mon(launch)
    if sw > lastWk: return f'Share of sales shows after the first full week (from {short(launch)})'
    item_w, sold = {}, {}
    for r in tagged:
        if r['campaign'] != camp or (store and r['store'] != store) or r['week'] < sw or r['week'] > lastWk: continue
        item_w[r['week']] = item_w.get(r['week'], 0) + r['sales']
        if r['units'] > 0: sold.setdefault(r['week'], set()).add(r['store'])
    ti = ts = 0.0; w = sw
    while w <= lastWk:
        ti += item_w.get(w, 0); ts += sum(storeWeek.get((st_, w), 0) for st_ in sold.get(w, ())); w = add(w, 7)
    if not ts: return 'No sales yet'
    where = ('at ' + ('E 5th' if store == 'Purebread 5th' else store.replace('Purebread ', ''))) if store else 'at the stores selling it'
    return f'{fmt_pct(r1(ti / ts * 100))} of sales {where}, {short(sw)} to {short(add(lastWk, 6))}'

# ---- Formatting
def grp(v, d): return f'{abs(v):,.{d}f}'
def fmt_money(v): return 'n/a' if v is None else ('-' if v < 0 else '') + '$' + grp(v, 0)
def fmt_smoney(v): return 'n/a' if v is None else ('+' if v > 0 else '-' if v < 0 else '') + '$' + grp(v, 0)
def fmt_pct(v): return 'n/a' if v is None else grp(v, 1) + '%'
def fmt_spct(v): return 'n/a' if v is None else ('+' if v > 0 else '-' if v < 0 else '') + grp(v, 1) + '%'
def fmt_num(v): return 'n/a' if v is None else ('-' if v < 0 else '') + grp(v, 0)
def fmt_snum(v): return 'n/a' if v is None else ('+' if v > 0 else '-' if v < 0 else '') + grp(v, 0)
F = dict(money=fmt_money, smoney=fmt_smoney, pct=fmt_pct, spct=fmt_spct, num=fmt_num, snum=fmt_snum, text=lambda v: '' if v is None else str(v))
e = html.escape
def tone(v, good='up'):
    if v is None or v == 0 or not good or good == 'dash': return ''
    better = v < 0 if good == 'down' else v > 0
    return ' class="up"' if better else ' class="down"'
def val(v, fmt, good=None, blank=False):
    if v is None and blank: return '<span></span>'
    return f'<span{tone(v, good)}>{e(F[fmt](v))}</span>'

shop_line = ''
sales_line = val(total['wow_p'], 'spct', 'up') + ' vs the week before (' + val(total['wow_d'], 'smoney', 'up') + ')'

def stat(label, big, note): return f'<div class="stat"><span class="stat-l">{label}</span><span class="stat-v">{big}</span><span class="stat-n">{note}</span></div>'

end_d = D.date.fromisoformat(end)
week_sub = (f'Monday {short(WK)} to Sunday {short(add(WK, 6))}' +
            (f', through {DOW[end_d.weekday()]} {short(end)} so far. Every comparison uses the same days, and targets are scaled to match.'
             if end < add(WK, 6) else '. Compared with the week before and the same week last year.'))

# Revenue tab
rev = []
rev.append('<section class="sec"><h2>How the week went</h2><p class="lede">All seven stores together, against the sales target, the week before and the same week last year, on the same days. Labour includes vacation pay plus employer CPP, EI and WCB, against the 20% store target.</p><div class="stats">')
rev.append(stat('Sales', fmt_money(total['sales']), sales_line))
rev.append(stat('Against target', val(total['vs_target_p'], 'spct', 'up'), val(total['vs_target_d'], 'smoney', 'up') + ' vs ' + fmt_money(total['target'])))
rev.append(stat('vs last year', val(total['yoy_p'], 'spct', 'up'), val(total['yoy_d'], 'smoney', 'up') + ' vs ' + fmt_money(total['sales_ly'])))
rev.append(stat('Store labour', fmt_pct(total['labour_pct']), fmt_money(total['labour']) + ' loaded labour, ' + val(total['labour_vs_target'], 'smoney', 'down') + ' vs the 20% target'))
rev.append(stat('Guest transactions', fmt_num(total['txn']), val(total['txn_wow_p'], 'spct', 'up') + ' (' + val(total['txn_wow'], 'snum', 'up') + ') vs the week before, ' + val(total['txn_yoy_p'], 'spct', 'up') + ' (' + val(total['txn_yoy'], 'snum', 'up') + ') vs last year'))
rev.append('</div></section>')

# store bars
rev.append('<section class="sec"><h2>Store by store</h2><p class="lede">The bar fills to each store\'s target to date; the line marks 100%. Ranked by sales.</p><div class="bars">')
rev.append('<div class="brow bhead"><span>Store</span><span>Sales</span><span>To target</span><span>vs target</span><span>Labour</span></div>')
for r in rank:
    p = (r['sales'] / r['target'] * 100) if r['target'] else 0
    w_ = min(p, 125) / 125 * 100
    rev.append(f'<div class="brow"><span class="bname">{e(r["name"])}</span><span><b>{fmt_money(r["sales"])}</b><small>of {fmt_money(r["target"])}</small></span>'
               f'<span class="track"><i style="width:{w_:.1f}%"></i><em></em></span><span class="bpct">{val(r["vs_target_p"], "spct", "up")}<small class="bsub">{val(r["vs_target_d"], "smoney", "up")}</small></span>'
               f'<span class="bpct"><span{tone(None if r["labour_pct"] is None else 20 - r["labour_pct"])}>{fmt_pct(r["labour_pct"])}</span><small class="bsub">{val(r["labour_vs_target"], "smoney", "down") + " vs 20%" if r["labour_vs_target"] is not None else ""}</small></span></div>')
rev.append('</div></section>')

# detail table
cols = [('Store', 'name', 'text', None), ('Sales', 'sales', 'money', None), ('Week before', 'sales_lw', 'money', None), ('Change $', 'wow_d', 'smoney', 'up'),
        ('Change %', 'wow_p', 'spct', 'up'), ('Last year', 'sales_ly', 'money', None), ('vs last year $', 'yoy_d', 'smoney', 'up'), ('vs last year %', 'yoy_p', 'spct', 'up'),
        ('Target', 'target', 'money', None), ('vs target $', 'vs_target_d', 'smoney', 'up'), ('vs target %', 'vs_target_p', 'spct', 'up'),
        ('Transactions', 'txn', 'num', None), ('Labour $', 'labour', 'money', None), ('Labour %', 'labour_pct', 'pct', None)]
def table(cols, rows, total_row=None, cls='detail'):
    h = [f'<div class="scroll"><table class="{cls}"><thead><tr>']
    h += [f'<th class="{"name" if i == 0 else ""}">{e(c[0])}</th>' for i, c in enumerate(cols)]
    h.append('</tr></thead><tbody>')
    for r in rows + ([total_row] if total_row else []):
        h.append('<tr class="total">' if (r is total_row or r.get('total')) else '<tr>')
        for i, (lab_, k, f, g) in enumerate(cols):
            v = r.get(k)
            h.append(f'<td class="{"name" if i == 0 else ""}">' + (e(str(v)) if f == 'text' else (val(v, f, g) if v is not None else ('—' if g == 'dash' else ''))) + '</td>')
        h.append('</tr>')
    h.append('</tbody></table></div>')
    return ''.join(h)
trow = dict(total, name='All seven stores')
rev.append('<section class="sec"><h2>The detail</h2><p class="lede">Each store\'s week next to the week before and the same Monday to Sunday week last year, compared on the same days.</p>')
rev.append(table(cols, rank, trow))
rev.append('</section>')

# week by week chart (SVG)
W_, H_, ml, mb, mt = 960, 260, 56, 40, 14
mx = max([x['sales'] for x in trend] + [x['target'] or 0 for x in trend]) * 1.1 or 1
bw = (W_ - ml - 10) / len(trend)
svg = [f'<svg viewBox="0 0 {W_} {H_}" class="chart" role="img" aria-label="Seven store sales and target by week">']
for k in range(5):
    yv = mx * k / 4; y = H_ - mb - (H_ - mb - mt) * k / 4
    svg.append(f'<line x1="{ml}" x2="{W_-10}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/><text x="{ml-6}" y="{y+4:.1f}" text-anchor="end" class="ax">${yv/1000:.0f}K</text>')
for i, x in enumerate(trend):
    x0 = ml + i * bw
    th = (x['target'] or 0) / mx * (H_ - mb - mt); sh_ = x['sales'] / mx * (H_ - mb - mt)
    svg.append(f'<rect x="{x0+bw*0.12:.1f}" y="{H_-mb-th:.1f}" width="{bw*0.76:.1f}" height="{th:.1f}" class="tgt"/>')
    svg.append(f'<rect x="{x0+bw*0.26:.1f}" y="{H_-mb-sh_:.1f}" width="{bw*0.48:.1f}" height="{sh_:.1f}" class="sal"/>')
    if x['labour_pct'] is not None:
        svg.append(f'<text x="{x0+bw/2:.1f}" y="{H_-mb-max(th, sh_)-5:.1f}" text-anchor="middle" class="lab {"bad" if x["labour_pct"] > 20 else "ok"}">{x["labour_pct"]:.1f}%</text>')
    svg.append(f'<text x="{x0+bw/2:.1f}" y="{H_-mb+16}" text-anchor="middle" class="ax{" on" if i == len(trend)-1 else ""}">{short(x["week"])}{"*" if x["partial"] else ""}</text>')
svg.append('</svg>')
rev.append('<section class="sec"><h2>Week by week</h2><p class="lede">All seven stores, the thirteen weeks up to this one. Labour % shows above each full week.' +
           (' * This week so far.' if trend[-1]['partial'] else '') + '</p>' + ''.join(svg) +
           '<ul class="key"><li><i style="background:#1a1a1a"></i>Sales</li><li><i style="background:#d9d2c1"></i>Target</li><li><i style="background:var(--bad)"></i>Labour over 20%</li><li><i style="background:var(--ok)"></i>Labour at or under 20%</li></ul></section>')

# production
rev.append('<section class="sec"><h2>Production</h2><p class="lede">Production sales are all seven stores\' sales, the same basis Push uses. Labour includes vacation pay plus employer CPP, EI and WCB, against the 15% production target.</p><div class="stats">')
rev.append(stat('Sales (7 stores)', fmt_money(prod['sales']), val(prod['vs_target_p'], 'spct', 'up') + ' (' + val(prod['vs_target_d'], 'smoney', 'up') + ') vs target, ' + val(prod['wow_p'], 'spct', 'up') + ' (' + val(prod['wow_d'], 'smoney', 'up') + ') vs the week before (with Shopify ' + fmt_money(prod['sales_with_shop']) + ')'))
rev.append(stat('Production labour', fmt_pct(prod['labour_pct']), fmt_money(prod['labour']) + ' loaded, ' + val(prod['labour_vs_target'], 'smoney', 'down') + ' vs the 15% target (week before ' + fmt_pct(prod['labour_pct_lw']) + '; with Shopify ' + fmt_pct(prod['labour_pct_with_shop']) + ')'))
rev.append(stat('Labour hours', fmt_num(prod['hours']), 'From Push'))
rev.append(stat('Shopify sales', fmt_money(prod['shop']), val(prod['shop_wow_p'], 'spct', 'up') + ' vs the week before (' + val(prod['shop_wow_d'], 'smoney', 'up') + '), ' + fmt_num(prod['shop_orders']) + ' orders'))
rev.append('</div></section>')

# Campaign tab
cam = []
show_todate = True
cards = [('Holiday features', 'Holiday features', 'units since Dec 1 (E 5th since Nov 16)', share('Holiday features', None, start_of('Holiday features', '2026-11-16'))),
         ('Holiday drinks', 'Holiday drinks', 'units since Dec 1 (E 5th since Nov 16)', share('Holiday drinks', None, start_of('Holiday drinks', '2026-11-16'))),
         ('Nitro, E 5th', 'Nitro Purebread E 5th', 'units since launch', share('Nitro', 'Purebread 5th', '2026-11-16')),
         ('Nitro, Whistler Village', 'Nitro Purebread Whistler Village', 'units since Dec 15', share('Nitro', 'Purebread Whistler Village', '2026-12-15')),
         ('Roasted Tomato Soup, E 5th', 'Soup', 'units since launch', share('Soup', 'Purebread 5th', start_of('Soup', '2026-12-14')))]
cam.append(f'<div class="todate"><div class="rowhead"><h2 class="h">Sales to Date</h2><span class="tag">Running total through {short(TODAY)}, not a single week</span></div><div class="kpis">')
for lab_, key, unit, sh in cards:
    sv, uv = now.get(key, (0, 0))
    cam.append(f'<div><div class="label">{e(lab_)}</div><div class="big">{fmt_money(sv)}</div><div class="delta">{fmt_num(uv)} {unit}</div><div class="impact">{e(sh)}</div></div>')
cam.append('</div></div>')
cam.append(f'<p class="hint">The tables below report on the week of {short(CW)} to {short(add(CW, 6))}, {add(CW, 6)[:4]}, through {short(TODAY)}; goals are counted through today. Each campaign table shows units sold to date against goal, where we should be by now if sales were spread evenly across the campaign dates, and the selected week against its share of the goal.</p>')
gcols = [('Item', 'item', 'text', None), ('Where this week', 'where', 'text', None), ('Goal units', 'goal', 'num', None), ('Actual units', 'to_date', 'num', None),
         ('% of goal', 'pct', 'pct', None), ('Sales', 'to_date_sales', 'money', None), ('Expected by now', 'expected', 'num', None), ('vs pace', 'gap', 'snum', 'up'),
         ('Status', 'status', 'text', None), ('Units', 'wk_units', 'num', None), ('Target', 'wk_target', 'num', None), ('Sales', 'wk_sales', 'money', None),
         ('WoW $', 'wow_d', 'smoney', 'up'), ('WoW %', 'wow_p', 'spct', 'up')]
def card(title, hint, tbl): return f'<div class="card"><h2 class="h">{e(title)}</h2><p class="hint">{e(hint)}</p>{tbl}</div>'
cam.append(card('Holiday drinks', 'Caramel Brulee Latte and Toasted Marshmallow Mocha, all stores from Dec 1 (Purebread E 5th from Nov 16).', table([('Drink',) + gcols[0][1:]] + gcols[1:], drinks)))
cam.append(card('Holiday features', 'The 11 holiday menu items, all stores from Dec 1 (Purebread E 5th from Nov 16).', table(gcols, features)))
ncols = [('Store', 'store', 'text', None), ('Launch', 'launch', 'text', None), ('Goal units', 'goal', 'num', 'dash'), ('Actual units', 'to_date_units', 'num', None),
         ('% of goal', 'pct', 'pct', None), ('Sales', 'to_date_sales', 'money', None), ('vs goal', 'gap', 'snum', 'up'), ('Status', 'status', 'text', None),
         ('Units', 'wk_units', 'num', None), ('Target', 'wk_target', 'num', 'dash'), ('Sales', 'wk_sales', 'money', None), ('WoW $', 'wow_d', 'smoney', 'up'),
         ('WoW %', 'wow_p', 'spct', 'up'), ('Share of store sales', 'share_of_store', 'pct', None)]
cam.append(card('Nitro Salted Brown Butter Oat Latte', 'Purebread E 5th launched Nov 16 and shows what the drink is pulling. Whistler Village launched Tue Dec 15. Its goals: Goal 1, 200 Nitros a week (about 30 a day) by Dec 31, adding about $1,580 a week to the coffee bar for about $9,750 (+19% on the $8,174 weekly baseline). Goal 2, 300 a week (about 45 a day) by Jan 31, adding about $2,370 for about $10,540 (+29%). Baseline is average weekly Coffee and Specialty Beverages sales, Nov 16 to Dec 13; added sales assume about $7.90 a Nitro. Goal units spread each week\'s goal evenly by day.', table(ncols, nitro)))
cam.append(card('Roasted Tomato Soup', 'Purebread E 5th only, starting Mon Dec 14. Goal units use the target of 30 a day (210 a week), with a floor of 20 and a stretch of 45 a day, set against P5\'s 48 sandwiches a day.', table(gcols, soup)))

# Highlights tab: sales wins for the week
hl = []
_dt = next((r for r in drinks if r.get('total')), None)
if _dt and _dt['goal']: hl.append(dict(key='drinks', label='Holiday drinks', big=fmt_pct(_dt['pct']), sub=f"of the season goal: {fmt_num(_dt['to_date'])} sold against {fmt_num(_dt['goal'])} ({fmt_money(_dt['to_date_sales'])}). Caramel Brulee Latte and Toasted Marshmallow Mocha", good=_dt['pct'] >= 100, prog=_dt['pct'] / 100))
_sh = share('Nitro', 'Purebread 5th', '2026-11-16'); _n5 = now.get('Nitro Purebread E 5th', (0, 0))
if '%' in _sh: hl.append(dict(key='nitro5', label='Nitro at Mount Pleasant', big=_sh.split(' ')[0], sub=f"of E 5th sales since the Nov 16 launch: {fmt_num(_n5[1])} Nitros, {fmt_money(_n5[0])}", good=True, prog=None))
_NM = {'Purebread 5th': 'Mount Pleasant', 'Purebread Gastown': 'Hastings'}
_nm = lambda st: _NM.get(st, st.replace('Purebread ', ''))
_LWE, _LYE = add(LW, n - 1), add(LY, n - 1)
def _by(a, b):
    m = {}
    for r in store_daily:
        if a <= r['day'] <= b and r['store'] != 'Purebread 4th Ave':
            x = m.setdefault(r['store'], [0.0, 0]); x[0] += r['net_sales']; x[1] += r['orders']
    return m
def _sum(a, b, f=None):
    s_ = o_ = 0
    for r in store_daily:
        if a <= r['day'] <= b and (f is None or f(r['store'])): s_ += r['net_sales']; o_ += r['orders']
    return s_, o_
_tw, _lw, _ly = _by(WK, end), _by(LW, _LWE), _by(LY, _LYE)
_st = list(_tw)
_ts, _to = _sum(WK, end); _ls, _lo = _sum(LW, _LWE)
if _ls:
    _up = sum(1 for x in _st if x in _lw and _tw[x][0] > _lw[x][0])
    _since = None
    if add(WK, 6) == end:
        w = add(WK, -7)
        while w >= '2025-01-06':
            if _sum(w, add(w, 6))[0] >= _ts: _since = w; break
            w = add(w, -7)
    hl.append(dict(key='week', label='Week over week, all stores', big=fmt_spct(pct(_ts, _ls)), sub=f"{fmt_money(_ts)} against {fmt_money(_ls)} last week ({fmt_smoney(_ts - _ls)}). {_up} of {len(_st)} stores grew and guest transactions were {fmt_spct(pct(_to, _lo))}" + (f". Our biggest week since the week of {short(_since)}" if _since and add(WK, -21) > _since else ''), good=_ts >= _ls, prog=None))
_DN = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
_bd = []
for x in _st:
    ds = [r for r in store_daily if r['store'] == x and WK <= r['day'] <= end]
    if not ds: continue
    b_ = max(ds, key=lambda r: r['net_sales'])
    pr = sorted([r for r in store_daily if r['store'] == x and r['day'] < WK and r['net_sales'] >= b_['net_sales']], key=lambda r: r['day'], reverse=True)
    gap = days_between(pr[0]['day'], b_['day']) if pr else 9999
    if gap >= 42: _bd.append((x, b_, pr[0] if pr else None))
for x, b_, pr in sorted(_bd, key=lambda t: -t[1]['net_sales'])[:2]:
    hl.append(dict(key='bestday', label=f"{_nm(x)}: best day since {short(pr['day']) if pr else 'opening'}", big=fmt_money(b_['net_sales']), sub=f"{_DN[D.date.fromisoformat(b_['day']).weekday()]} sales" + (f", and the store finished the week {fmt_spct(pct(_tw[x][0], _lw[x][0]))} on last week" if x in _lw else ''), good=True, prog=None))
_sat = add(WK, 5)
if _sat <= end:
    k = 0; d_ = _sat
    while _sum(d_, d_, lambda st: st == 'Purebread 5th')[0] >= 10000: k += 1; d_ = add(d_, -7)
    if k >= 3: hl.append(dict(key='p5sat', label='Mount Pleasant Saturdays', big=f'{k} in a row', sub=f"Saturdays over $10K, every week since {short(add(_sat, -7 * (k - 1)))}. This Saturday did {fmt_money(_sum(_sat, _sat, lambda st: st == 'Purebread 5th')[0])}", good=True, prog=None))
_tu = sum(1 for x in _st if x in _lw and _lw[x][1] and _tw[x][1] and _tw[x][0] / _tw[x][1] > _lw[x][0] / _lw[x][1])
if _tu >= len(_st) - 1 and _to and _lo:
    hl.append(dict(key='ticket', label='Average ticket', big=(f'All {len(_st)} stores' if _tu == len(_st) else f'{_tu} of {len(_st)} stores'), sub=f"spent more per order than last week: ${_ts / _to:.2f} across all stores, up from ${_ls / _lo:.2f}", good=True, prog=None))
_gr = sorted([x for x in _st if x not in ('Purebread 5th', 'Purebread Gastown') and x in _ly and _tw[x][0] > _ly[x][0] and _tw[x][1] > _ly[x][1]], key=lambda x: -pct(_tw[x][0], _ly[x][0]))
if _gr:
    x = _gr[0]
    hl.append(dict(key='grow', label=f'{_nm(x)} growing on last year', big=fmt_spct(pct(_tw[x][0], _ly[x][0])), sub=f"sales ({fmt_money(_tw[x][0])}) with guest transactions {fmt_spct(pct(_tw[x][1], _ly[x][1]))}, against the same week last year", good=True, prog=None))
hl.append(dict(key='holiday', label='Holiday program share of sales', big='About 14%', sub='$139,094 of $1,024,001 in net sales since Nov 16, all stores: Christmas 2026 food about 7.5% ($74,694), specialty beverages including Nitro about 6.5% ($64,400)', good=True, prog=None))
_order = ['nitro5', 'drinks', 'holiday', 'week', 'bestday', 'p5sat', 'ticket', 'grow']
hl.sort(key=lambda h: _order.index(h['key']))
hlh = ['<section class="sec"><h2>Sales highlights</h2><p class="lede">Sales wins worth calling out this week, from Square.</p><div class="hls">']
for i, h in enumerate(hl):  # noqa
    bar = ''
    if h['prog'] is not None:
        mxv = max(1.25, h['prog'] * 1.05)
        bar = f'<div class="hl-bar"><i data-w="{min(h["prog"] / mxv, 1) * 100:.1f}"></i><em style="left:{100 / mxv:.1f}%"></em></div>'
    hlh.append(f'<div class="hl{" hl-hit" if (h["prog"] or 0) >= 1 else ""}"><div class="hl-top"><span class="hl-n">{i + 1:02d}</span><span class="hl-l">{e(h["label"])}</span></div>'
               f'<div class="hl-big{"" if h["good"] else " down"}" data-count="{e(h["big"])}">{e(h["big"])}</div>{bar}<div class="hl-sub">{e(h["sub"])}</div></div>')
hlh.append('</div></section>')

# Wins and actions tab
EX = {
    'Operations': ([dict(win='Broadway held labour at 19.2% through the holiday rush', store='Purebread Broadway')],
                   [dict(item='Holiday staffing plan, Dec 21 to Jan 3', store='All stores', owner='Ops lead', due='2026-12-18', status='In progress', plan='Lock schedules with store managers by Wednesday', impact='Keeps store labour under 20% over the holidays')]),
    'Production': ([dict(win='Christmas Tree Croissant up to 240 a day with no extra waste', store='Production')],
                   [dict(item='Roasted Tomato Soup batch process for P5', store='Production', owner='Production lead', due='2026-12-14', status='In progress', plan='Final test batch Friday, first delivery Monday', impact='210 soups a week at P5, about $2K')]),
    'Marketing': ([dict(win='Nitro Whistler teaser reel passed 18K views in 48 hours', store='Purebread Whistler Village')],
                  [dict(item='Nitro launch at Whistler Village', store='Purebread Whistler Village', owner='Mikaela', due='2026-12-15', status='In progress', plan='Sampling Saturday and Sunday, creator visit Wednesday', impact='1,245 Nitro a week, about $9.8K')]),
}
def due(d): return short(d[:10]) if d and re.match(r'^\d{4}-\d{2}-\d{2}', d) else (d or '')
# Team wins (Highlights tab) and action items (Action Items tab), from the weekly sheet
_has = bool(wins) or bool(actions)
tw_ = ['<section class="sec"><h2>Team wins</h2><p class="lede">What each team is celebrating this week, from the weekly wins and action items sheet.</p><div class="tws">']
for team in ['Marketing', 'Production', 'Operations']:
    w_ = [r for r in wins if r.get('area') == team and r.get('week') == WK] if _has else EX[team][0]
    cnt = f'{len(w_)} win{"" if len(w_) == 1 else "s"}' if w_ else ''
    tw_.append(f'<div class="tw"><div class="tw-h"><span>{team}</span><span class="tw-c">{cnt}</span></div>')
    if w_:
        tw_.append('<ul>' + ''.join(f'<li><span>{e(r.get("win",""))}</span><span class="tw-s">{e(r.get("store",""))}</span></li>' for r in w_) + '</ul>')
    else: tw_.append('<p class="empty">No wins in the sheet this week.</p>')
    tw_.append('</div>')
tw_.append('</div></section>')
hlh += tw_
win = []
for team in ['Marketing', 'Production', 'Operations']:
    a_ = [r for r in actions if r.get('area') == team and r.get('week') == WK] if _has else EX[team][1]
    ex = '<span class="extag">Example</span>' if not _has else ''
    trc = ' class="ex"' if not _has else ''
    win.append(f'<div class="team"><h3>{team}</h3><h4>Action items for the week of {short(add(WK, 7))}</h4>')
    if a_:
        win.append('<div class="scroll"><table class="tt"><thead><tr><th>Initiative</th><th>Location</th><th>Owner</th><th>Due</th><th>Status</th><th>Next step</th><th>Expected impact</th></tr></thead><tbody>')
        win += [f'<tr{trc}><td>{ex}{e(r.get("item",""))}</td><td class="nw">{e(r.get("store",""))}</td><td class="nw">{e(r.get("owner",""))}</td><td class="nw">{e(due(r.get("due","")))}</td><td class="nw">{e(r.get("status",""))}</td><td>{e(r.get("plan",""))}</td><td>{e(r.get("impact",""))}</td></tr>' for r in a_]
        win.append('</tbody></table></div>')
    else: win.append('<p class="empty">No action items in the sheet for this week.</p>')
    win.append('</div>')

logo = base64.b64encode(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logo.png'), 'rb').read()).decode()
CSS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'style.css')).read()
page = f'''<!DOCTYPE html>
<html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Purebread Head Office Weekly Reporting</title><meta name="robots" content="noindex, nofollow"><style>{CSS}</style></head>
<body><div class="pb">
<header class="band"><div class="band-top"><img class="logo" src="data:image/png;base64,{logo}" alt="purebread."><span class="band-right">Head Office Weekly Reporting, FY 2026/27</span></div>
<h1 class="hero">Week of {short(WK)}</h1><p class="hero-sub">{e(week_sub)}</p>
<nav class="tabs" role="tablist"><button class="tab" role="tab" aria-selected="true" data-tab="highlights">Highlights</button><button class="tab" role="tab" aria-selected="false" data-tab="weekly">Revenue/Labour</button><button class="tab" role="tab" aria-selected="false" data-tab="marketing">Ongoing Campaigns</button><button class="tab" role="tab" aria-selected="false" data-tab="actions">Action Items</button></nav></header>
<main class="panel" id="highlights">{''.join(hlh)}</main>
<main class="panel" id="weekly" hidden>{''.join(rev)}</main>
<main class="panel" id="marketing" hidden>{''.join(cam)}</main>
<main class="panel" id="actions" hidden>{''.join(win)}</main>
<p class="note">Net sales are Square's net sales (after discounts, comps and returns, before tax and tips). Sales targets are the FY27 monthly projections used on the Purebread Reporting page, split evenly across the days of each month. Labour comes from the daily Push reports (vacation pay included) with employer CPP 5.07%, EI 2.28% and WCB 1.35% added on top. Updated {short(TODAY)}, {TODAY[:4]}.</p>
</div>
<script>
document.querySelectorAll('.tab').forEach(function (b) {{ b.addEventListener('click', function () {{
  document.querySelectorAll('.tab').forEach(function (x) {{ x.setAttribute('aria-selected', String(x === b)); }});
  document.querySelectorAll('.panel').forEach(function (p) {{ p.hidden = p.id !== b.dataset.tab; }});
}}); }});
var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
function countUp(n) {{ var t = n.dataset.count, m = /^([^\d]*)([\d,]+(?:\.\d+)?)(.*)$/.exec(t); if (!m || reduce) return;
  var tg = parseFloat(m[2].replace(/,/g, '')), dec = (m[2].split('.')[1] || '').length, t0 = performance.now();
  (function step(now) {{ var k = Math.min(1, (now - t0) / 900), v = tg * (1 - Math.pow(1 - k, 3));
    n.textContent = m[1] + v.toLocaleString('en-CA', {{minimumFractionDigits: dec, maximumFractionDigits: dec}}) + m[3]; if (k < 1) requestAnimationFrame(step); }})(t0); }}
function play() {{ document.querySelectorAll('[data-count]').forEach(countUp); document.querySelectorAll('.hl-bar i').forEach(function (i) {{ i.style.width = '0'; requestAnimationFrame(function () {{ requestAnimationFrame(function () {{ i.style.width = i.dataset.w + '%'; }}); }}); }}); }}
play();
document.querySelector('[data-tab="highlights"]').addEventListener('click', play);
</script></body></html>'''
os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, 'index.html'), 'w').write(page)
print(json.dumps(dict(week=WK, through=end, sales=total['sales'], target=total['target'], labour_pct=total['labour_pct'],
                      prod_labour=prod['labour_pct'], shop=prod['shop'], campaign_week=CW)))
