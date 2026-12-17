#!/usr/bin/env python3
"""Compare two-sided orthographic nearest-island order in a saved mesh comparison.

Use capture-relative world axes, not camera metadata. Origin = midpoint of the
L/R anchors, H = horizontal unit vector R -> L, V = world up. F = H cross V
negated (V cross H); the viewer on +F sees greatest d = dot(vertex-origin,F).
The opposite-side control sees least d on exactly the same rays (no mirroring).
No welding, depth clipping, normals, materials, culling or alpha tests. Each
winner is the nearest *surface of an indexed island*, not a tracked triangle.
Results concern sampled rays, not solid intersection or collision. Counts in
'allPairReversals' include obscured pairs; unlike frontmost counts they can
overlap at the same pixel.

Example: python scripts/analyze-breast-front.py capture.json --all-pairs
"""
import argparse
from collections import Counter
from functools import lru_cache
from itertools import combinations
import json
import math
from pathlib import Path


TILE = 16
EMPTY, TIED = -1, -2
CATEGORIES = ('both_empty', 'same_winner', 'tie_either_endpoint', 'ray_gained',
              'ray_lost', 'old_island_lost', 'new_island_gained',
              'old_lost_and_new_gained', 'strict_reversal')


def xyz(value):
    if len(value) != 3 or not all(math.isfinite(x) for x in value):
        raise ValueError('expected a finite 3D vector')
    return value


def basis(anchors):
    l, r = map(xyz, anchors)
    o = [(a + b) / 2 for a, b in zip(l, r)]
    x, z = l[0] - r[0], l[2] - r[2]
    n = math.hypot(x, z)
    if not n:
        raise ValueError('anchors must be separated in the XZ plane')
    return o, [x / n, 0, z / n], [z / n, 0, -x / n]


def islands(n, indices):
    """Shared index (including a shared corner), never coordinate proximity."""
    if len(indices) % 3 or any(type(i) is not int or not 0 <= i < n for i in indices):
        raise ValueError('expected complete triangles with in-range integer indices')
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    faces = list(zip(indices[0::3], indices[1::3], indices[2::3]))
    for face in faces:
        a, b, c = map(root, face)
        parent[a] = parent[b] = parent[c] = min(a, b, c)
    return [(root(a), a, b, c) for a, b, c in faces]


