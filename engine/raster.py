"""True-shape nesting on a grid (bottom-left fill, FFT collision test).
Each part's keep-out shape = its material (holes stay usable) grown by 7.5 mm, and by 22.5 mm around a chamfer line,
so any two shapes that share no grid cell are >= 15 mm apart (>= 30 mm from a chamfer line).
The frame band of 7.5 mm is blocked, giving 15 mm (30 mm for chamfer) to the frame. Grid snapping is conservative:
a cell is blocked when the shape touches it. Exact distances are checked afterwards on the real geometry."""
import math
import numpy as np
import shapely
from shapely.geometry import Polygon, LineString
from mass import SW, SH, HALF, CHALF, rot_pts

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

def material_shape(part):
    """even-odd union of the part's closed body loops (outer minus holes plus parts sitting in holes)"""
    loops = [_areas(shapely.make_valid(Polygon(it['pts'])).buffer(0)) for it in part['items'] if it['kind'] == 'BODY' and it['closed']]
    loops.sort(key=lambda p: -p.area)
    shp = loops[0]
    for q in loops[1:]:
        if q.area < 1.0: continue
        shp = symdiff(shp, q)
    return shp

def keepout(part, rot):
    shp = material_shape(part)
    if rot:
        shp = shapely.affinity.rotate(shp, rot, origin=(0, 0))
    k = shp.buffer(HALF, quad_segs=8)
    for c in part['cham_lines']:
        c = rot_pts(c, rot)
        try: k = shapely.union(k, LineString(c).buffer(CHALF, quad_segs=8), grid_size=0.001)
        except Exception: k = shapely.union(k.buffer(0), LineString(c).buffer(CHALF, quad_segs=8).buffer(0), grid_size=0.01)
    return k

def mask_of(shape, cell):
    """boolean grid of cells the shape touches (exact box test), origin at the shape's bbox min"""
    x0, y0, x1, y1 = shape.bounds
    w = int(math.ceil((x1 - x0) / cell)) + 1; h = int(math.ceil((y1 - y0) / cell)) + 1
    xs = x0 + np.arange(w) * cell; ys = y0 + np.arange(h) * cell
    X, Y = np.meshgrid(xs, ys)
    boxes = shapely.box(X.ravel(), Y.ravel(), X.ravel() + cell, Y.ravel() + cell)
    shapely.prepare(shape)
    m = shapely.intersects(shape, boxes).reshape(h, w)
    return m, (x0, y0)

class Grid:
    def __init__(self, cell):
        self.c = cell
        self.W = int(SW // cell); self.H = int(SH // cell)
        self.occ = np.zeros((self.H, self.W), np.float32)
        # frame band: cells reaching outside [HALF, S - HALF]
        xs0 = np.arange(self.W) * cell; ys0 = np.arange(self.H) * cell
        badx = (xs0 < HALF) | (xs0 + cell > SW - HALF); bady = (ys0 < HALF) | (ys0 + cell > SH - HALF)
        self.occ[:, badx] = 1; self.occ[bady, :] = 1
        self.F = None; self.used = []; self.area = 0.0; self.cham = False; self.free = float((self.occ == 0).sum())
        self.nofit = set()          # (part key, rot) that did not fit: occupancy only grows, so they never will
    def fft(self):
        if self.F is None: self.F = np.fft.rfft2(self.occ)
        return self.F
    def find(self, M, MF, strat='bottom'):
        """lowest-then-leftmost grid spot where mask M fits. MF = rfft2 of M padded to grid, conj"""
        h, w = M.shape
        if h > self.H or w > self.W or M.sum() > self.free: return None
        C = np.fft.irfft2(self.fft() * MF, s=self.occ.shape)
        valid = C[:self.H - h + 1, :self.W - w + 1] < 0.5
        if not valid.any(): return None
        ys, xs = np.nonzero(valid)
        return ys, xs
    def place(self, M, y, x):
        h, w = M.shape
        self.occ[y:y + h, x:x + w] = np.maximum(self.occ[y:y + h, x:x + w], M)
        self.F = None; self.free = float((self.occ == 0).sum())

def pick(g, r, strat, key=None):
    if (key, r['rot']) in g.nofit: return None
    f = g.find(r['M'], r['MF'])
    if f is None:
        g.nofit.add((key, r['rot'])); return None
    ys, xs = f; h, w = r['M'].shape
    if strat == 'bottom': sc = ys * 100000 + xs
    elif strat == 'left': sc = xs * 100000 + ys
    elif strat == 'top': sc = (ys + h) * 100000 + xs
    else: sc = (xs + w) * 100000 + ys
    k = int(np.argmin(sc))
    return (int(sc[k]), int(ys[k]), int(xs[k]))

def prep(parts, cell):
    H, W = int(SH // cell), int(SW // cell)
    for p in parts:
        R = []
        for rot in (0, 90, 180, 270):
            k = keepout(p, rot); M, org = mask_of(k, cell)
            if M.shape[0] > H or M.shape[1] > W: continue
            Mp = np.zeros((H, W), np.float32); Mp[:M.shape[0], :M.shape[1]] = M
            R.append(dict(rot=rot, M=M.astype(np.float32), MF=np.conj(np.fft.rfft2(Mp)), org=org))
        if not R: raise ValueError(f'ชิ้นงานใหญ่เกินแผ่น: {p["key"]}')
        p['_r'] = R

def nest(parts, n, cell=5.0, order_key=None, strat='bottom', window=None):
    if not parts or any(p.get('_cell') != cell for p in parts):
        prep(parts, cell)
        for p in parts: p['_cell'] = cell
    insts = [(p, c) for c in range(n) for p in parts]
    insts.sort(key=order_key or (lambda i: (not i[0]['has_r45'], -i[0]['aout'])))
    bins = []
    for inst in insts:
        p = inst[0]; target = None
        for g in (bins if window is None else bins[-window:]):
            best = None
            for r in p['_r']:
                f = pick(g, r, strat, p['key'])
                if f is not None and (best is None or f[0] < best[0]): best = (f[0], r, f[1], f[2])
            if best is not None: target = (g, best); break
        if target is None:
            g = Grid(cell); bins.append(g); best = None
            for r in p['_r']:
                f = pick(g, r, strat, p['key'])
                if f is not None and (best is None or f[0] < best[0]): best = (f[0], r, f[1], f[2])
            if best is None: raise ValueError(f'วางชิ้น {p["key"]} ไม่ได้')
            target = (g, best)
        g, (_, r, y, x) = target
        g.place(r['M'], y, x)
        g.used.append((inst, r['rot'], x * cell - r['org'][0], y * cell - r['org'][1]))
        g.area += p['area']; g.cham = g.cham or p['has_r45']
    return bins
