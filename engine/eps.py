"""Read a CorelDRAW EPS (one nesting sheet) into stroked paths with colours.
Pure python + numpy (runs in Pyodide).  Units: mm, origin = lower-left of the sheet frame."""
import re, struct, math
import numpy as np

PT = 25.4 / 72.0
OPS_PATH = {'m', 'l', 'L', 'c', 'C', '@c', 'n', 'N'}
OPS_PAINT_STROKE = {'S', 's', 'B', 'b'}
OPS_PAINT_FILL = {'F', 'f'}
# tokens we know and ignore inside objects
OPS_IGNORE = {'@rax', '@E', 'def', 'J', 'j', 'setmiterlimit', 'd', 'R', '@G', '@g', 'O', '@w', 'set_outline',
              'set_solid_fill', 'create_rgb_color', 'create_cmyk_color', '@j', '@J', '@rs', '@sv', '@sm', '@gs',
              '@gr', 'Tl', 'scale', '[]', '[', ']', '/$fm', 'u', 'U', 'A'}

def ps_text(data: bytes) -> str:
    if data[:4] == b'\xc5\xd0\xd3\xc6':           # DOS EPS binary header (Corel export with TIFF preview)
        off, ln = struct.unpack('<II', data[4:12])
        data = data[off:off + ln]
    return data.decode('latin1')

def bezier(p0, p1, p2, p3, tol=0.005):
    """adaptive flattening in pt units (tol 0.005 pt = 0.0018 mm). returns list of points after p0."""
    out = []
    stack = [(float(p0[0]), float(p0[1]), float(p1[0]), float(p1[1]), float(p2[0]), float(p2[1]), float(p3[0]), float(p3[1]), 0)]
    while stack:
        ax, ay, bx, by, cx, cy, dx, dy, depth = stack.pop()
        ux, uy = dx - ax, dy - ay; L = math.hypot(ux, uy)
        if L < 1e-12:
            dist = max(math.hypot(bx - ax, by - ay), math.hypot(cx - ax, cy - ay))
        else:
            dist = max(abs((bx - ax) * uy - (by - ay) * ux), abs((cx - ax) * uy - (cy - ay) * ux)) / L
        if dist <= tol or depth > 18:
            out.append(np.array([dx, dy])); continue
        abx, aby = (ax + bx) / 2, (ay + by) / 2; bcx, bcy = (bx + cx) / 2, (by + cy) / 2; cdx, cdy = (cx + dx) / 2, (cy + dy) / 2
        abcx, abcy = (abx + bcx) / 2, (aby + bcy) / 2; bcdx, bcdy = (bcx + cdx) / 2, (bcy + cdy) / 2
        mx, my = (abcx + bcdx) / 2, (abcy + bcdy) / 2
        stack.append((mx, my, bcdx, bcdy, cdx, cdy, dx, dy, depth + 1))     # second half processed after the first
        stack.append((ax, ay, abx, aby, abcx, abcy, mx, my, depth + 1))
    return out

