"""Write a standalone GLB of a cropped baked mesh; colors indicate membership only."""

import json
import math
from numbers import Real
from pathlib import Path
import struct


_VEC3 = struct.Struct('<3f')


def _finite(value):
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def _validate_vectors(rows, label):
    for i, row in enumerate(rows):
        if not isinstance(row, (list, tuple)) or len(row) != 3 or not all(map(_finite, row)):
            raise ValueError(f'{label}[{i}] must be a finite 3-vector')


def _pack_positions(rows):
    try:
        return b''.join(_VEC3.pack(*row) for row in rows)
    except (OverflowError, struct.error) as exc:
        raise ValueError('position or morph delta exceeds float32 range') from exc


def write_glb(path, baseline, stretched, corrected, indices, centers_lr, ornament_ids, *, radius=.17):
    """Write cropped indexed triangles with two relative POSITION targets, corrected active.

    Poses share source vertex order and Unity world-relative coordinates. ``indices``
    is a flat triangle list. ``ornament_ids`` contains source *vertex* indices of
    complete ornaments. Their triangles are included even outside the baseline crop.
    """
    n = len(baseline)
    if not n or len(stretched) != n or len(corrected) != n:
        raise ValueError('poses must have matching nonzero vertex counts')
    if len(centers_lr) != 2 or not _finite(radius) or radius <= 0:
        raise ValueError('two centers and a positive finite radius are required')
    for name, rows in [('baseline', baseline), ('stretched', stretched),
                       ('corrected', corrected), ('centers_lr', centers_lr)]:
        _validate_vectors(rows, name)

    def check_id(i):
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < n:
            raise ValueError(f'invalid source vertex index: {i!r}')
        return i

    ornament = {check_id(i) for i in ornament_ids}
    if not len(indices) or len(indices) % 3:
        raise ValueError('indices must contain complete triangles')
    kept = []
    for start in range(0, len(indices), 3):
        a, b, c = (check_id(i) for i in indices[start:start + 3])
        if not ((a in ornament) == (b in ornament) == (c in ornament)):
            raise ValueError(f'mixed ornament/body triangle at index offset {start}')
        if a not in ornament:
            center = tuple((u + v + w) / 3 for u, v, w in zip(baseline[a], baseline[b], baseline[c]))
            if all(math.dist(center, anchor) > radius for anchor in centers_lr):
                continue
        kept.extend((a, c, b))  # Reflect Z below, so reverse winding here.
    if not kept:
        raise ValueError('crop contains no triangles')
    source = sorted(set(kept))
    remap = {idx: slot for slot, idx in enumerate(source)}

    binary = bytearray()
    views = []
    accessors = []

    def add_accessor(data, count, component, shape, target=34962, **metadata):
        binary.extend(b'\0' * (-len(binary) % 4))
        view = len(views)
        views.append({'buffer': 0, 'byteOffset': len(binary), 'byteLength': len(data), 'target': target})
        binary.extend(data)
        accessors.append({'bufferView': view, 'componentType': component, 'count': count,
                          'type': shape, **metadata})
        return len(accessors) - 1

    def add_positions(data):
        # Mandatory POSITION bounds (including deltas), from actual little-endian float32s.
        cols = tuple(zip(*_VEC3.iter_unpack(data)))
        if not all(all(map(math.isfinite, col)) for col in cols):
            raise ValueError('position or morph delta exceeds float32 range')
        return add_accessor(data, len(source), 5126, 'VEC3', min=list(map(min, cols)), max=list(map(max, cols)))

    def reflected(pose):
        for idx in source:
            x, y, z = pose[idx]
            yield x, y, -z

    base_data = _pack_positions(reflected(baseline))
    position = add_positions(base_data)
    targets = []
    for pose in (stretched, corrected):
        deltas = ((x - bx, y - by, z - bz) for (x, y, z), (bx, by, bz) in
                  zip(reflected(pose), _VEC3.iter_unpack(base_data)))
        targets.append({'POSITION': add_positions(_pack_positions(deltas))})

    colors = b''.join(b'\xff\x7f\x18\xff' if idx in ornament else b'\x62\x90\xae\xff' for idx in source)
    color = add_accessor(colors, len(source), 5121, 'VEC4', normalized=True)
    # Keep the maximum component value unused (reserved for primitive restart).
    fmt, component = ('H', 5123) if len(source) <= 65535 else ('I', 5125)
    index_data = struct.pack(f'<{len(kept)}{fmt}', *(remap[i] for i in kept))
    index = add_accessor(index_data, len(kept), component, 'SCALAR', target=34963)
    doc = {
        'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
        'meshes': [{'name': 'Baked chest neighborhood', 'weights': [0, 1],
                    'extras': {'targetNames': ['Original 1.6', 'Upper mount correction 1.6']},
                    'primitives': [{'mode': 4, 'indices': index, 'material': 0, 'targets': targets,
                                    'attributes': {'POSITION': position, 'COLOR_0': color}}]}],
        'materials': [{'name': 'Diagnostic vertex colors', 'doubleSided': True,
                       'pbrMetallicRoughness': {'metallicFactor': 0, 'roughnessFactor': 1}}],
        'accessors': accessors, 'bufferViews': views, 'buffers': [{'byteLength': len(binary)}],
    }
    header = json.dumps(doc, separators=(',', ':'), allow_nan=False).encode('utf-8')
    header += b' ' * (-len(header) % 4)
    binary.extend(b'\0' * (-len(binary) % 4))
    with Path(path).open('wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(header) + len(binary)))
        f.write(struct.pack('<I4s', len(header), b'JSON'))
        f.write(header)
        f.write(struct.pack('<I4s', len(binary), b'BIN\0'))
        f.write(binary)
