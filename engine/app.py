"""PPP.Mass entry points for the app (Pyodide worker)."""
import json, math, numpy as np
import mass, check_mass

_S = {}

def _j(o): return json.dumps(o, ensure_ascii=False, separators=(',', ':'))

def open_job(data, fname, skip=None):
    try:
        if skip is None:                         # a new file: read it once, keep the sheets for deleting lines later
            S = mass.eps.sheets(bytes(data))
            for sh in S:
                for n, it in enumerate(sh.get('items', [])): it['_i'] = n
            _S.clear(); _S.update(S=S, fname=fname, skip={}, relax=False)
        J = mass.open_job(b'', _S['fname'], _S['S'], _S['skip'])
        if not J['mats']: return _j(dict(ok=False, error='ไม่พบชิ้นงานในไฟล์' if not _S['skip'] else 'ลบชิ้นงานออกหมดแล้ว — กดคืนเส้นทั้งหมด'))
        _S['job'] = J; _S.pop('eps', None)
        tight, big = _fit_check(J)
        mats = []
        for w, m in J['mats'].items():
            area = sum(p['area'] for p in m['parts'])
            mats.append(dict(wood=w, wood_txt=mass.WOODTXT(w), thick=m['thick'], sheets=(0 if any(sh.get('loose') for sh in m['sheets']) else len(m['sheets'])), parts=len(m['parts']),
                             cham=sum(1 for p in m['parts'] if p['has_r45']), colors=sorted(m['colors']),
                             loose=any(sh.get('loose') for sh in m['sheets']),
                             util=round(100 * area / (max(1, len(m['sheets'])) * mass.SW * mass.SH), 1)))
        return _j(dict(ok=True, base=J['base'], mats=mats, notes=J['notes'], ndel=sum(len(v) for v in _S['skip'].values()),
                       tight=tight, big=big, relax=bool(_S.get('relax')), defects=J.get('defects', [])))
    except ValueError as e:
        return _j(dict(ok=False, error=str(e)))

def _pname(p):
    o = np.asarray(p['outline']); w, h = np.ptp(o[:, 0]), np.ptp(o[:, 1])
    return f'แผ่น {p["sheet"]} ชิ้น {max(w, h):.1f} × {min(w, h):.1f}'

def _fit_check(J):
    """parts that need the 'R45 line ends 15 mm' acceptance (tight) or never fit a 1219 x 2420 sheet (big)"""
    tight, big = [], []; _S['kname'] = {}
    W, H = mass.SW - 2 * mass.INSET, mass.SH - 2 * mass.INSET
    for w, m in J['mats'].items():
        for p in m['parts']:
            _S['kname'][p['key']] = _pname(p)
            f = mass.fits(p)
            if f == 'ok': continue
            o = np.asarray(p['outline']); L = max(np.ptp(o[:, 0]), np.ptp(o[:, 1]))
            fp = min((mass.footprint(p, r) for r in (0, 90)), key=lambda t: max(t['w'] - W, t['h'] - H))
            need = max(fp['w'], fp['h']) + 2 * mass.INSET; over = need - mass.SH
            ov = f'เกินแผ่นไป {over:.1f} มม.' if over >= 0.05 else 'เท่ากับแผ่นพอดี ไม่เหลือที่เผื่อเลย'
            row = dict(key=p['key'], wood=w, name=_pname(p))
            if f == 'tight':
                if _S.get('relax'): p['relax'] = True
                row['msg'] = (f'ชิ้นยาว {L:.1f} มม. · เส้น R45 วิ่งเกือบสุดชิ้น ปลายเส้นต้องห่างขอบแผ่น 30 มม. ทั้งสองปลาย '
                              f'รวมต้องใช้ {need:.1f} มม. {ov}'); tight.append(row)
            else:
                row['msg'] = f'ชิ้นใหญ่เกินแผ่น 1219 × 2420 (รวมระยะขอบแล้วต้องใช้ {need:.0f} มม.) — จัดลงแผ่นไม่ได้'; big.append(row)
    return tight, big

def set_relax(on):
    """user ticked 'accept': tight R45 parts get 15 mm at the ends of their R45 line"""
    _S['relax'] = bool(on)
    return open_job(b'', _S['fname'], skip=True)

def _named(s):
    for k, nm in (_S.get('kname') or {}).items():
        if s.endswith(': ' + str(k)): return s[:-len(str(k))] + nm
    return s

def set_skip(skip_json):
    """delete lines: {sheet index: [item numbers]} -> the job again (parts, woods) without those lines"""
    _S['skip'] = {int(k): set(int(i) for i in v) for k, v in json.loads(skip_json or '{}').items() if v}
    return open_job(b'', _S['fname'], skip=True)