def parse(data: bytes):
    """returns list of objects: dict(rgb=(r,g,b) or None, stroke=bool, fill=bool, subpaths=[dict(pts Nx2 pt, closed, nbez, nseg)])
    and a report of operator counts."""
    ps = ps_text(data)
    i = ps.find('%%EndPageSetup')
    if i < 0:
        raise ValueError('ไม่ใช่ไฟล์ EPS จาก CorelDRAW (ไม่พบ %%EndPageSetup)')
    if 'CorelDRAW' not in ps[:2000] and 'PPP.Mass' not in ps[:2000]:
        raise ValueError('ไฟล์ EPS นี้ไม่ได้ export จาก CorelDRAW')
    body = ps[i:]
    j = body.find('%%PageTrailer')
    if j > 0: body = body[:j]
    body = re.sub(r'%[^\r\n]*', ' ', body)
    toks = re.findall(r'[^\s\[\]]+|\[|\]', body)
    stack = []; objs = []; cur = None; sub = None; pen = None; start = None
    count = {}; unknown = {}
    rgb_out = None; rgb_fill = None
    def num(t):
        try: return float(t)
        except ValueError: return None
    def flush_sub():
        nonlocal sub
        if sub and len(sub['pts']) >= 2:
            cur['subpaths'].append(dict(pts=np.array(sub['pts']), closed=sub['closed'], nbez=sub['nbez'], nseg=sub['nseg'], raw=sub['raw']))
        sub = None
    def new_obj():
        nonlocal cur
        cur = dict(rgb=None, stroke=False, fill=False, subpaths=[], fillrgb=None)
    new_obj()
    for t in toks:
        v = num(t)
        if v is not None:
            stack.append(v); continue
        if t.startswith('%'):
            continue
        count[t] = count.get(t, 0) + 1
        if t == '@rax':
            if cur['subpaths'] and (cur['stroke'] or cur['fill']): objs.append(cur)
            new_obj(); sub = None; stack.clear(); rgb_out = None; continue
        if t == 'create_rgb_color':
            col = tuple(stack[-3:]); stack.clear(); pending = ('rgb', col); continue
        if t == 'create_cmyk_color':
            c, m_, y, k = stack[-4:]; stack.clear()
            pending = ('rgb', ((1 - c) * (1 - k), (1 - m_) * (1 - k), (1 - y) * (1 - k))); continue
        if t == 'setrgbcolor':                     # PPP.Mass output
            cur['rgb'] = tuple(stack[-3:]); stack.clear(); continue
        if t == 'set_outline':
            cur['rgb'] = pending[1]; continue
        if t == 'set_solid_fill':
            cur['fillrgb'] = pending[1]; continue
        if t == 'm':
            flush_sub(); x, y = stack[-2:]; stack.clear()
            pen = np.array([x, y]); start = pen.copy()
            sub = dict(pts=[pen.copy()], closed=False, nbez=0, nseg=0, raw=[('m', x, y)]); continue
        if t in ('l', 'L'):
            x, y = stack[-2:]; stack.clear(); pen = np.array([x, y])
            sub['pts'].append(pen.copy()); sub['nseg'] += 1; sub['raw'].append(('l', x, y)); continue
        if t in ('c', 'C'):
            x1, y1, x2, y2, x3, y3 = stack[-6:]; stack.clear()
            pts = bezier(pen, (x1, y1), (x2, y2), (x3, y3))
            sub['pts'].extend(pts); sub['nbez'] += 1; pen = np.array([x3, y3]); sub['raw'].append(('c', x1, y1, x2, y2, x3, y3)); continue
        if t == '@c':
            if sub is not None:
                if np.linalg.norm(sub['pts'][-1] - start) > 1e-6: sub['pts'].append(start.copy())
                sub['closed'] = True; pen = start.copy(); sub['raw'].append(('z',))
            continue
        if t in OPS_PAINT_STROKE:
            if t in ('s', 'b') and sub is not None:
                if np.linalg.norm(sub['pts'][-1] - start) > 1e-6: sub['pts'].append(start.copy())
                if not sub['closed']: sub['raw'].append(('z',))
                sub['closed'] = True
            flush_sub(); cur['stroke'] = True
            if t in ('B', 'b'): cur['fill'] = True
            stack.clear(); continue
        if t in OPS_PAINT_FILL:
            flush_sub(); cur['fill'] = True; stack.clear(); continue
        if t in ('n', 'N'):
            sub = None; stack.clear(); continue
        if t in OPS_IGNORE or t.startswith('/') or t in ('end', 'showpage', '@EndSysCorelDict', 'PushMappingMode', 'PopMappingMode',
                                                         'setlinewidth', 'setlinejoin', 'setlinecap', 'gsave', 'grestore', 'newpath'):
            stack.clear(); continue
        unknown[t] = unknown.get(t, 0) + 1; stack.clear()
    if cur['subpaths'] and (cur['stroke'] or cur['fill']): objs.append(cur)
    if unknown:
        raise ValueError('EPS มีคำสั่งที่ยังไม่รู้จัก: ' + ', '.join(f'{k}×{v}' for k, v in unknown.items()))
    return objs, count

