# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz Studio's subdivided vertex order (src/dbb_format/subd.py, format/SPEC.md "HD shapes").

The order itself was measured on Genesis 9 (tests/daz/check_hd_order.py compares every facet Daz lists at levels 1-3);
these tests pin it on the generated cube figure and check the grid's own consistency.
"""

import hashlib
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import subd, synth

# SHA-1 prefixes of the cube figure's level-3 faces in Daz's order; the other three rules for the orientation of a
# refined level's edges give different faces (that is what makes the Genesis 9 check able to tell them apart)
CUBE_L3 = {
    (True, True): "ab34bd03c524759e",
    (True, False): "878c426a4ede4e22",
    (False, True): "3ca7b8faaafaa771",
    (False, False): "2c1befef30df9e55",
}


def cube():
    m = synth.cube_figure()["mesh"]
    return [tuple(f) for f in m["faces"]], m["vertex_count"], m["vertices"]


def digest(a):
    return hashlib.sha1(a.tobytes()).hexdigest()[:16]


class OrderTest(unittest.TestCase):
    def test_counts(self):
        faces, nv, _ = cube()
        _, _, ne = subd.base_edges(faces)
        self.assertEqual(ne, 20)  # a closed box: V - E + F = 2
        self.assertEqual(subd.counts(nv, len(faces), ne, 1), (42, 40, 80))
        self.assertEqual(subd.counts(nv, len(faces), ne, 3)[0], subd.grid(faces, nv, 3)[2])

    def test_base_edges_in_visit_order_each_forward_once(self):
        faces, _, _ = cube()
        fe, fwd, ne = subd.base_edges(faces)
        self.assertEqual(list(fe[:4]), [0, 1, 2, 3])  # face 0's edges are the first ones met
        forward = [0] * ne
        for e, f in zip(fe, fwd):
            forward[e] += f
        self.assertEqual(forward, [1] * ne)  # a consistently wound closed mesh meets each edge once each way

    def test_level_1_children_keep_the_parent_orientation(self):
        faces, nv, _ = cube()
        f = subd.faces_at(faces, nv, 1)
        v0, v1, v2, v3 = faces[0]
        face_pt = nv  # face 0's point
        e = [nv + len(faces) + k for k in range(4)]  # face 0's edges are edges 0..3
        self.assertEqual(list(f[0:16]), [v0, e[0], face_pt, e[3],
                                         e[0], v1, e[1], face_pt,
                                         face_pt, e[1], v2, e[2],
                                         e[3], face_pt, e[2], v3])

    def test_level_3_order_is_pinned(self):
        faces, nv, _ = cube()
        for (inner, halves), want in CUBE_L3.items():
            self.assertEqual(digest(subd.faces_at(faces, nv, 3, inner, halves)), want, (inner, halves))
        self.assertEqual(len(set(CUBE_L3.values())), 4)
        self.assertEqual(CUBE_L3[(subd.INTERIOR_FROM_FACE, subd.HALVES_FROM_MID)], "ab34bd03c524759e")

    def test_grid_covers_every_vertex_once_per_place(self):
        # every Daz vertex of the level sits at one place of the base surface: grid points that share an index (on
        # shared edges and corners) are the same point of the base faces' bilinear surface
        faces, nv, verts = cube()
        for level in (1, 2, 3):
            s, table, count = subd.grid(faces, nv, level)
            w = s + 1
            at = {}
            for i, f in enumerate(faces):
                p = [verts[k] for k in f]
                for y in range(w):
                    for x in range(w):
                        u, v = x / s, y / s
                        pos = tuple(round((1 - u) * (1 - v) * p[0][c] + u * (1 - v) * p[1][c] + u * v * p[2][c]
                                          + (1 - u) * v * p[3][c], 9) for c in range(3))
                        idx = table[(i * w + y) * w + x]
                        self.assertNotEqual(idx, -1)
                        self.assertEqual(at.setdefault(idx, pos), pos, (level, i, x, y))
            self.assertEqual(sorted(at), list(range(count)), level)

    def test_refuses_non_quads_and_deep_levels(self):
        with self.assertRaises(subd.SubdError):
            subd.grid([(0, 1, 2)], 3, 1)
        faces, nv, _ = cube()
        with self.assertRaises(subd.SubdError):
            subd.grid(faces, nv, subd.MAX_LEVEL + 1)


class BlenderOrderTest(unittest.TestCase):
    """subd.blender_order() on its own; tests/blender/test_hd_synth.py checks it against Blender's subdivision."""

    def edges(self, faces, reverse=False):
        seen, out = set(), []
        for f in faces:
            for k in range(4):
                a, b = f[k], f[(k + 1) & 3]
                if (min(a, b), max(a, b)) not in seen:
                    seen.add((min(a, b), max(a, b)))
                    out.append((max(a, b), min(a, b)) if reverse else (min(a, b), max(a, b)))
        return out[::-1] if reverse else out

    def test_permutation(self):
        faces, nv, _ = cube()
        for reverse in (False, True):
            for level in (1, 2, 3):
                perm = subd.blender_order(faces, nv, self.edges(faces, reverse), level)
                self.assertEqual(sorted(perm), list(range(len(perm))))
                self.assertEqual(list(perm[:nv]), list(range(nv)))

    def test_edge_points_follow_the_edge(self):
        faces, nv, _ = cube()
        edges = self.edges(faces)
        s, table, _ = subd.grid(faces, nv, 2)
        w = s + 1
        f = faces[0]
        e = edges.index((min(f[0], f[1]), max(f[0], f[1])))
        fwd = f[0] < f[1]
        perm = subd.blender_order(faces, nv, edges, 2)
        got = [perm[table[x]] for x in range(1, s)]  # face 0, y = 0: from corner 0 to corner 1
        want = [nv + 3 * e + t for t in range(3)]
        self.assertEqual(got, want if fwd else want[::-1])
        inner = nv + 3 * len(edges)
        self.assertEqual(perm[table[1 * w + 1]], inner)  # face 0's first inner point
        self.assertEqual(perm[table[3 * w + 3]], inner + 8)

    def test_refuses_other_edges(self):
        faces, nv, _ = cube()
        edges = self.edges(faces)
        with self.assertRaises(subd.SubdError):
            subd.blender_order(faces, nv, edges[:-1], 1)
        with self.assertRaises(subd.SubdError):
            subd.blender_order(faces, nv, edges[:-1] + [(0, 99)], 1)


if __name__ == "__main__":
    unittest.main()
