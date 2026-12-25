"""PPP.Mass engine: one set of nesting sheets (CorelDRAW EPS) -> N sets packed on 1219 x 2420 sheets with the
fewest boards. Parts are only moved and rotated (0/90/180/270), never mirrored or reshaped.
Rules (coreldraw-mass-nesting skill): 1 sheet = 1 wood · 15 mm between parts and to the frame ·
30 mm on the chamfer (R45) side · chamfer parts packed on as few sheets as possible."""
import math, json, random, re, os
import numpy as np
import shapely
from shapely.geometry import Polygon, LineString, Point, MultiLineString
from shapely.strtree import STRtree
import eps

SW, SH = 1219.0, 2420.0
GAP, CGAP = 15.0, 30.0            # normal / chamfer clearance
HALF, CHALF = GAP / 2, CGAP - GAP / 2   # inflation per side: normal 7.5, chamfer 22.5 (so chamfer<->anything >= 30)
INSET = GAP - HALF                # frame inset for inflated rects (normal margin 15, chamfer margin 30)
WOODTXT = lambda w: 'กระดาษอัด 2.5' if w == 'กระดาษอัด2.5' else w

# ------------------------------------------------------------------ parts
def bad_loops(sh):
    """part outlines that cross themselves (a corner traced twice in CorelDRAW): [(item, x, y, bounds)].
    The browser's geometry engine cannot work on them at all (it stops dead), so they are found first, with predicates only."""
    import re
    from shapely.validation import explain_validity
    out = []
    for k, it in enumerate(sh['items']):
        if it['kind'] != 'BODY' or not it['closed'] or len(it['pts']) < 4: continue
        pg = Polygon(it['pts'])
        if pg.is_valid: continue
        why = explain_validity(pg); xy = re.findall(r'-?[\d.]+(?:e-?\d+)?', why.split('[', 1)[-1]) if '[' in why else []
        x, y = (float(xy[0]), float(xy[1])) if len(xy) >= 2 else (pg.centroid.x, pg.centroid.y)
        out.append((k, x, y, pg.bounds))
    return out