# ------------------------------------------------------------------ classification by colour
def hexrgb(rgb):
    return '#%02X%02X%02X' % tuple(int(round(v * 255)) for v in rgb)

def near(rgb, ref, tol=0.06):
    return all(abs(a - b) <= tol for a, b in zip(rgb, ref))

LABEL_RGB = (0.396, 0.0, 0.0)
BLUE_RGB = (0.0, 0.0, 1.0)
PURPLE_RGB = (0.6, 0.0, 0.8)
BROWN_RGBS = [(0.6, 0.4, 0.2), (0.5608, 0.4078, 0.2196)]
WOOD = [  # body colour -> (material, thickness)
    ((0.3412, 0.8392, 0.4118), 'MDF6', 6.0),
    ((0.0392, 0.4902, 0.7098), 'MDF4', 4.0),
    ((1.0, 0.1686, 0.1686), 'MDF9', 9.0),
    ((1.0, 0.549, 0.0), 'PLY9', 9.0),
    ((1.0, 0.4, 0.0), 'PLY9', 9.0),
    ((1.0, 0.4118, 0.7059), 'PLY5', 5.0),
    ((1.0, 0.8, 0.0), 'กระดาษอัด 2.5', 2.5),
]

def guess_wood(rgb):
    """wood by hue family (user rules 11/12/2569: any green = MDF6, magenta/pink = PLY5)"""
    r, g, b = rgb
    if g > r + 0.15 and g > b + 0.1: return ('MDF6', 6.0)                    # every green shade
    if r > 0.75 and b > 0.5 and g < 0.6: return ('PLY5', 5.0)                # magenta #FF00FF / pink
    if r > 0.75 and g < 0.35 and b < 0.35: return ('MDF9', 9.0)              # red
    if r > 0.85 and 0.3 <= g <= 0.75 and b < 0.25: return ('PLY9', 9.0)      # orange
    if r > 0.75 and g > 0.75 and b < 0.35: return ('กระดาษอัด2.5', 2.5)       # yellow (only when it is the sheet colour)
    if b > r + 0.2 and b >= g: return ('MDF4', 4.0)                           # blue-ish body (not pure blue = pocket)
    if 0.3 < r < 0.6 and 0.12 < g < 0.35 and abs(g - b) < 0.08 and r > g + 0.1: return ('กระดาษอัด2.5', 2.5)  # #663333
    return (None, None)

def is_red(rgb): return rgb is not None and rgb[0] > 0.75 and rgb[1] < 0.35 and rgb[2] < 0.35
def is_yellow(rgb): return rgb is not None and rgb[0] > 0.75 and rgb[1] > 0.75 and rgb[2] < 0.35

def circle_of(pts):
    """closed path that is a circle (Corel: 4 beziers, sometimes a loose approximation) -> (cx, cy, r) else None"""
    lo, hi = pts.min(0), pts.max(0); c = (lo + hi) / 2
    if abs((hi - lo)[0] - (hi - lo)[1]) > 0.01 * max(hi - lo): return None
    d = np.linalg.norm(pts - c, axis=1); r = float((hi - lo).mean() / 2)
    if r > 0 and np.max(np.abs(d - r)) < max(0.002, 0.01 * r):
        return (float(c[0]), float(c[1]), r)
    return None

def _is_black(rgb): return rgb is not None and max(rgb) < 0.15

def _special(rgb):
    """colours that are never the sheet's part colour"""
    return rgb is None or near(rgb, LABEL_RGB) or near(rgb, BLUE_RGB) or near(rgb, PURPLE_RGB) or \
        any(near(rgb, b) for b in BROWN_RGBS) or _is_black(rgb)