def prepare(vertices, faces, frame, crop, w, h):
    """Map pixel centers to integer columns/rows; bucket triangles by row band."""
    o, right, front = frame
    u0, u1, v0, v1 = crop
    points = []
    for vertex in vertices:
        x, y, z = [a - b for a, b in zip(xyz(vertex), o)]
        u = x * right[0] + z * right[2]
        points.append(((u - u0) * w / (u1 - u0) - 0.5,
                       (v1 - y) * h / (v1 - v0) - 0.5,
                       x * front[0] + z * front[2]))
    bands = [[] for _ in range((h + TILE - 1) // TILE)]
    for island, i, j, k in faces:
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = points[i], points[j], points[k]
        left = max(0, math.ceil(min(ax, bx, cx) - 1e-9))
        top = max(0, math.ceil(min(ay, by, cy) - 1e-9))
        rightmost = min(w - 1, math.floor(max(ax, bx, cx) + 1e-9))
        bottom = min(h - 1, math.floor(max(ay, by, cy) + 1e-9))
        if left > rightmost or top > bottom:
            continue
        dx1, dy1 = bx - ax, by - ay
        dx2, dy2 = cx - ax, cy - ay
        det = dx1 * dy2 - dx2 * dy1
        if abs(det) <= 1e-12:  # effectively zero projected area, in pixels squared
            continue
        tri = (island, left, rightmost, top, bottom, ax, ay, az, bz - az, cz - az,
               dy2 / det, -dx2 / det, -dy1 / det, dx1 / det)
        for band in range(top // TILE, bottom // TILE + 1):
            bands[band].append(tri)
    return bands


def raster(triangles, row, w, h):
    """Each cell holds island -> (maximum d, maximum -d) across covering faces."""
    cells = [{} for _ in range(w * min(TILE, h - row))]
    for island, x0, x1, y0, y1, ax, ay, az, dz1, dz2, sx, sy, tx, ty in triangles:
        for y in range(max(row, y0), min(row + TILE - 1, y1) + 1):
            ys, yt = (y - ay) * sy, (y - ay) * ty
            offset = (y - row) * w
            for x in range(x0, x1 + 1):
                s, t = (x - ax) * sx + ys, (x - ax) * tx + yt
                if s < -1e-12 or t < -1e-12 or s + t > 1 + 1e-12:
                    continue
                d = az + s * dz1 + t * dz2
                cell = cells[offset + x]
                old = cell.get(island)
                if old is None:
                    cell[island] = d, -d
                elif d > old[0] or -d > old[1]:
                    cell[island] = max(d, old[0]), max(-d, old[1])
    return cells


def winner(hits, side, eps):
    if len(hits) < 2:
        return next(iter(hits), EMPTY)
    best = second = -math.inf
    for i, depths in hits.items():
        d = depths[side]
        if d > best:
            best, second, idx = d, best, i
        elif d > second:
            second = d
    return TIED if best - second <= eps else idx


def classify(a, b, old, new):
    if TIED in (old, new):
        return 'tie_either_endpoint'
    if old == new:
        return 'both_empty' if old == EMPTY else 'same_winner'
    if old == EMPTY or new == EMPTY:
        return 'ray_gained' if old == EMPTY else 'ray_lost'
    if old not in b:
        return 'old_lost_and_new_gained' if new not in a else 'old_island_lost'
    return 'new_island_gained' if new not in a else 'strict_reversal'


def pair_name(i, j):
    return f'{i}->{j}'


@lru_cache(None)
def color(i):
    if i < 0:
        return (12, 16, 22) if i == EMPTY else (199, 130, 240)
    n = (i + 31) * 2654435761
    return tuple(55 + ((n >> shift) & 191) for shift in (16, 8, 0))


def analyze(data, size, crop, eps, all_pairs=False, png=None):
    w, h = size
    u0, u1, v0, v1 = crop
    if min(w, h) < 1 or not (u0 < u1 and v0 < v1 and eps >= 0
                              and all(map(math.isfinite, (*crop, eps)))):
        raise ValueError('invalid resolution, crop limits or depth tolerance')
    poses = data['baselineVertices'], data['stretchedVertices']
    if len(poses[0]) != len(poses[1]):
        raise ValueError('vertex counts differ')
    frame = basis(data['breastCentersLR'])
    faces = islands(len(poses[0]), data['indices'])
    bands = [prepare(p, faces, frame, crop, w, h) for p in poses]
    views = [{
        'pixels': dict.fromkeys(CATEGORIES, 0), 'frontReversalPairs': Counter(),
        'examples': {}, **({'allPairReversals': Counter()} if all_pairs else {})
    } for _ in range(2)]
    if png:
        from PIL import Image, ImageDraw
        panels = [Image.new('RGB', (w, h)) for _ in range(3)]
        buffers = [panel.load() for panel in panels]
    for band, (tris0, tris1) in enumerate(zip(*bands)):
        row = band * TILE
        blocks = [raster(t, row, w, h) for t in (tris0, tris1)]
        for k, (a, b) in enumerate(zip(*blocks)):
            x, y = k % w, row + k // w
            for side, view in enumerate(views):
                old, new = winner(a, side, eps), winner(b, side, eps)
                kind = classify(a, b, old, new)
                view['pixels'][kind] += 1
                if kind == 'strict_reversal':
                    key = pair_name(old, new)
                    view['frontReversalPairs'][key] += 1
                    # Retain the strongest sample by the lesser of its two gaps.
                    before, after = [[hits[i][side] for i in (old, new)] for hits in (a, b)]
                    score = min(before[0] - before[1], after[1] - after[0])
                    prev = view['examples'].get(key)
                    if prev is None or score > prev['minGap']:
                        view['examples'][key] = dict(pixel=[x, y], uv=[u0 + (x+.5)*(u1-u0)/w,
                            v1 - (y+.5)*(v1-v0)/h], baseline=before, stretched=after, minGap=score)
                if all_pairs:
                    for i, j in combinations(a.keys() & b.keys(), 2):
                        d0, d1 = a[i][side] - a[j][side], b[i][side] - b[j][side]
                        if d0 > eps and d1 < -eps:
                            view['allPairReversals'][pair_name(i, j)] += 1
                        elif d1 > eps and d0 < -eps:
                            view['allPairReversals'][pair_name(j, i)] += 1
                if png and side == 0:
                    buffers[0][x, y], buffers[1][x, y] = color(old), color(new)
                    buffers[2][x, y] = {'strict_reversal': (248, 77, 87),
                        'same_winner': (64, 74, 84), 'both_empty': color(EMPTY),
                        'tie_either_endpoint': color(TIED)}.get(kind, (255, 194, 66))
    if png:
        canvas = Image.new('RGB', (max(w * 3, 600), h + 55), color(EMPTY))
        draw = ImageDraw.Draw(canvas)
        for i, (panel, title) in enumerate(zip(panels, ('Baseline', 'Stretched', 'Change class'))):
            canvas.paste(panel, (i*w, 22))
            draw.text((i*w+3, 4), title, fill='white')
        draw.text((3, h+25), 'Approximate front; arbitrary island colors. Change: red = strict depth swap, '
                  'gold = coverage change, purple = tie, gray = same winner.', fill='white')
        canvas.save(png, format='PNG')
    return dict(resolution=list(size), cropUV=list(crop), depthTolerance=eps,
                origin=frame[0], H=frame[1], V=[0, 1, 0], F=frame[2],
                faces=len(faces), indexedIslands=len({f[0] for f in faces}),
                approximateFront=views[0], oppositeSideControl=views[1])


def self_test():
    # H=+X, F=-Z. Two independent indexed quads (opposite windings), both
    # spanning the entire 4x4 grid. Cases: change depth, leave crop, tie.
    def quad(d, offset=0):
        return [[x+offset, y, -d] for x, y in ((-1,-1), (1,-1), (1,1), (-1,1))]
    mesh = dict(breastCentersLR=[[1,0,0], [-1,0,0]],
                indices=[0,1,2, 0,2,3, 4,6,5, 4,7,6], baselineVertices=quad(1)+quad(0))
    results = {}
    for name, layer, expected, opposite in (
        ('swap', quad(-1), 'strict_reversal', 'strict_reversal'),
        ('disappear', quad(1,4), 'old_island_lost', 'same_winner'),
        ('tie', quad(0), 'tie_either_endpoint', 'tie_either_endpoint')):
        mesh['stretchedVertices'] = layer + quad(0)
        report = analyze(mesh, (4,4), (-1,1,-1,1), 1e-6, True)
        for side, category, pair in [('approximateFront', expected, '0->4'),
                                     ('oppositeSideControl', opposite, '4->0')]:
            v = report[side]
            pairs = {pair:16} if name == 'swap' else {}
            if (v['pixels'][category] != 16 or v['frontReversalPairs'] != pairs
                    or v['allPairReversals'] != pairs):
                raise AssertionError((name, side, v))
        results[name] = {'front': {expected:16}, 'opposite': {opposite:16}}
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('capture', type=Path, nargs='?')
    p.add_argument('--resolution', nargs=2, type=int, metavar=('W', 'H'), default=(512, 384))
    p.add_argument('--crop', nargs=4, type=float, metavar=('U0','U1','V0','V1'),
                   default=(-.16, .16, -.12, .12), help='limits relative to anchor midpoint, capture units')
    p.add_argument('--depth-epsilon', type=float, default=1e-6, help='absolute tie tolerance, capture units')
    p.add_argument('--all-pairs', action='store_true', help='also count strict pair swaps behind other islands')
    p.add_argument('--png', type=Path, help='save approximate-front map with category legend (requires Pillow)')
    p.add_argument('--self-test', action='store_true', help='run synthetic endpoint and opposite-side controls')
    args = p.parse_args()
    if args.self_test:
        result = self_test()
    elif args.capture:
        result = analyze(json.loads(args.capture.read_bytes()), args.resolution, args.crop,
                         args.depth_epsilon, args.all_pairs, args.png)
    else:
        p.error('provide a capture JSON path or --self-test')
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
