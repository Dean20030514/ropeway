# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The camera model both ways (src/dbb_format/camera.py), without Blender: a Daz camera taken to Blender's values and
back is the same camera (plan item 19.3), and a Blender camera of any sensor fit lands its points where a separate
implementation of Blender's view plane puts them. tests/blender/test_camera_synth.py checks the same against Blender's
own projection."""

import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from dbb_format import axes, camera as C, synth  # noqa: E402

SIZES = ((800, 450), (450, 800), (600, 600), (1001, 733))


def random_record(rng, perspective=True):
    eye = [rng.uniform(-300, 300), rng.uniform(-50, 250), rng.uniform(-300, 300)]
    target = [rng.uniform(-40, 40), rng.uniform(40, 160), rng.uniform(-40, 40)]
    size = rng.choice(SIZES)
    dof = rng.random() < 0.5
    return synth.camera("Shot", synth.look_at(eye, target, rng.uniform(-30, 30)), focal=rng.choice((18, 35, 50, 135)),
                        frame=rng.choice((24.0, 36.0, 42.5)), shift=(rng.uniform(-8, 8), rng.uniform(-8, 8)),
                        size=size, perspective=perspective, dof=dof, focal_distance=rng.uniform(80, 600),
                        f_stop=rng.choice((2.8, 16.0, 22.0)), blades=rng.choice((0, 5, 7)),
                        blade_rotation=rng.uniform(-90, 90))


def blender_view(settings, matrix, size, point):
    """Where Blender images `point` (metres): pixels from the left and top edges, by Blender's view plane
    (BKE_camera_params_compute_viewplane) written out here on its own, not through camera.fitted."""
    w, h = size
    fit = settings["sensor_fit"]
    if fit == "AUTO":
        fit = "HORIZONTAL" if w >= h else "VERTICAL"
        sensor = settings["sensor_width"]
    else:
        sensor = settings["sensor_width"] if fit == "HORIZONTAL" else settings["sensor_height"]
    viewfac = w if fit == "HORIZONTAL" else h  # pixels the sensor size and the shift are measured along
    # camera space: the inverse of the object's matrix without its scale
    cols = [[matrix[i][j] for i in range(3)] for j in range(3)]
    cols = [[c / math.sqrt(sum(v * v for v in col)) for c in col] for col in cols]
    d = [point[i] - matrix[i][3] for i in range(3)]
    x, y, z = (sum(cols[j][i] * d[i] for i in range(3)) for j in range(3))
    if settings["type"] == "PERSP":
        px = viewfac * settings["lens"] / sensor  # pixels per unit of x / -z
        u, v = px * x / -z, px * y / -z
    else:
        px = viewfac / settings["ortho_scale"]
        u, v = px * x, px * y
    u -= settings["shift_x"] * viewfac
    v -= settings["shift_y"] * viewfac
    return w / 2.0 + u, h / 2.0 - v


def random_blender(rng):
    """(settings, world matrix in metres, size) of a Blender camera with any sensor fit, shift and type."""
    size = rng.choice(SIZES)
    rec = random_record(rng)
    matrix = C.blender_matrix(rec["world_matrix"])
    ortho = rng.random() < 0.3
    settings = {
        "type": "ORTHO" if ortho else "PERSP", "lens": rng.uniform(12, 200),
        "sensor_fit": rng.choice(("AUTO", "HORIZONTAL", "VERTICAL")), "sensor_width": rng.uniform(20, 50),
        "sensor_height": rng.uniform(15, 40), "shift_x": rng.uniform(-0.4, 0.4), "shift_y": rng.uniform(-0.4, 0.4),
        "ortho_scale": rng.uniform(0.5, 4.0), "dof.use_dof": rng.random() < 0.5,
        "dof.focus_distance": rng.uniform(0.5, 8.0), "dof.aperture_fstop": rng.uniform(1.4, 22.0),
        "dof.aperture_blades": rng.choice((0, 3, 6)), "dof.aperture_rotation": rng.uniform(-1.0, 1.0),
    }
    scale = rng.uniform(0.3, 3.0)  # Blender renders a scaled camera as an unscaled one
    for i in range(3):
        for j in range(3):
            matrix[i][j] *= scale
    return settings, matrix, size


def points_in_view(rng, settings, matrix, size, n=40):
    out = []
    while len(out) < n:
        u, v = rng.uniform(0, size[0]), rng.uniform(0, size[1])
        depth = rng.uniform(0.5, 20.0)
        # a point at that depth along the view through pixel (u, v): solve with the camera's own projection
        cols = [[matrix[i][j] for i in range(3)] for j in range(3)]
        cols = [[c / math.sqrt(sum(x * x for x in col)) for c in col] for col in cols]
        a = blender_view(settings, matrix, size, [matrix[i][3] - cols[2][i] * depth for i in range(3)])
        b = blender_view(settings, matrix, size, [matrix[i][3] - cols[2][i] * depth + cols[0][i] for i in range(3)])
        c = blender_view(settings, matrix, size, [matrix[i][3] - cols[2][i] * depth + cols[1][i] for i in range(3)])
        du, dv = (b[0] - a[0], c[1] - a[1])
        x, y = (u - a[0]) / du, (v - a[1]) / dv
        out.append([matrix[i][3] - cols[2][i] * depth + cols[0][i] * x + cols[1][i] * y for i in range(3)])
    return out


class InverseCamera(unittest.TestCase):
    def test_round_trip(self):
        # a Daz camera to Blender and back: the same record (an orthographic one's ignored Lens Shift becomes 0)
        rng = random.Random(193)
        for n in range(60):
            rec = random_record(rng, perspective=n % 4 != 3)
            settings = C.blender_settings(rec)
            back, problems = C.daz_camera(settings, C.blender_matrix(rec["world_matrix"]), rec["render_size"])
            with self.subTest(n=n, perspective=rec["perspective"]):
                self.assertEqual(problems, [])
                for key in ("perspective", "depth_of_field", "aperture_blades", "render_size"):
                    self.assertEqual(back[key], rec[key], key)
                for key in ("focal_length", "frame_width", "focal_distance", "f_stop", "aperture_rotation"):
                    self.assertAlmostEqual(back[key], rec[key], delta=1e-9 * max(1.0, abs(rec[key])), msg=key)
                shift = rec["lens_shift"] if rec["perspective"] else [0.0, 0.0]
                for a, b in zip(back["lens_shift"], shift):
                    self.assertAlmostEqual(a, b, delta=1e-9)
                for i in range(4):
                    for j in range(4):
                        self.assertAlmostEqual(back["world_matrix"][i][j], rec["world_matrix"][i][j], delta=1e-9)

    def test_projection(self):
        # any Blender camera: Daz's model of its record images points where Blender's view plane does
        rng = random.Random(1193)
        worst = 0.0
        for n in range(200):
            settings, matrix, size = random_blender(rng)
            rec, problems = C.daz_camera(settings, matrix, size)
            self.assertEqual(problems, [])
            rec.update(id="Shot", name="Shot", label="Shot", parent=None, active=False)
            for p in points_in_view(rng, settings, matrix, size, 10):
                want = blender_view(settings, matrix, size, p)
                got = C.project(rec, axes.point_to_daz(p))
                worst = max(worst, abs(got[0] - want[0]), abs(got[1] - want[1]))
        self.assertLess(worst, 1e-6)

    def test_skewed_and_shift_limit(self):
        rec = synth.camera("Shot", synth.look_at([0, 50, 300], [0, 50, 0]))
        settings = C.blender_settings(rec)
        m = C.blender_matrix(rec["world_matrix"])
        m[0][1] += 0.3  # a parent scaled unevenly shears the camera's axes
        _, problems = C.daz_camera(settings, m, (800, 450))
        self.assertEqual(len(problems), 1)
        self.assertIn("skewed", problems[0])
        settings = dict(settings, lens=0.2, shift_x=0.1)  # k = 0.01 - 36/2160 < 0
        fields, problems = C.daz_camera(settings, C.blender_matrix(rec["world_matrix"]), (800, 450))
        self.assertEqual(fields["lens_shift"], [0.0, 0.0])
        self.assertIn("cannot shift", problems[0])
        with self.assertRaises(ValueError):
            C.daz_camera(dict(settings, type="PANO"), C.blender_matrix(rec["world_matrix"]), (800, 450))


if __name__ == "__main__":
    unittest.main()