def sheets(data: bytes):
    """All sheets in one EPS. A sheet = a black rectangle frame, or several frames that touch (scrap boards
    stacked into one job). Returns list of dict(items, W, H, x0, y0, body_rgb, wood, thick, notes, kinds), left->right."""
    objs, count = parse(data)
    subs = [(o['rgb'], s['closed'], s['pts'], s['raw']) for o in objs if o['stroke'] for s in o['subpaths']]
    fills = [(o['fillrgb'], s['pts'], s['raw']) for o in objs if o['fill'] and not o['stroke'] for s in o['subpaths']]
    if not subs:
        raise ValueError('ไม่พบเส้นในไฟล์ EPS')
    frames = []
    for k, (rgb, closed, p, _r) in enumerate(subs):
        if not (_is_black(rgb) and closed): continue
        lo, hi = p.min(0), p.max(0); w, h = (hi - lo) * PT
        if w < 150 or h < 150: continue
        # axis-aligned rectangle: every vertex on the bbox corners
        q = np.round(p, 2); corners = {(round(lo[0], 2), round(lo[1], 2)), (round(hi[0], 2), round(lo[1], 2)),
                                       (round(hi[0], 2), round(hi[1], 2)), (round(lo[0], 2), round(hi[1], 2))}
        if all(tuple(v) in corners for v in q) and len({tuple(v) for v in q}) == 4:
            frames.append(dict(k=k, lo=lo, hi=hi))
    if not frames:
        return _loose_sheets(subs)
    # cluster frames that touch
    tol = 1.0 / PT
    grp = list(range(len(frames)))
    def find(i):
        while grp[i] != i: i = grp[i]
        return i
    for i in range(len(frames)):
        for j in range(i + 1, len(frames)):
            a, b = frames[i], frames[j]
            if a['lo'][0] - tol <= b['hi'][0] and b['lo'][0] - tol <= a['hi'][0] and a['lo'][1] - tol <= b['hi'][1] and b['lo'][1] - tol <= a['hi'][1]:
                grp[find(i)] = find(j)
    clusters = {}
    for i, f in enumerate(frames): clusters.setdefault(find(i), []).append(f)
    frame_ids = {f['k'] for f in frames}
    out = []
    for fl in clusters.values():
        lo = np.min([f['lo'] for f in fl], 0); hi = np.max([f['hi'] for f in fl], 0)
        out.append(dict(lo=lo, hi=hi, frames=fl, subs=[]))
    out.sort(key=lambda c: (round(c['lo'][0] * PT / 50), -c['hi'][1]))
    stray = 0
    m = 3.0 / PT
    for k, (rgb, closed, p, raw) in enumerate(subs):
        if k in frame_ids: continue
        plo, phi = p.min(0), p.max(0)
        home = [c for c in out if plo[0] >= c['lo'][0] - m and phi[0] <= c['hi'][0] + m and plo[1] >= c['lo'][1] - m and phi[1] <= c['hi'][1] + m]
        if home: home[0]['subs'].append((rgb, closed, p, raw))
        else: stray += 1
    res = []
    for n, c in enumerate(out, 1):
        sh = _sheet(c['subs'], c['lo'], c['hi'])
        sh['index'] = n; sh['nframes'] = len(c['frames'])
        sh['frames'] = [((f['lo'] - c['lo']) * PT).round(3).tolist() + ((f['hi'] - c['lo']) * PT).round(3).tolist() for f in c['frames']]
        res.append(sh)
    if stray:
        res[0]['notes'].append(f'มีเส้นอยู่นอกกรอบแผ่น {stray} เส้น (ไม่นำมาตัด)')
    return res