def source_view():
    """the lines of the opened file, sheet by sheet, for choosing lines to delete.
    g = the part a line belongs to (same number = moves together = 'delete whole part'), -1 = not on any part"""
    out = []
    for sh in _S['S']:
        if sh.get('empty'): continue
        k = _S['skip'].get(sh['index'], set())
        cur = dict(sh, items=[it for it in sh['items'] if it['_i'] not in k])
        g = {}
        try:
            parts, _ = mass.parts_of_sheet(cur, sh['index'])
            for n, p in enumerate(parts):
                for it in p['items']: g[it['_i']] = n
        except Exception: pass
        pv = _pv(sh['items'], sh['W'], sh['H'])
        for it, d in zip(sh['items'], pv['d']): d.update(i=it['_i'], g=g.get(it['_i'], -1))
        out.append(dict(index=sh['index'], wood=sh['wood'], **pv))
    return _j(dict(sheets=out, skip={str(a): sorted(b) for a, b in _S['skip'].items()}))

def set_orient(o):
    mass.ORIENT = o if o in ('v', 'h') else 'auto'
    return _j(dict(ok=True, orient=mass.ORIENT))

def _crossed():
    return any(d['t'] == 'cross' for d in (_S.get('job') or {}).get('defects', []))

def table_row(n):
    J = _S['job']
    if _crossed(): return _j(dict(n=int(n), error='มีเส้นขอบชิ้นงานไขว้ตัวเอง — แก้แบบก่อน'))
    try: P = mass.plan(J, int(n), full=False)
    except ValueError as e: return _j(dict(n=int(n), error=_named(str(e))))
    tot = sum(p['nsheets'] for p in P)
    area = sum(sum(q['area'] for q in J['mats'][p['wood']]['parts']) * int(n) for p in P)
    return _j(dict(n=int(n), total=tot, util=round(100 * area / (tot * mass.SW * mass.SH), 1),
                   per=[dict(wood=p['wood'], nsheets=p['nsheets'], util=round(100 * p['util'], 1)) for p in P]))

def _pv(items, W, H):
    out = []
    for it in items:
        p = np.asarray(it['pts'])
        if len(p) > 300:                        # thin for the screen but keep both ends (striding dropped the last stretch)
            from shapely.geometry import LineString
            tol = 0.1
            while True:
                q = np.asarray(LineString(p).simplify(tol, preserve_topology=False).coords)
                if len(q) <= 300 or tol > 2: break
                tol *= 2
            p = q
        out.append(dict(c=it['rgb'] or '#000000', p=np.round(p, 1).ravel().tolist()))
    return dict(W=W, H=H, d=out)

def make(n):
    if _crossed(): return _j(dict(ok=False, error='มีเส้นขอบชิ้นงานไขว้ตัวเอง — แก้แบบก่อน', errors=['มีเส้นขอบชิ้นงานไขว้ตัวเอง — แก้แบบก่อน']))
    try:
        J = _S['job']; n = int(n)
        P = mass.plan(J, n, full=True)
        data, frames = mass.write_eps(J, P, n)
        R = check_mass.check(J, P, data, n)
        _S['eps'] = data
        sheets = []; num = 0
        for p in P:
            for s in p['sheets']:
                num += 1
                items = mass.sheet_items(s)
                W, H = (s['src']['W'], s['src']['H']) if s['kind'] == 'orig' else (mass.SW, mass.SH)
                off = mass.offcut(s)[1] if s['kind'] == 'new' else None      # biggest spare piece left on the board
                sheets.append(dict(no=num, wood=p['wood'], wood_txt=mass.WOODTXT(p['wood']), count=s['count'], cham=s['cham'],
                                   off=([round(off[2]), round(off[3])] if off and off[2] >= 100 and off[3] >= 100 else None),
                                   kind=s['kind'], util=round(100 * s['area'] / (W * H), 1),
                                   parts=(len(s['place']) if s['kind'] == 'new' else sum(1 for q in J['mats'][p['wood']]['parts'] if q['sheet'] == s['src']['index'])),
                                   pv=_pv(items, W, H)))
        mats = [dict(wood=p['wood'], wood_txt=mass.WOODTXT(p['wood']), nsheets=p['nsheets'], orig=p['orig'], kept=p['kept'],
                     util=round(100 * p['util'], 1), parts=p['nparts']) for p in P]
        return _j(dict(ok=not R['errors'], n=n, mats=mats, sheets=sheets, errors=R['errors'], notes=R['notes'],
                       total=sum(p['nsheets'] for p in P), size=len(data)))
    except ValueError as e:
        s = _named(str(e))
        return _j(dict(ok=False, error=s, errors=[s]))
    except Exception as e:                      # geometry library hiccup: report instead of crashing the worker
        msg = 'คำนวณไม่สำเร็จ (' + type(e).__name__ + ') — ลองจำนวนชุดอื่น หรือส่งไฟล์ให้ผู้ดูแลตรวจ'
        return _j(dict(ok=False, error=msg, errors=[msg]))

def last_eps():
    return _S.get('eps', b'')
