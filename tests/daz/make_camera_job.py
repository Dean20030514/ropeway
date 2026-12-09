# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.1, Iray side: writes the job for tests/daz/camera_compare.dsa and the geometry it renders (generated
here, no Daz content).

Markers: small white spheres under a uniform dome on a black background (Iray's dome not drawn), a lattice of two
layers 40 cm apart; every shot's camera looks at the lattice from a distance that keeps it inside the frame whatever
Daz's Frame Width turns out to measure. Shots cover the plan's acceptance: 18/50/135 mm, two frame widths, square,
landscape and portrait images, lens shift, a camera parented to another object, an animated camera (3 frames), a
camera with its own render dimensions, a rolled camera, orthographic cameras, and depth of field (four small markers
at 100-400 cm from a camera focused at 150 cm, with and without depth of field, at two f-stops).

Run: python -I tests/daz/make_camera_job.py work/camera-job [--export] [--only <shot>,<shot>]
then: pwsh -NoProfile -File tools\\daz_run.ps1 -Script tests\\daz\\camera_compare.dsa -Instance Camera
      -Job work\\camera-job\\job.json -TimeoutSec 1800
--export: also write the packages (needs the exporter's cameras, plan item 19.1).
Exit: 0 job written, 2 usage.
"""

import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_render_job import write_constant_hdr, write_obj  # noqa: E402

MARKER_RADIUS = 1.0  # cm
DOF_MARKER_RADIUS = 0.5
TARGET = (0.0, 100.0, -20.0)  # the lattice's centre
LATTICE_WIDTH = 96.0  # cm, x extent of the front layer
DOF_ORIGIN = (0.0, -3000.0, 0.0)  # the depth of field camera, far below the lattice (neither sees the other's markers)
DOF_FOCUS = 150.0
DOF_DISTANCES = ((100.0, -0.12), (150.0, -0.04), (250.0, 0.04), (400.0, 0.12))  # (cm in front, x offset / distance)


def lattice(count=60, seed=19):
    """Markers scattered at random (a fixed seed) over the lattice's box, 96 x 64 cm and 40 cm deep, at least 9 cm
    apart: a regular grid let a camera's image shifted by one spacing match its markers as well as the true one."""
    rng = random.Random(seed)
    pts = []
    while len(pts) < count:
        p = (rng.uniform(-48.0, 48.0), rng.uniform(68.0, 132.0), rng.uniform(-40.0, 0.0))
        if all(sum((p[i] - q[i]) ** 2 for i in range(3)) >= 81.0 for q in pts):
            pts.append(tuple(round(c, 3) for c in p))
    return pts


def dof_markers():
    return [(DOF_ORIGIN[0] + k * d, DOF_ORIGIN[1], DOF_ORIGIN[2] - d) for d, k in DOF_DISTANCES]


def spheres(centres, radius, seg=12, rings=6):
    verts, uvs, faces = [], [(0.5, 0.5)], []
    for c in centres:
        base = len(verts)
        verts.append((c[0], c[1] + radius, c[2]))
        for r in range(1, rings):
            theta = math.pi * r / rings
            for s in range(seg):
                phi = 2.0 * math.pi * s / seg
                verts.append((c[0] + radius * math.sin(theta) * math.cos(phi), c[1] + radius * math.cos(theta),
                              c[2] + radius * math.sin(theta) * math.sin(phi)))
        verts.append((c[0], c[1] - radius, c[2]))
        last = len(verts) - 1

        def ring(r, s):
            return base + 1 + (r - 1) * seg + s % seg

        for s in range(seg):
            faces.append([(base, 0), (ring(1, s + 1), 0), (ring(1, s), 0)])
            for r in range(1, rings - 1):
                faces.append([(ring(r, s), 0), (ring(r, s + 1), 0), (ring(r + 1, s + 1), 0), (ring(r + 1, s), 0)])
            faces.append([(ring(rings - 1, s), 0), (ring(rings - 1, s + 1), 0), (last, 0)])
    return verts, uvs, faces


def box(centre, size):
    x, y, z = (size / 2,) * 3
    cx, cy, cz = centre
    corners = [(cx - x, cy - y, cz + z), (cx + x, cy - y, cz + z), (cx + x, cy + y, cz + z), (cx - x, cy + y, cz + z),
               (cx - x, cy - y, cz - z), (cx + x, cy - y, cz - z), (cx + x, cy + y, cz - z), (cx - x, cy + y, cz - z)]
    quads = [(0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7), (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)]
    return corners, [(0.5, 0.5)], [[(i, 0) for i in q] for q in quads]


def unit(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


def place(focal, frame=36.0, direction=(0.0, 0.0, 1.0)):
    """Camera position looking at TARGET from `direction`, at a distance where the lattice's front layer spans 1/2.2 of
    the extent Frame Width measures (so it fits whichever image side that is, portrait included)."""
    d = 2.2 * focal / frame * LATTICE_WIDTH
    u = unit(direction)
    return [TARGET[i] + d * u[i] for i in range(3)]


def shot(name, size, focal=50.0, frame=36.0, direction=(0.0, 0.0, 1.0), **extra):
    s = {"name": name, "size": list(size), "focal": focal, "frame_width": frame, "pos": place(focal, frame, direction),
         "target": list(TARGET), "roll": 0.0, "shift": [0.0, 0.0]}
    s.update(extra)
    return s


LAND, PORT, SQUARE = (800, 450), (450, 800), (600, 600)


def shots():
    r = [
        shot("square50", SQUARE),
        shot("land50", LAND),
        shot("port50", PORT),
        shot("land18", LAND, 18.0, direction=(0.2, 0.1, 1.0)),
        shot("port135", PORT, 135.0, direction=(-0.15, 0.05, 1.0)),
        shot("land50fw24", LAND, 50.0, 24.0),
        shot("port50fw24", PORT, 50.0, 24.0),
        shot("shift", LAND, shift=[5.0, -3.0]),
        shot("shiftx", LAND, shift=[4.0, 0.0]),
        shot("shifty", LAND, shift=[0.0, 3.0]),
        shot("shiftsq", SQUARE, shift=[3.0, -2.0]),
        shot("shiftport", PORT, shift=[1.0, 2.0]),
        shot("shift35", LAND, 35.0, shift=[3.0, 1.0]),
        shot("shift85", LAND, 85.0, shift=[3.0, 1.0]),
        shot("shift24", LAND, 50.0, 24.0, shift=[3.0, 1.0]),
        shot("roll", SQUARE, 35.0, direction=(0.3, -0.2, 1.0), roll=25.0),
        # parented: the camera is made, then put under a rotated box 30 cm behind it (its world transform kept)
        shot("parented", LAND, 35.0, direction=(-0.25, 0.15, 1.0), parent={"size": 10.0, "behind": 30.0,
                                                                            "rotation": [10.0, -30.0, 5.0]}),
        # the camera's own dimensions (Use Local Dimensions) instead of the render settings' 800 x 450
        shot("local", (500, 700), local=True),
        # keys at frames 0, 5 and 10 (position, aim, focal length), rendered at each
        shot("anim", LAND, 35.0, keys=[
            {"frame": 0, "focal": 35.0, "pos": place(35.0, 36.0, (-0.2, 0.0, 1.0))},
            {"frame": 5, "focal": 50.0, "pos": place(50.0, 36.0, (0.0, 0.1, 1.0))},
            {"frame": 10, "focal": 85.0, "pos": place(85.0, 36.0, (0.25, -0.05, 1.0))},
        ]),
    ]
    # orthographic: what the view's size follows is measured (focal length, focal distance)
    for name, size, focal, frame, dist in (("ortho50", SQUARE, 50.0, 36.0, 300.0), ("ortho100", SQUARE, 100.0, 36.0, 300.0),
                                         ("ortho50far", SQUARE, 50.0, 36.0, 600.0),
                                         ("ortho24land", LAND, 50.0, 24.0, 300.0), ("orthoport", PORT, 50.0, 36.0, 300.0)):
        r.append(shot(name, size, focal, frame, perspective=False, focal_distance=dist,
                      pos=[TARGET[0], TARGET[1], TARGET[2] + 400.0]))
    r.append(shot("orthoshift", LAND, 50.0, 36.0, perspective=False, focal_distance=300.0, shift=[3.0, 2.0],
                  pos=[TARGET[0], TARGET[1], TARGET[2] + 400.0]))
    dof_target = [DOF_ORIGIN[0], DOF_ORIGIN[1], DOF_ORIGIN[2] - DOF_FOCUS]
    for name, fstop in (("dof_off", None), ("dof_f16", 16.0), ("dof_f32", 32.0)):
        r.append(shot(name, LAND, 85.0, pos=list(DOF_ORIGIN), target=dof_target, set="dof",
                      dof=None if fstop is None else {"focal_distance": DOF_FOCUS, "fstop": fstop}))
    return r


def main(argv):
    export = "--export" in argv
    args = [a for a in argv if a != "--export"]
    only = None
    if "--only" in args:
        i = args.index("--only")
        if i + 1 >= len(args):
            print(__doc__)
            return 2
        only = set(args[i + 1].split(","))
        del args[i:i + 2]
    if len(args) != 1:
        print(__doc__)
        return 2
    out = os.path.abspath(args[0])
    os.makedirs(out, exist_ok=True)
    hdr = os.path.join(out, "uniform.hdr")
    write_constant_hdr(hdr)
    markers = lattice()
    write_obj(os.path.join(out, "markers.obj"), *spheres(markers, MARKER_RADIUS))
    dof = dof_markers()
    write_obj(os.path.join(out, "dof.obj"), *spheres(dof, DOF_MARKER_RADIUS, 16, 8))
    all_shots = shots()
    carrier = next(s for s in all_shots if "parent" in s)
    p = carrier["parent"]
    u = unit([carrier["pos"][i] - TARGET[i] for i in range(3)])
    centre = [carrier["pos"][i] + p["behind"] * u[i] for i in range(3)]
    write_obj(os.path.join(out, "carrier.obj"), *box((0.0, 0.0, 0.0), p["size"]))
    p["centre"] = centre
    job = {
        "hdr": hdr.replace("\\", "/"),
        "environment": 0.75,
        "cm2Factor": 5e-5,  # as make_render_job.py: the dome at 0.75 comes out at about 0.75
        "maxSamples": 64,
        "maxSamplesDof": 512,
        "maxTimeSec": 60,
        "markers": {"file": os.path.join(out, "markers.obj").replace("\\", "/"), "centres": markers,
                    "radius": MARKER_RADIUS},
        "dof": {"file": os.path.join(out, "dof.obj").replace("\\", "/"), "centres": dof, "radius": DOF_MARKER_RADIUS},
        "carrier": os.path.join(out, "carrier.obj").replace("\\", "/"),
        "shots": [s for s in all_shots if only is None or s["name"] in only],
        "export": export,
    }
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(os.path.join(out, "job.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