def _loose_sheets(subs):
    """No frame in the file: the parts were sent loose. One colour of closed loops = one wood; every other
    line (labels, purple, chamfer...) goes with the colour of the part it sits in or on.
    Each colour becomes one virtual 'sheet' (loose=True) that is only used as a parts list."""
    from shapely.geometry import Polygon, Point
    from shapely.strtree import STRtree
    body = {}
    for k, (rgb, closed, p, raw) in enumerate(subs):
        if closed and rgb is not None and not _special(rgb) and not _is_black(rgb) and not is_yellow(rgb) \
                and not near(rgb, LABEL_RGB) and not near(rgb, PURPLE_RGB) and not near(rgb, BLUE_RGB) \
                and not any(near(rgb, b) for b in BROWN_RGBS) and len(p) >= 3:
            body.setdefault(tuple(round(v, 3) for v in rgb), []).append(k)
    if not body:
        raise ValueError('ไม่พบกรอบแผ่น (สี่เหลี่ยมเส้นสีดำ) และไม่พบชิ้นงาน (เส้นปิดสีไม้) ในไฟล์ EPS')
    groups = {c: set(ks) for c, ks in body.items()}
    polys, owner = [], []
    for c, ks in body.items():
        for k in ks:
            pg = Polygon(subs[k][2]).buffer(0)
            if pg.geom_type != 'Polygon': pg = max(getattr(pg, 'geoms', [pg]), key=lambda g: g.area)   # a self-crossing outline splits in two
            if pg.area > 0: polys.append(pg); owner.append(c)
    tree = STRtree(polys)
    stray = 0
    for k, (rgb, closed, p, raw) in enumerate(subs):
        if any(k in g for g in groups.values()): continue
        rp = Point(p[len(p) // 2]); best = None
        for j in tree.query(rp.buffer(2.0 / PT)):
            d = polys[j].exterior.distance(rp) if not polys[j].contains(rp) else 0.0
            if d <= 2.0 / PT and (best is None or (d, polys[j].area) < best[:2]): best = (d, polys[j].area, owner[j])
        if best is None: stray += 1
        else: groups[best[2]].add(k)
    res = []
    for n, (c, ks) in enumerate(sorted(groups.items(), key=lambda kv: -len(body[kv[0]])), 1):
        sel = [subs[k] for k in sorted(ks)]
        P = np.vstack([q[2] for q in sel]); lo, hi = P.min(0), P.max(0)
        sh = _sheet(sel, lo, hi)
        sh.update(index=n, nframes=0, loose=True, frames=[])
        res.append(sh)
    if stray:
        res[0]['notes'].append(f'มีเส้น {stray} เส้นที่ไม่ได้อยู่บนชิ้นงานใด (ไม่นำมาตัด)')
    return res

def _sheet(subs, lo, hi):
    notes = []
    fx0, fy0 = lo; W, H = (hi - lo) * PT
    cnt = {}
    for rgb, closed, p, raw in subs:
        if closed and not _special(rgb):
            k = tuple(round(v, 3) for v in rgb); cnt[k] = cnt.get(k, 0) + 1
    if not cnt:
        return dict(items=[], W=round(W, 3), H=round(H, 3), body_rgb=None, wood=None, thick=None,
                    notes=['แผ่นนี้ไม่มีเส้นชิ้นงาน'], kinds={}, empty=True)
    # part colour = most closed loops; red counts (MDF9 parts are red) and yellow only if nothing else
    # (yellow inside a part = inside cut with tabs)
    pick = {k: v for k, v in cnt.items() if not is_yellow(k)} or cnt
    body = max(pick, key=pick.get)
    wood, thick = guess_wood(body)
    items = []; kinds = {}
    red_body = is_red(body)
    other_closed = {}
    for rgb, closed, p, raw in subs:
        if rgb is not None and near(rgb, body, 0.01): kind = 'BODY'
        elif rgb is not None and near(rgb, LABEL_RGB): kind = 'LABEL'
        elif rgb is not None and near(rgb, BLUE_RGB): kind = 'POCKET'
        elif rgb is not None and near(rgb, PURPLE_RGB): kind = 'PURPLE'
        elif rgb is not None and any(near(rgb, b) for b in BROWN_RGBS): kind = 'KERF'
        elif _is_black(rgb): kind = 'R45' if red_body else 'BLACK'      # red (MDF9) parts carry a black chamfer line
        elif is_red(rgb) and not red_body: kind = 'R45'                 # chamfer line on every other sheet
        elif is_yellow(rgb) and closed and not is_yellow(body): kind = 'INTABS'   # inside cut with tabs
        elif closed:
            kind = 'BODY'                      # closed loop in another colour = still a part / hole of this sheet
            k = hexrgb(rgb); other_closed[k] = other_closed.get(k, 0) + 1
        else: kind = 'OTHER'
        mm = (p - [fx0, fy0]) * PT
        it = dict(kind=kind, pts=mm, closed=bool(closed), circle=None, rgb=hexrgb(rgb) if rgb else None,
                  raw=[(q[0],) + tuple((v - (fx0 if i % 2 == 0 else fy0)) * PT for i, v in enumerate(q[1:])) for q in raw])
        if closed and kind == 'BODY':
            c = circle_of(mm)
            if c: it['circle'] = c
        items.append(it); kinds[kind] = kinds.get(kind, 0) + 1
    ask = []
    if other_closed:
        def wn(k):
            w = guess_wood(tuple(int(k[i:i + 2], 16) / 255 for i in (1, 3, 5)))[0]
            return w.replace("กระดาษอัด2.5", "กระดาษอัด 2.5") if w else None
        bw = (wood or '').replace("กระดาษอัด2.5", "กระดาษอัด 2.5")
        for k, v in other_closed.items():
            mine = [it for it in items if it['kind'] == 'BODY' and it['rgb'] == k]
            holes = [it for it in mine if it['circle'] and it['circle'][2] <= 1.6]
            parts = len(mine) - len(holes)
            w = wn(k)
            if parts == 0 or (w is not None and w == bw):
                notes.append(f'เส้นปิดสี {k}' + (f' ({w})' if w else '') + f' {v} เส้น ไม้ชนิดเดียวกับแผ่น — ตัดรวมกับแผ่นนี้')
                continue
            ask.append(dict(id='color:' + k, color=k,
                            text=f'พบเส้นปิดสี {k}' + (f' ({w})' if w else '') + f' {parts} ชิ้น' +
                                 (f' + รูเล็ก {len(holes)} รู' if holes else '') + f' ในแผ่นสี {hexrgb(body)}' + (f' ({bw})' if bw else '') +
                                 ' — จะให้ทำอย่างไร?',
                            options=[dict(v='cut', t='ตัดเป็นชิ้นงาน (นอก/ใน อัตโนมัติ)'),
                                     dict(v='intabs', t='ตัดใน + tab (เหมือนเส้นเหลือง)'),
                                     dict(v='purple', t='ตัดกลางเส้น + tab (เหมือนเส้นม่วง)'),
                                     dict(v='skip', t='ไม่ตัด (ทำแยกแผ่น)')]))
    if kinds.get('OTHER'):
        notes.append(f'มีเส้นเปิดสีอื่น {kinds["OTHER"]} เส้น (ไม่รู้ว่าเป็นคำสั่งอะไร ไม่ตัด)')
    if red_body and kinds.get('R45'):
        # black line counts as a chamfer only if it runs along a part edge (arrows / marks stay uncut)
        import shapely
        from shapely.geometry import LineString, MultiLineString
        edges = MultiLineString([LineString(it['pts']) for it in items if it['kind'] == 'BODY'])
        for it in items:
            if it['kind'] == 'R45':
                q = it['pts'][::max(1, len(it['pts']) // 40)]
                if float(np.max(shapely.distance(shapely.points(q), edges))) > 0.2:
                    it['kind'] = 'BLACK'; kinds['R45'] -= 1; kinds['BLACK'] = kinds.get('BLACK', 0) + 1
        if not kinds['R45']: del kinds['R45']
    if kinds.get('BLACK'):
        notes.append(f'มีเส้นสีดำ {kinds["BLACK"]} เส้นในกรอบ เช่น ลูกศร (ไม่ตัด)')
    items = [it for it in items if it['kind'] not in ('BLACK', 'OTHER')]
    return dict(items=items, W=round(W, 3), H=round(H, 3), body_rgb=hexrgb(body), wood=wood, thick=thick,
                notes=notes, kinds=kinds, empty=False, ask=ask)

def sheet_items(data: bytes):
    """single-sheet convenience (first sheet)"""
    return sheets(data)[0]
