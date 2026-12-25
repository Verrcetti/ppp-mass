"""Independent check of the PPP.Mass output: re-reads the EPS that was written and measures the real geometry.
1. every line of every set is in the file exactly where the plan put it (each expected line is matched to a
   line read back from the EPS: same kind, same length, < 0.01 mm away) and nothing else is there
2. parts were only moved / rotated (matched shapes have the same length)
3. clearances on the real geometry: part to part >= 15, chamfer (R45) line to other parts >= 30,
   part to frame >= 15, chamfer to frame >= 30 (original sheets reused as they are only get a note)
Messages in Thai."""
import collections, numpy as np
import shapely
from shapely.geometry import Polygon, LineString, MultiLineString, box
from shapely.strtree import STRtree
import eps, mass

def _areas(g):
    """only the polygon parts of a geometry (drops points / lines left by snapping or make_valid)"""
    if g.geom_type in ('Polygon', 'MultiPolygon'): return g
    ps = []
    for p in shapely.get_parts(g):
        if p.geom_type == 'Polygon': ps.append(p)
        elif p.geom_type == 'MultiPolygon': ps += list(p.geoms)
    if not ps: return shapely.Polygon()
    return ps[0] if len(ps) == 1 else shapely.MultiPolygon(ps)

def symdiff(a, b):
    """robust even-odd step: snap to a 0.001 mm grid (avoids GEOS TopologyException on touching curves)"""
    # keep areas only, in and out: a snapped result can carry line scraps, and the browser's older GEOS stops dead
    # ("Overlay input is mixed-dimension") when such a collection goes into the next step
    a, b = _areas(a), _areas(b)
    try:
        return _areas(shapely.symmetric_difference(a, b, grid_size=0.001))
    except Exception:
        return _areas(shapely.make_valid(shapely.set_precision(a, 0.01)).symmetric_difference(shapely.make_valid(shapely.set_precision(b, 0.01))).buffer(0))

def material(items):
    loops = [_areas(shapely.make_valid(Polygon(it['pts'])).buffer(0)) for it in items if it['kind'] == 'BODY' and it['closed']]
    loops.sort(key=lambda p: -p.area); shp = loops[0]
    for q in loops[1:]:
        if q.area >= 1.0: shp = symdiff(shp, q)
    return shp

def plen(p): return float(np.sum(np.hypot(*np.diff(p, axis=0).T)))