def parts_of_sheet(sh, sheet_no):
    """group the sheet's items into parts: an outer part outline + everything inside / on it"""
    if bad_loops(sh): raise ValueError('เส้นขอบชิ้นงานไขว้ตัวเอง')
    items = sh['items']
    body = [i for i, it in enumerate(items) if it['kind'] == 'BODY' and it['closed']]
    polys = {i: Polygon(items[i]['pts']).buffer(0) for i in body}
    order = sorted(body, key=lambda i: -polys[i].area)
    outer = []
    for i in order:
        rp = Point(items[i]['pts'][len(items[i]['pts']) // 3])
        depth = sum(1 for j in outer if polys[j].contains(rp))
        # level by containment among all body loops (parity)
        lv = sum(1 for j in body if j != i and polys[j].area > polys[i].area and polys[j].contains(rp))
        c = items[i].get('circle')
        if lv == 0 and not (c and c[2] <= 1.6): outer.append(i)     # Ø≤3 holes on an edge belong to that part
    parts = [dict(outline=i, members=[i]) for i in outer]
    tree = STRtree([polys[i] for i in outer]) if outer else None
    olines = [LineString(items[i]['pts']) for i in outer]
    loose = []
    for k, it in enumerate(items):
        if k in outer: continue
        p = it['pts']; rp = Point(p[len(p) // 2])
        best = None
        if tree is not None:
            for j in tree.query(rp.buffer(1.0)):
                pg = polys[outer[j]]
                d = 0.0 if pg.contains(rp) else olines[j].distance(rp)
                if d <= 1.0 and (best is None or (d, pg.area) < best[:2]): best = (d, pg.area, j)
        if best is None: loose.append(k)
        else: parts[best[2]]['members'].append(k)
    out = []
    for n, pt in enumerate(parts):
        ol = items[pt['outline']]['pts']
        pg = polys[pt['outline']]
        ring = LineString(ol)
        cham = []
        for k in pt['members']:
            it = items[k]
            if it['kind'] == 'R45':
                d = shapely.distance(shapely.points(it['pts']), ring)
                if np.min(d) < 1.0: cham.append(it['pts'])               # chamfer line on the outer edge
        # net wood of the part (outer minus holes, plus parts sitting in its holes) for the "wood used" figures
        loops = sorted([polys[k] for k in pt['members'] if k in polys], key=lambda q: -q.area)
        # by nesting depth (outline +, hole -, part in a hole +, ...): plain areas, no overlay. The overlay version could hand
        # the browser's older GEOS a polygon+line collection, and it stopped dead ("Overlay input is mixed-dimension")
        net_a = loops[0].area
        for j, q in enumerate(loops[1:], 1):
            if q.area < 1.0: continue
            rp = q.representative_point()
            depth = sum(1 for o in loops[:j] if o.area > q.area and o.contains(rp))
            net_a += -q.area if depth % 2 else q.area
        net = type('N', (), {'area': max(net_a, 0.0)})()
        out.append(dict(key=f'{sheet_no}:{n}', sheet=sheet_no, items=[items[k] for k in pt['members']],
                        outline=ol, area=net.area, aout=pg.area, cham=np.vstack(cham) if cham else None, cham_lines=cham,
                        has_r45=any(items[k]['kind'] == 'R45' for k in pt['members'])))
    return out, [items[k] for k in loose]

def rot_pts(p, rot):
    """rotate points about the origin by rot degrees (0/90/180/270)"""
    x, y = p[:, 0], p[:, 1]
    if rot == 0: return p.copy()
    if rot == 90: return np.c_[-y, x]
    if rot == 180: return np.c_[-x, -y]
    return np.c_[y, -x]

def fits(part):
    """'ok' = fits the sheet with standard clearances, 'tight' = only if the R45 line ends get 15 mm, 'big' = never"""
    W, H = SW - 2 * INSET, SH - 2 * INSET
    def any_fit(p): return any(f['w'] <= W - 0.01 and f['h'] <= H - 0.01 for f in (footprint(p, r) for r in (0, 90, 180, 270)))   # keep 0.01 mm slack: the EPS round trip adds ~0.0002
    if any_fit(part): return 'ok'
    return 'tight' if part['cham'] is not None and any_fit(dict(part, relax=True)) else 'big'

def footprint(part, rot):
    """bbox of the rotated outline + per-side inflation (left, bottom, right, top)"""
    o = rot_pts(part['outline'], rot); lo, hi = o.min(0), o.max(0)
    inf = [HALF, HALF, HALF, HALF]
    if part['cham'] is not None:
        c = rot_pts(part['cham'], rot)
        relax = part.get('relax')               # user accepted: only the side the R45 line runs along keeps 30 mm,
        def need(sel, along):                   # a side the line only reaches with its end gets the normal 15 mm
            if not np.any(sel): return False
            return (not relax) or np.ptp(c[sel, along]) > 2 * GAP
        if need(c[:, 0] - lo[0] < GAP, 1): inf[0] = CHALF
        if need(c[:, 1] - lo[1] < GAP, 0): inf[1] = CHALF
        if need(hi[0] - c[:, 0] < GAP, 1): inf[2] = CHALF
        if need(hi[1] - c[:, 1] < GAP, 0): inf[3] = CHALF
    w = hi[0] - lo[0] + inf[0] + inf[2]; h = hi[1] - lo[1] + inf[1] + inf[3]
    return dict(rot=rot, lo=lo, inf=inf, w=w, h=h)

# ------------------------------------------------------------------ MaxRects multi-bin
class Bin:
    def __init__(self, W, H):
        self.W, self.H = W, H; self.free = [(0.0, 0.0, W, H)]; self.used = []; self.area = 0.0; self.cham = False
    def find(self, w, h, heur):
        best = None
        for (fx, fy, fw, fh) in self.free:
            if w <= fw + 1e-9 and h <= fh + 1e-9:
                if heur == 'bssf': s = (min(fw - w, fh - h), max(fw - w, fh - h))
                elif heur == 'blsf': s = (max(fw - w, fh - h), min(fw - w, fh - h))
                elif heur == 'baf': s = (fw * fh - w * h, min(fw - w, fh - h))
                else: s = (fy + h, fx)                       # bottom-left
                if best is None or s < best[0]: best = (s, fx, fy)
        return best
    def place(self, x, y, w, h):
        nf = []
        for (fx, fy, fw, fh) in self.free:
            if x >= fx + fw - 1e-9 or x + w <= fx + 1e-9 or y >= fy + fh - 1e-9 or y + h <= fy + 1e-9:
                nf.append((fx, fy, fw, fh)); continue
            if x > fx + 1e-9: nf.append((fx, fy, x - fx, fh))
            if x + w < fx + fw - 1e-9: nf.append((x + w, fy, fx + fw - x - w, fh))
            if y > fy + 1e-9: nf.append((fx, fy, fw, y - fy))
            if y + h < fy + fh - 1e-9: nf.append((fx, y + h, fw, fy + fh - y - h))
        # prune contained rects
        nf.sort(key=lambda r: -r[2] * r[3]); keep = []
        for r in nf:
            if r[2] < 1 or r[3] < 1: continue
            if not any(r[0] >= k[0] - 1e-9 and r[1] >= k[1] - 1e-9 and r[0] + r[2] <= k[0] + k[2] + 1e-9 and r[1] + r[3] <= k[1] + k[3] + 1e-9 for k in keep):
                keep.append(r)
        self.free = keep

def pack(insts, heur, W, H, rots=(0, 90, 180, 270)):
    """insts: list of (part, copy). returns list of bins with used=[(inst, fp, x, y)] or None if a part never fits"""
    bins = []
    for inst in insts:
        part = inst[0]
        fps = part['_fp']
        best = None
        for bi, b in enumerate(bins):
            for fp in fps:
                f = b.find(fp['w'], fp['h'], heur)
                if f is not None:
                    s = (f[0], bi)
                    if best is None or s < best[0]: best = (s, bi, fp, f[1], f[2])
            if best is not None and heur != 'bl': break       # first bin that fits (keeps bins dense, chamfer first)
        if best is None:
            b = Bin(W, H); bins.append(b)
            for fp in fps:
                f = b.find(fp['w'], fp['h'], heur)
                if f is not None and (best is None or f[0] < best[0][0]): best = ((f[0], len(bins) - 1), len(bins) - 1, fp, f[1], f[2])
            if best is None: return None
        _, bi, fp, x, y = best
        b = bins[bi]; b.place(x, y, fp['w'], fp['h']); b.used.append((inst, fp, x, y)); b.area += part['area']
        b.cham = b.cham or part['has_r45']
    return bins

def best_pack(parts, n, tries=40, seed=1):
    """all copies of the parts (n sets) on the fewest sheets; chamfer parts first"""
    W, H = SW - 2 * INSET, SH - 2 * INSET
    for p in parts:
        fps = [footprint(p, r) for r in (0, 90, 180, 270)]
        p['_fp'] = [f for f in fps if f['w'] <= W + 1e-9 and f['h'] <= H + 1e-9]
        if not p['_fp']:
            raise ValueError(f'ชิ้นงานใหญ่เกินแผ่น 1219×2420 (รวมระยะขอบ): {p["key"]}')
    insts = [(p, c) for c in range(n) for p in parts]
    keys = [
        lambda i: (not i[0]['has_r45'], -i[0]['aout']),
        lambda i: (not i[0]['has_r45'], -max(i[0]['_fp'][0]['w'], i[0]['_fp'][0]['h'])),
        lambda i: (not i[0]['has_r45'], -(i[0]['_fp'][0]['w'] + i[0]['_fp'][0]['h'])),
        lambda i: (not i[0]['has_r45'], -min(i[0]['_fp'][0]['w'], i[0]['_fp'][0]['h'])),
    ]
    rng = random.Random(seed); best = None
    plans = [(k, h) for k in keys for h in ('bssf', 'baf', 'blsf', 'bl')]
    for t in range(max(tries, len(plans))):
        if t < len(plans):
            k, h = plans[t]; order = sorted(insts, key=k)
        else:
            h = rng.choice(('bssf', 'baf', 'blsf')); k = rng.choice(keys)
            order = sorted(insts, key=lambda i: (k(i)[0], k(i)[1] * (1 + rng.uniform(-0.25, 0.25))))
        bins = pack(order, h, W, H)
        if bins is None: continue
        last = min(b.area for b in bins)
        score = (len(bins), sum(1 for b in bins if b.cham), last)
        if best is None or score < best[0]: best = (score, bins)
    return best[1]

# ------------------------------------------------------------------ job
def job_name(fname):
    """'CONSOLE F9 - NEW_NEST_1219x2420_v3.eps' -> 'CONSOLE F9 - NEW'"""
    b = re.sub(r'\.eps$', '', fname, flags=re.I).replace('_', ' ')
    b = re.sub(r'(?i)\b(nest|mass|\d{3,4}\s*x\s*\d{3,4}|v\d+(\.\d+)?|\d+\s*ชุด)\b', ' ', b)
    b = re.sub(r'\s+', ' ', b).strip(' -_.')
    return b or 'JOB'

def open_job(data, fname, S=None, skip=None):
    """S: sheets already read from this file (re-open after deleting lines); skip: {sheet index: item numbers to leave out}"""
    S = S if S is not None else eps.sheets(bytes(data))
    base = job_name(fname)
    mats = {}
    notes = []; defects = []
    skip = skip or {}
    nd = sum(len(v) for v in skip.values())
    if nd: notes.append(f'ลบเส้นออก {nd} เส้น (ไม่นำไปจัดและไม่อยู่ในไฟล์ที่บันทึก)')
    for sh in S:
        if skip.get(sh['index']) and not sh.get('empty'):
            k = skip[sh['index']]
            sh = dict(sh, items=[it for n, it in enumerate(sh['items']) if n not in k])
            if not any(it['kind'] == 'BODY' and it['closed'] for it in sh['items']):
                notes.append(f'แผ่น {sh["index"]}: ลบชิ้นงานออกหมดแล้ว'); continue
        if sh.get('empty'):
            notes.append(f'แผ่น {sh["index"]}: ไม่มีชิ้นงาน'); continue
        if sh.get('loose'):
            notes.append(f'ไฟล์ไม่มีกรอบแผ่น — นำชิ้นงานสี {sh["body_rgb"]} ({sh["wood"] or "ไม่รู้ชนิดไม้"}) มาจัดลงแผ่นใหม่ 1219 × 2420')
        elif sh['nframes'] > 1:
            notes.append(f'แผ่น {sh["index"]} เป็นแผ่นเศษหลายแผ่นต่อกัน — นำชิ้นงานมาจัดใหม่บนแผ่นเต็ม')
        bl = bad_loops(sh)
        if bl:                                     # never hand these to the geometry engine: list them for the user instead
            for k, x, y, b in bl:
                it = sh['items'][k]
                defects.append(dict(sheet=sh['index'], k=it.get('_i', k), t='cross', x=x, y=y, box=list(b),
                                    text=f'เส้นขอบไขว้ตัวเอง · ชิ้นสี {it["rgb"]} ขนาด {b[2] - b[0]:.0f} × {b[3] - b[1]:.0f} มม. · จุดไขว้ X {x:.1f} Y {y:.1f}'))
            continue
        parts, loose = parts_of_sheet(sh, sh['index'])
        if loose:
            notes.append(f'แผ่น {sh["index"]}: มีเส้น {len(loose)} เส้นที่ไม่ได้อยู่ในชิ้นงานใด (ไม่นำไปจัด)')
            for k in loose:
                it = k if isinstance(k, dict) else sh['items'][k]; p = np.asarray(it['pts']); lo, hi = p.min(0), p.max(0)
                defects.append(dict(sheet=sh['index'], k=it.get('_i', -1), t='stray', x=float((lo[0] + hi[0]) / 2), y=float((lo[1] + hi[1]) / 2),
                                    box=[float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])],
                                    text=f'เส้นสี {it["rgb"]} ไม่อยู่ในชิ้นงานใด (ไม่นำไปจัด)'))
        w = sh['wood'] or f'สี {sh["body_rgb"]}'
        m = mats.setdefault(w, dict(wood=w, thick=sh['thick'], sheets=[], parts=[], colors=set()))
        m['sheets'].append(sh); m['parts'] += parts; m['colors'].add(sh['body_rgb'])
    return dict(base=base, mats=mats, notes=notes, defects=defects)

def maxrects_layout(parts, n, tries):
    bins = best_pack(parts, n, tries)
    out = []
    for b in bins:
        pl = []
        for (inst, fp, x, y) in b.used:
            dx = INSET + x + fp['inf'][0] - fp['lo'][0]; dy = INSET + y + fp['inf'][1] - fp['lo'][1]
            pl.append((inst[0], fp['rot'], dx, dy))
        out.append(dict(place=pl, area=b.area, cham=b.cham))
    return out

def strip_layout(parts, n, vertical=True):
    """long parts stood up in columns from the left edge (vertical) or laid in rows from the bottom edge,
    tallest first, first column that still has room (user 22/12/2569: strips packed tight to one edge,
    short ones stacked end to end, so the rest of the board stays one big offcut)"""
    W, H = SW - 2 * INSET, SH - 2 * INSET
    L, S = (W, H) if vertical else (H, W)            # across the columns / along a column
    items = []
    for c in range(n):
        for p in parts:
            fps = [footprint(p, r) for r in (0, 90, 180, 270)]
            fps = [f for f in fps if f['w'] <= W + 1e-9 and f['h'] <= H + 1e-9]
            if not fps: return None
            along = (lambda f: f['h']) if vertical else (lambda f: f['w'])
            fp = max(fps, key=lambda f: (along(f) - (f['w'] + f['h'] - along(f)), -f['rot']))   # long side along the column
            items.append((p, fp))
    span = lambda fp: fp['w'] if vertical else fp['h']   # width of the column the part needs
    ln = lambda fp: fp['h'] if vertical else fp['w']
    items.sort(key=lambda t: (not t[0]['has_r45'], -ln(t[1]), -span(t[1])))
    bins = []                                         # each: dict(cols=[[x0, width, used]], place, area, cham)
    for p, fp in items:
        done = False
        for b in bins:
            for col in b['cols']:
                if span(fp) <= col[1] + 1e-9 and col[2] + ln(fp) <= S + 1e-9:
                    pos = (col[0], col[2]); col[2] += ln(fp); done = True; break
            if not done:
                x0 = sum(c[1] for c in b['cols'])
                if x0 + span(fp) <= L + 1e-9 and ln(fp) <= S + 1e-9:
                    b['cols'].append([x0, span(fp), ln(fp)]); pos = (x0, 0.0); done = True
            if done: break
        if not done:
            b = dict(cols=[[0.0, span(fp), ln(fp)]], place=[], area=0.0, cham=False); bins.append(b); pos = (0.0, 0.0)
        x, y = pos if vertical else (pos[1], pos[0])
        dx = INSET + x + fp['inf'][0] - fp['lo'][0]; dy = INSET + y + fp['inf'][1] - fp['lo'][1]
        b['place'].append((p, fp['rot'], dx, dy)); b['area'] += p['area']; b['cham'] = b['cham'] or p['has_r45']
    return [dict(place=b['place'], area=b['area'], cham=b['cham']) for b in bins]

def raster_layouts(parts, n, combos, cell=5.0, window=None):
    import raster
    res = []
    for ok, st in combos:
        try:
            bins = raster.nest(parts, n, cell, order_key=ORDERS[ok], strat=st, window=window)
        except ValueError:
            continue
        res.append([dict(place=[(u[0][0], u[1], u[2], u[3]) for u in g.used], area=g.area, cham=g.cham) for g in bins])
    return res

def _dims(i): return np.ptp(i[0]['outline'], 0)
ORDERS = {
    'area': lambda i: -i[0]['aout'],
    'maxdim': lambda i: -max(_dims(i)),
    'height': lambda i: -_dims(i)[1],
    'cham-area': lambda i: (not i[0]['has_r45'], -i[0]['aout']),
    'cham-maxdim': lambda i: (not i[0]['has_r45'], -max(_dims(i))),
}
QUICK = [('area', 'left')]
FULL = [(o, s) for o in ORDERS for s in ('bottom', 'left')]

ORIENT = 'auto'                   # 'auto' | 'v' (แนวตั้ง) | 'h' (แนวนอน) — set by the app from the user's choice

def best_layout(parts, n, full=True, budget=15.0):
    import time
    t0 = time.time()
    cands = [maxrects_layout(parts, n, 40 if full else 12)]
    cands += [L for L in (strip_layout(parts, n, v) for v in (True, False)) if L]
    if full:
        for i, combo in enumerate(FULL):                     # stop trying more orders once the time budget is used
            cands += raster_layouts(parts, n, [combo], 5.0)
            if i == 0: t0 = time.time()                      # the first run also builds the part masks (slow, cached): not counted
            if time.time() - t0 > budget: break
    else:
        cands += raster_layouts(parts, n, QUICK, 10.0, window=3)
    def env(b):                                   # area of the box around the placed parts (smaller = packed into one corner)
        P = np.vstack([rot_pts(p['outline'], rot) + [dx, dy] for p, rot, dx, dy in b['place']])
        return float(np.ptp(P[:, 0]) * np.ptp(P[:, 1]) + P[:, 0].min() * 50 + P[:, 1].min() * 50)
    # fewest boards, fewest R45 boards, then the biggest usable offcut (largest empty rectangle left on the boards —
    # user 21/12/2569: keep the spare wood as one piece to cut other work from), then the most compact layout
    def lean(L):                                  # user's choice: 'v' = parts stacked in columns from the left (narrow), 'h' = in rows from the bottom (low)
        if ORIENT not in ('v', 'h'): return 0
        k = 0 if ORIENT == 'v' else 1
        return sum(round(float(np.vstack([rot_pts(p['outline'], rot) + [dx, dy] for p, rot, dx, dy in b['place']])[:, k].max()) / 10) for b in L)
    def score(L): return (len(L), sum(1 for b in L if b['cham']), lean(L), -round(sum(offcut(b)[0] for b in L) / 1e4), round(sum(env(b) for b in L)))
    return min(cands, key=score)

def offcut(b, cell=10.0):
    """largest empty rectangle on a board (mm², (x, y, w, h)), keeping the cutting gap from every part and the board edge"""
    if '_off' in b: return b['_off']
    nx, ny = int(SW // cell), int(SH // cell)
    xs = (np.arange(nx) + 0.5) * cell; ys = (np.arange(ny) + 0.5) * cell
    gx, gy = np.meshgrid(xs, ys)
    occ = (gx < GAP) | (gx > SW - GAP) | (gy < GAP) | (gy > SH - GAP)
    for p, rot, dx, dy in b['place']:
        pg = Polygon(rot_pts(p['outline'], rot) + [dx, dy]).buffer(GAP, join_style=2)
        x0, y0, x1, y1 = pg.bounds
        m = (gx >= x0) & (gx <= x1) & (gy >= y0) & (gy <= y1)
        if m.any(): occ[m] |= shapely.contains_xy(pg, gx[m], gy[m])
    h = np.zeros(nx, int); best = (0, None)
    for r in range(ny):                          # largest rectangle in a histogram, row by row
        h = np.where(occ[r], 0, h + 1); st = []
        for c in range(nx + 1):
            v = h[c] if c < nx else 0; start = c
            while st and st[-1][1] >= v:
                s0, hv = st.pop(); a = hv * (c - s0)
                if a > best[0]: best = (a, (s0, r - hv + 1, c - s0, hv))
                start = s0
            st.append((start, v))
    a, q = best
    b['_off'] = (a * cell * cell, None if q is None else tuple(v * cell for v in q))
    return b['_off']

def plan(job, n, full=True):
    """pack every wood for n sets. Keeps the original layout (repeated n times) when it is not worse."""
    out = []
    for w, m in job['mats'].items():
        loose = any(sh.get('loose') for sh in m['sheets'])
        orig = 0 if loose else len(m['sheets'])
        area = sum(p['area'] for p in m['parts'])
        L = best_layout(m['parts'], n, full)
        if not loose and len(L) >= orig * n:
            sheets = [dict(kind='orig', src=sh, count=n, cham=any(p['has_r45'] for p in m['parts'] if p['sheet'] == sh['index']),
                           area=sum(p['area'] for p in m['parts'] if p['sheet'] == sh['index'])) for sh in m['sheets']]
            nsheets = orig * n
        else:
            sheets = merge_identical([dict(kind='new', place=b['place'], count=1, cham=b['cham'], area=b['area']) for b in L])
            nsheets = len(L)
        out.append(dict(wood=w, thick=m['thick'], sheets=sheets, nsheets=nsheets, orig=orig, n=n,
                        util=area * n / (nsheets * SW * SH), nparts=len(m['parts']) * n,
                        kept=sheets[0]['kind'] == 'orig'))
    return out

def merge_identical(sheets):
    sig = {}; res = []
    for s in sheets:
        k = tuple(sorted((u[0]['key'], u[1], round(u[2], 2), round(u[3], 2)) for u in s['place']))
        if k in sig: sig[k]['count'] += 1
        else: sig[k] = s; res.append(s)
    return res

def table(job, nmax=6):
    rows = []
    for n in range(1, nmax + 1):
        P = plan(job, n, full=False)
        tot = sum(p['nsheets'] for p in P)
        area = sum(sum(q['area'] for q in job['mats'][p['wood']]['parts']) * n for p in P)
        rows.append(dict(n=n, per=[dict(wood=p['wood'], nsheets=p['nsheets'], util=round(100 * p['util'], 1)) for p in P],
                         total=tot, util=round(100 * area / (tot * SW * SH), 1)))
    best = max(rows, key=lambda r: (r['util'], -r['n']))
    return rows, best['n']

# ------------------------------------------------------------------ placement -> geometry
def placed_items(u):
    """items of one placed part in sheet coords (mm): rotate about the origin, then shift"""
    part, rot, dx, dy = u
    return [dict(it, pts=rot_pts(it['pts'], rot) + [dx, dy], raw=xform_raw(it['raw'], rot, dx, dy)) for it in part['items']]

def xform_raw(raw, rot, dx, dy):
    res = []
    for q in raw:
        if q[0] == 'z': res.append(q); continue
        v = np.array(q[1:], float).reshape(-1, 2); v = rot_pts(v, rot) + [dx, dy]
        res.append((q[0],) + tuple(v.ravel()))
    return res

def sheet_items(s):
    if s['kind'] == 'orig': return [it for it in s['src']['items']]
    return [it for u in s['place'] for it in placed_items(u)]

# ------------------------------------------------------------------ labels + EPS writer
FONT = None
def font():
    global FONT
    if FONT is None:
        FONT = json.load(open(os.path.join(os.path.dirname(__file__), 'font.json')))
    return FONT

def text_width(txt, cap):
    F = font(); w = 0.0
    for ch in txt.upper():
        if ch == ' ': w += cap * 0.45
        elif ch == '.': w += cap * 0.3
        elif ch == '-': w += cap * 0.55
        elif ch in F: w += (F[ch]['w'] + 0.22) * cap
        else: w += cap * 0.45
    return w

def text_polys(txt, x, y, cap=60.0, stroke=5.0, maxw=None):
    """single-line font -> filled outlines (Latin letters, digits, '.', 'X'). returns list of shapely polygons.
    Shrinks the text to fit maxw (the frame width) so labels never run into the next sheet."""
    if maxw:
        w = text_width(txt, cap)
        if w > maxw: f = maxw / w; cap *= f; stroke = max(2.5, stroke * f)
    F = font(); lines = []; cx = x
    for ch in txt.upper():
        if ch == ' ': cx += cap * 0.45; continue
        if ch == '.':
            lines.append(Point(cx + cap * 0.06, y + cap * 0.06).buffer(stroke * 0.7)); cx += cap * 0.3; continue
        if ch == '-':
            lines.append(LineString([(cx, y + cap * 0.45), (cx + cap * 0.35, y + cap * 0.45)]).buffer(stroke / 2, quad_segs=6)); cx += cap * 0.55; continue
        g = F.get(ch)
        if g is None: cx += cap * 0.45; continue
        for L in g['l']:
            pts = [(cx + a * cap, y + b * cap) for a, b in L]
            lines.append(LineString(pts).buffer(stroke / 2, quad_segs=6))
        cx += (g['w'] + 0.22) * cap
    if not lines: return []
    u = shapely.union_all(lines, grid_size=0.001)
    return list(u.geoms) if u.geom_type == 'MultiPolygon' else [u]

def latin(s):
    return ''.join(ch for ch in s if ch.isascii() and (ch.isalnum() or ch in ' .-')).strip()

def write_eps(job, P, n):
    """all output sheets in one EPS (Corel can import it; PPP.CNC reads it directly)"""
    PT = eps.PT
    objs = []          # (rgb, fill, [raw paths in mm])
    frames = []
    X = 0.0; num = 0
    name = latin(job['base'])
    for p in P:
        for s in p['sheets']:
            num += 1
            items = sheet_items(s)
            if s['kind'] == 'orig':
                # shift original sheet (its items are already frame-relative)
                pass
            for it in items:
                col = tuple(int(it['rgb'][i:i + 2], 16) / 255 for i in (1, 3, 5)) if it['rgb'] else (0, 0, 0)
                objs.append((col, False, [shift_raw(it['raw'], X, 0)]))
            fw, fh = (s['src']['W'], s['src']['H']) if s['kind'] == 'orig' else (SW, SH)
            fr = [('m', X, 0), ('l', X + fw, 0), ('l', X + fw, fh), ('l', X, fh), ('z',)]
            objs.append(((0, 0, 0), False, [fr])); frames.append((X, num, s, p))
            # label(s) under the frame
            bit = '3MM' if (p['thick'] or 0) >= 8.5 else '2.5MM'
            wood = latin(WOODTXT(p['wood']).replace('กระดาษอัด 2.5', 'PAPER 2.5')) or 'WOOD'
            cnt = f' X{s["count"]}' if s['count'] > 1 else ''
            lines = ([f'{num}.1 {name} {wood} R45{cnt}', f'{num}.2 {name} {wood} {bit}{cnt}'] if s['cham']
                     else [f'{num}. {name} {wood} {bit}{cnt}'])
            for li, t in enumerate(lines):
                for pg in text_polys(' '.join(t.split()), X, -120.0 - li * 100.0, maxw=fw - 10):
                    rings = [pg.exterior] + list(pg.interiors)
                    objs.append(((0, 0, 0), True, [[('m',) + tuple(r.coords[0])] + [('l',) + tuple(c) for c in r.coords[1:]] + [('z',)] for r in rings]))
            X += fw + 400.0
    W = X; lines = []
    lines.append('%!PS-Adobe-3.0 EPSF-3.0')
    lines.append('%%Creator: PPP.Mass (พิพัฒนพงศ์การช่าง)'.encode('ascii', 'replace').decode())
    lines.append(f'%%BoundingBox: -10 {int(-400 / PT)} {int(W / PT) + 10} {int(SH / PT) + 10}')
    lines.append('%%EndComments\n%%BeginProlog')
    lines.append('/@rax {newpath} bind def /m {moveto} bind def /l {lineto} bind def /c {curveto} bind def')
    lines.append('/@c {closepath} bind def /S {stroke} bind def /f {fill} bind def')
    lines.append('%%EndProlog\n%%Page: 1 1\n%%BeginPageSetup\n0.8 setlinewidth 1 setlinejoin 1 setlinecap\n%%EndPageSetup')
    def f6(v): return f'{v / PT:.4f}'
    for col, fill, paths in objs:
        lines.append('@rax'); lines.append(f'{col[0]:.4f} {col[1]:.4f} {col[2]:.4f} setrgbcolor')
        for raw in paths:
            for q in raw:
                if q[0] == 'm': lines.append(f'{f6(q[1])} {f6(q[2])} m')
                elif q[0] == 'l': lines.append(f'{f6(q[1])} {f6(q[2])} l')
                elif q[0] == 'c': lines.append(' '.join(f6(v) for v in q[1:]) + ' c')
                else: lines.append('@c')
        lines.append('f' if fill else 'S')
    lines.append('showpage\n%%PageTrailer\n%%Trailer\n%%EOF\n')
    return '\n'.join(lines).encode('ascii'), frames

def shift_raw(raw, dx, dy):
    return [q if q[0] == 'z' else (q[0],) + tuple(v + (dx if i % 2 == 0 else dy) for i, v in enumerate(q[1:])) for q in raw]
