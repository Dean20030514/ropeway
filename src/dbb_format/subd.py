# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The vertex order of Daz Studio's subdivided mesh (format/SPEC.md "HD shapes"; plan item 8.3).

Daz Studio 6.26 subdivides with OpenSubdiv's Catmark scheme and numbers each level the way OpenSubdiv's uniform
refinement does. Measured on Genesis 9 at levels 1-3 (`tests/daz/probe_hd2.dsa`, `tests/daz/check_hd_order.py`):

- vertices: the parent level's vertices (same indices), then one per parent face (in face order), then one per parent
  edge (in edge order);
- faces: the children of each parent face in a row, child k at the parent's corner k, and every child keeps its
  parent's orientation (its corner m lies towards the parent's corner m);
- edges of the base mesh: numbered as the faces and their corners first visit them, and oriented that way; edges of a
  refined level: for each parent face its 4 interior edges (face point to the point of the face's edge k), then for
  each parent edge its two halves, the one at the edge's first vertex first.

`grid()` gives, for every base face, Daz's vertex index at each point of its (2^level + 1) x (2^level + 1) grid; any
other subdivided mesh of the same base (Blender's) can be matched to Daz's through those grid points. Quad meshes only
(Daz figures are all quads).
"""

import array

MAX_LEVEL = 4
# the first vertex of a refined level's interior edge: its face point (True) or its edge point (False);
# and of each half of a parent edge: the parent's edge point (True) or the parent's end (False)
INTERIOR_FROM_FACE = True
HALVES_FROM_MID = True
# corner m of a face sits at these grid positions (x along corner 0 -> 1, y along corner 0 -> 3), in units of its size
CORNERS = ((0, 0), (1, 0), (1, 1), (0, 1))


class SubdError(Exception):
    pass


def counts(nv, nf, ne, level):
    """(vertices, faces, edges) of a quad mesh after `level` uniform Catmull-Clark steps."""
    for _ in range(level):
        nv, nf, ne = nv + nf + ne, 4 * nf, 4 * nf + 2 * ne
    return nv, nf, ne


def base_edges(faces):
    """(face_edges, forward, edge_count) of a quad mesh: face_edges[4j + k] is the edge from corner k to corner k + 1
    of face j, forward[4j + k] is 1 when corner k is that edge's first vertex."""
    nf = len(faces)
    fe = array.array("i", bytes(16 * nf))
    fwd = array.array("b", bytes(4 * nf))
    ids = {}
    first = []
    for j, f in enumerate(faces):
        if len(f) != 4:
            raise SubdError(f"face {j} has {len(f)} corners; only quad meshes are supported")
        for k in range(4):
            a, b = f[k], f[(k + 1) & 3]
            key = (a, b) if a < b else (b, a)
            e = ids.get(key)
            if e is None:
                e = ids[key] = len(first)
                first.append(a)
            fe[4 * j + k] = e
            fwd[4 * j + k] = 1 if first[e] == a else 0
    return fe, fwd, len(first)


def _refine_edges(nf, fe, fwd, interior_from_face, halves_from_mid):
    """face_edges and forward of the next level (faces 4j + q)."""
    fe2 = array.array("i", bytes(64 * nf))
    fw2 = array.array("b", bytes(16 * nf))
    half = 4 * nf  # id of the first half edge
    inner_fwd = 0 if interior_from_face else 1  # child corner q + 1 is the edge point
    for j in range(nf):
        b = 4 * j
        for q in range(4):
            c = 4 * (b + q)
            p = (q + 3) & 3
            eq, fq = fe[b + q], fwd[b + q]
            ep, fp = fe[b + p], fwd[b + p]
            # child edge at its corner q: half of the parent's edge q next to the parent's corner q
            fe2[c + q] = half + 2 * eq + (0 if fq else 1)
            fw2[c + q] = 0 if halves_from_mid else fq
            # at corner q + 1: interior edge q (edge point -> face point)
            fe2[c + ((q + 1) & 3)] = b + q
            fw2[c + ((q + 1) & 3)] = inner_fwd
            # at corner q + 2: interior edge q - 1 (face point -> edge point)
            fe2[c + ((q + 2) & 3)] = b + p
            fw2[c + ((q + 2) & 3)] = 1 - inner_fwd
            # at corner q + 3: half of the parent's edge q - 1 next to the parent's corner q
            fe2[c + p] = half + 2 * ep + (1 if fp else 0)
            fw2[c + p] = 1 if halves_from_mid else fp
    return fe2, fw2


def grid(faces, nv, level, interior_from_face=INTERIOR_FROM_FACE, halves_from_mid=HALVES_FROM_MID):
    """(size, table, vertex_count): table[(i * (size + 1) + y) * (size + 1) + x] is Daz's index of the level-`level`
    vertex at grid point (x, y) of base face i, size = 2^level."""
    if not 0 <= level <= MAX_LEVEL:
        raise SubdError(f"level {level} outside 0..{MAX_LEVEL}")
    nf0 = len(faces)
    s = 1 << level
    w = s + 1
    table = array.array("i", [-1]) * (nf0 * w * w)
    for i, f in enumerate(faces):
        if len(f) != 4:
            raise SubdError(f"face {i} has {len(f)} corners; only quad meshes are supported")
        o = i * w * w
        for m, (cx, cy) in enumerate(CORNERS):
            table[o + cy * s * w + cx * s] = f[m]
    fe, fwd, ne = base_edges(faces)
    ox = array.array("i", bytes(4 * nf0))
    oy = array.array("i", bytes(4 * nf0))
    v, nf, size = nv, nf0, s
    for lev in range(level):
        h = size // 2
        shift = 2 * lev
        for j in range(nf):
            o = (j >> shift) * w * w
            x, y = ox[j], oy[j]
            table[o + (y + h) * w + x + h] = v + j
            e = v + nf
            b = 4 * j
            table[o + y * w + x + h] = e + fe[b]
            table[o + (y + h) * w + x + size] = e + fe[b + 1]
            table[o + (y + size) * w + x + h] = e + fe[b + 2]
            table[o + (y + h) * w + x] = e + fe[b + 3]
        if lev + 1 < level:
            fe, fwd = _refine_edges(nf, fe, fwd, interior_from_face, halves_from_mid)
            ox2 = array.array("i", bytes(16 * nf))
            oy2 = array.array("i", bytes(16 * nf))
            for j in range(nf):
                for q, (cx, cy) in enumerate(CORNERS):
                    ox2[4 * j + q] = ox[j] + cx * h
                    oy2[4 * j + q] = oy[j] + cy * h
            ox, oy = ox2, oy2
        v, nf, ne, size = v + nf + ne, 4 * nf, 4 * nf + 2 * ne, h
    return s, table, v


def blender_order(faces, nv, edges, level):
    """perm[daz_index] = the index of the same vertex in Blender's subdivision of the base mesh at `level`: the order
    its Subdivision Surface and Multires modifiers build and `bpy.ops.object.multires_reshape` reads. That is the base
    vertices, then 2^level - 1 points per base edge in Blender's edge order, running from the edge's first vertex,
    then every face's (2^level - 1)^2 inner points row by row (x along corner 0 -> 1, y along corner 0 -> 3).
    `edges`: Blender's edges as vertex pairs (`mesh.edges[i].vertices`), only the faces' edges. Checked against
    Blender 5.2 and 5.3 by tests/blender/test_hd_synth.py."""
    s, table, count = grid(faces, nv, level)
    w = s + 1
    n = s - 1
    edge_of = {}
    for e, (a, b) in enumerate(edges):
        edge_of[(a, b)] = e
        edge_of[(b, a)] = ~e  # runs the other way
    if count != nv + len(edges) * n + len(faces) * n * n:
        raise SubdError(f"{len(edges)} edges: not the edges of these faces")
    inner = nv + len(edges) * n
    perm = array.array("i", [-1]) * count
    for i, f in enumerate(faces):
        o = i * w * w
        for k in range(4):
            cx, cy = CORNERS[k]
            nx, ny = CORNERS[(k + 1) & 3]
            dx, dy = nx - cx, ny - cy
            perm[table[o + cy * s * w + cx * s]] = f[k]
            e = edge_of.get((f[k], f[(k + 1) & 3]))
            if e is None:
                raise SubdError(f"face {i}: edge {f[k]}-{f[(k + 1) & 3]} is not in the edge list")
            start, step = (nv + e * n - 1, 1) if e >= 0 else (nv + ~e * n + n, -1)
            for t in range(1, s):
                perm[table[o + (cy * s + dy * t) * w + cx * s + dx * t]] = start + step * t
        for y in range(1, s):
            row = o + y * w
            first = inner + i * n * n + (y - 1) * n - 1  # inner point (x, y) is first + x
            for x in range(1, s):
                perm[table[row + x]] = first + x
    return perm


def faces_at(faces, nv, level, interior_from_face=INTERIOR_FROM_FACE, halves_from_mid=HALVES_FROM_MID):
    """The level-`level` faces in Daz's order (flat, 4 per face) from grid(): what Daz Studio's cached mesh lists."""
    s, table, _ = grid(faces, nv, level, interior_from_face, halves_from_mid)
    w = s + 1
    nf0 = len(faces)
    # face index -> (base face, x, y): children of face j are 4j + q at corner q's quadrant
    out = array.array("i", bytes(16 * nf0 * (1 << (2 * level))))
    origins = [(0, 0)]
    size = s
    for _ in range(level):
        h = size // 2
        origins = [(x + cx * h, y + cy * h) for (x, y) in origins for (cx, cy) in CORNERS]
        size = h
    per = len(origins)
    for i in range(nf0):
        o = i * w * w
        for k, (x, y) in enumerate(origins):
            c = 4 * (i * per + k)
            for m, (cx, cy) in enumerate(CORNERS):
                out[c + m] = table[o + (y + cy) * w + x + cx]
    return out