def check(job, P, data, n):
    E = []; notes = []
    S = eps.sheets(data)
    want_sheets = [(p, s) for p in P for s in p['sheets']]
    if len(S) != len(want_sheets):
        return dict(errors=[f'จำนวนแผ่นในไฟล์ {len(S)} ไม่ตรงกับที่จัด {len(want_sheets)}'], notes=notes)
    total = collections.Counter()
    for sh, (p, s) in zip(S, want_sheets):
        got = sh['items']
        if s['kind'] == 'orig':
            src = s['src']['items']
            if len(got) != len(src): E.append(f'แผ่น {sh["index"]}: จำนวนเส้น {len(got)} ไม่ตรงกับแผ่นเดิม {len(src)}')
            parts, _ = mass.parts_of_sheet(sh, sh['index'])
            insts = [q['items'] for q in parts]; rels = [False] * len(insts)
        else:
            L = [LineString(it['pts']) for it in got]; tree = STRtree(L); used = set(); insts = []; miss = 0; rels = []
            for u in s['place']:
                mine = []
                for it in mass.placed_items(u):
                    ln = LineString(it['pts']); hit = None
                    for j in tree.query(ln.buffer(0.05)):
                        if j in used or got[j]['kind'] != it['kind']: continue
                        if abs(plen(got[j]['pts']) - plen(it['pts'])) > 0.02: continue
                        if ln.hausdorff_distance(L[j]) < 0.01: hit = j; break
                    if hit is None: miss += 1
                    else: used.add(hit); mine.append(got[hit])
                insts.append(mine); rels.append(bool(u[0].get('relax')))
            extra = len(got) - len(used)
            if miss: E.append(f'แผ่น {sh["index"]}: มี {miss} เส้นที่ไม่อยู่ตรงตำแหน่งที่จัด หรือรูปร่างเปลี่ยน')
            if extra: E.append(f'แผ่น {sh["index"]}: มีเส้นเกินมา {extra} เส้น')
            if abs(sh['W'] - mass.SW) > 0.01 or abs(sh['H'] - mass.SH) > 0.01:
                E.append(f'แผ่น {sh["index"]}: ขนาดกรอบ {sh["W"]}×{sh["H"]} ไม่ใช่ 1219×2420')
        for items in insts:
            for it in items: total[(p['wood'], it['kind'])] += s['count']
        mats = []; chams = []; cg = []          # cg: R45 clearance asked of that part (15 when the user accepted a tight fit)
        for items, rl in zip(insts, rels):
            if not any(it['kind'] == 'BODY' and it['closed'] for it in items): continue
            m = material(items); mats.append(m); cg.append(mass.GAP if rl else mass.CGAP)
            outer = shapely.MultiLineString([LineString(g.exterior.coords) for g in (m.geoms if m.geom_type == 'MultiPolygon' else [m])])
            ch = [LineString(it['pts']) for it in items if it['kind'] == 'R45' and outer.distance(LineString(it['pts'])) < 1.0]
            chams.append(MultiLineString(ch) if ch else None)
        tree = STRtree(mats); frame = box(0, 0, sh['W'], sh['H']); fb = frame.exterior; bad = []
        for i, mi in enumerate(mats):
            for j in tree.query(mi.buffer(mass.CGAP)):
                if j <= i: continue
                d = mi.distance(mats[j])
                if d < mass.GAP - 0.01: bad.append(f'ชิ้นงานห่างกัน {d:.2f} มม. (ต้อง ≥ 15) ที่ X{mi.centroid.x:.0f} Y{mi.centroid.y:.0f}')
                for a, b in ((i, j), (j, i)):
                    if chams[a] is not None:
                        dc = chams[a].distance(mats[b])
                        if dc < cg[a] - 0.01: bad.append(f'เส้น R45 ห่างชิ้นข้างเคียง {dc:.2f} มม. (ต้อง ≥ {cg[a]:g}) ที่ X{mats[a].centroid.x:.0f} Y{mats[a].centroid.y:.0f}')
            dm = mi.boundary.distance(fb) if mi.within(frame) else 0.0
            if dm < mass.GAP - 0.01: bad.append(f'ชิ้นงานห่างขอบแผ่น {dm:.2f} มม. (ต้อง ≥ 15) ที่ X{mi.centroid.x:.0f} Y{mi.centroid.y:.0f}')
            if chams[i] is not None:
                dcf = chams[i].distance(fb)
                if dcf < cg[i] - 0.01: bad.append(f'เส้น R45 ห่างขอบแผ่น {dcf:.2f} มม. (ต้อง ≥ {cg[i]:g}) ที่ X{mi.centroid.x:.0f} Y{mi.centroid.y:.0f}')
        if bad:
            if s['kind'] == 'new': E += [f'แผ่น {sh["index"]}: ' + b for b in bad[:6]]
            else: notes.append(f'แผ่น {sh["index"]} ใช้ผังเดิมจากไฟล์ ซึ่งมีระยะต่ำกว่ามาตรฐาน: ' + bad[0] + (f' และอีก {len(bad) - 1} จุด' if len(bad) > 1 else ''))
    for w, m in job['mats'].items():
        want = collections.Counter()
        for q in m['parts']:
            for it in q['items']: want[it['kind']] += n
        for k, v in want.items():
            if total[(w, k)] != v: E.append(f'{mass.WOODTXT(w)}: เส้นชนิด {k} มี {total[(w, k)]} ต้องมี {v} (= {v // n} × {n} ชุด)')
    return dict(errors=E, notes=notes)
