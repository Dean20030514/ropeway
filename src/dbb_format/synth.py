"""Small generated packages for tests: no Daz content involved.

`cube_figure_package()` is a box "figure" (bones `lower`, `upper` and a driven `tip`) plus a prop; with the cap graft
and the paint shell it uses every record of the format.
"""

import math

from . import hd, package, pose, strands, subd

PLUGIN_VERSION = "0.0.0-test"
CREATED = "2026-12-04T00:00:00Z"


def _identity():
    return [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def _box(size, height, y0=0.0):
    h = size / 2.0
    vertices = [
        [-h, y0, -h], [h, y0, -h], [h, y0, h], [-h, y0, h],
        [-h, y0 + height, -h], [h, y0 + height, -h], [h, y0 + height, h], [-h, y0 + height, h],
    ]
    faces = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    return vertices, faces


def _uv_set(name, faces):
    coords = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
    return {"name": name, "coords": coords, "face_indices": [[0, 1, 2, 3][: len(f)] for f in faces]}


BEND_KEYS = [[0.0, 0.0], [45.0, 0.6], [90.0, 1.0]]
TIP_SCALAR = -0.5


def cube_controls():
    """Controls of the cube figure: corrective BendFix = Bend * Master, Bend a tcb spline of upper's X rotation,
    Master a constant; tip's X rotation = -0.5 * upper's X rotation (like a twist bone)."""
    upper_x = {"bone": "upper", "channel": "rotation", "axis": "x"}
    return [
        {"id": "CubeFigure:Master", "label": "Correctives", "value": 1.0, "min": 0.0, "max": 1.0, "clamped": False,
         "inputs": []},
        {"id": "CubeFigure:Bend", "label": "Bend", "value": 0.0, "min": 0.0, "max": 1.0, "clamped": True,
         "inputs": [{"op": "spline", "source": upper_x, "keys": [list(k) for k in BEND_KEYS], "interpolation": "tcb"}]},
        {"id": "BendFix:Value", "label": "Bend Fix", "value": 0.0, "min": 0.0, "max": 1.0, "clamped": True,
         "inputs": [
             {"op": "add", "source": {"control": "CubeFigure:Bend"}, "scalar": 1.0, "addend": 0.0},
             {"op": "multiply", "source": {"control": "CubeFigure:Master"}, "scalar": 1.0, "addend": 0.0},
         ]},
        {"id": "tip:XRotate", "label": "Tip Twist", "value": 0.0, "min": -180.0, "max": 180.0, "clamped": True,
         "inputs": [{"op": "add", "source": upper_x, "scalar": TIP_SCALAR, "addend": 0.0}]},
    ]


def cube_figure():
    """A box 'figure' 20 cm tall with bones `lower` and `upper` and a bone `tip` at the top that a control turns;
    `upper` is bent 30 degrees about X."""
    vertices, faces = _box(10.0, 20.0)
    # split at the middle so the two bones have their own vertices
    vertices = vertices[:4] + [[x, 10.0, z] for x, _, z in vertices[:4]] + vertices[4:]
    faces = [
        [0, 3, 2, 1], [8, 9, 10, 11],
        [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7],
        [4, 5, 9, 8], [5, 6, 10, 9], [6, 7, 11, 10], [7, 4, 8, 11],
    ]
    lower = [0, 1, 2, 3]
    middle = [4, 5, 6, 7]
    upper = [8, 9, 10, 11]
    weights = {
        "lower": [[v, 1.0] for v in lower] + [[v, 0.5] for v in middle],
        "upper": [[v, 0.5] for v in middle] + [[v, 1.0] for v in upper],
    }
    identity_q = [1.0, 0.0, 0.0, 0.0]
    skeleton = [
        {
            "name": "lower", "label": "Lower", "parent": None,
            "center": [0.0, 0.0, 0.0], "end": [0.0, 10.0, 0.0], "orientation": identity_q,
            "rotation_order": "YZX", "inherits_scale": True,
        },
        {
            "name": "upper", "label": "Upper", "parent": "lower",
            "center": [0.0, 10.0, 0.0], "end": [0.0, 20.0, 0.0], "orientation": identity_q,
            "rotation_order": "XYZ", "inherits_scale": False,
        },
        {
            "name": "tip", "label": "Tip", "parent": "upper",
            "center": [0.0, 20.0, 0.0], "end": [0.0, 22.0, 0.0], "orientation": identity_q,
            "rotation_order": "XYZ", "inherits_scale": True,
        },
    ]
    rotations = {"lower": [0.0, 0.0, 0.0], "upper": [30.0, 0.0, 0.0], "tip": [TIP_SCALAR * 30.0, 0.0, 0.0]}
    channels = [{"bone": b["name"], "rotation": rotations[b["name"]], "translation": [0.0, 0.0, 0.0],
                 "scale": [1.0, 1.0, 1.0], "general_scale": 1.0} for b in skeleton]
    world = pose.world_matrices(skeleton, channels)
    for c in channels:
        c["world_matrix"] = [list(r) for r in world[c["bone"]]]
    return {
        "id": "CubeFigure",
        "type": "figure",
        "name": "CubeFigure",
        "label": "Cube Figure",
        "parent": None,
        "conform_target": None,
        "graft": None,
        "source": {
            "asset_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure",
            "geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "vertex_count": len(vertices),
        },
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": len(vertices),
            "vertices": vertices,
            "faces": faces,
            "face_groups": ["Lower", "Upper"],
            "face_group_indices": [0, 1, 0, 0, 0, 0, 1, 1, 1, 1],
            "face_materials": [0, 1, 0, 0, 0, 0, 1, 1, 1, 1],
            "uv_sets": [_uv_set("Default", faces)],
            "active_uv_set": "Default",
            "subd_viewport_level": 1,
            "subd_render_level": 2,
        },
        "materials": [
            {
                "name": "Skin",
                "shader": "PBRSkin",
                "properties": {
                    "Base Color": {"value": [0.8, 0.6, 0.5], "image": None},
                    "Specular Lobe 1 Roughness": {"value": 0.45, "image": None},
                    "Cutout Opacity": {"value": 1.0, "image": None},
                },
            },
            {
                "name": "Cap",
                "shader": "Iray Uber",
                "properties": {
                    "Base Color": {"value": [0.2, 0.3, 0.9], "image": "C:/Textures/cap_base.png"},
                    "Metallic Weight": {"value": 0.0, "image": None},
                    "Thin Walled": {"value": False, "image": None},
                },
            },
        ],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": weights},
        "pose": channels,
        "morphs": [
            {
                "name": "Stretch", "label": "Stretch", "group": "/Morphs/Tests", "kind": "shape",
                "value": 0.5, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[v, 0.0, 5.0, 0.0] for v in upper], "control": None,
            },
            {
                "name": "BendFix", "label": "Bend Fix", "group": "/Pose Controls/Tests", "kind": "corrective",
                "value": 0.0, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[v, 0.0, 0.0, 1.0] for v in middle], "control": "BendFix:Value",
            },
        ],
        "controls": cube_controls(),
        "driven_channels": [{"bone": "tip", "channel": "rotation", "axis": "x", "control": "tip:XRotate"}],
    }


def box_prop():
    vertices, faces = _box(4.0, 4.0, y0=20.0)
    return {
        "id": "Hat",
        "type": "prop",
        "name": "Hat",
        "label": "Hat",
        "parent": "CubeFigure",
        "conform_target": None,
        "source": {"asset_url": None, "geometry_url": None, "vertex_count": len(vertices)},
        "world_matrix": [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]],
        "mesh": {
            "vertex_count": len(vertices),
            "vertices": vertices,
            "faces": faces,
            "face_groups": ["Hat"],
            "face_group_indices": [0] * len(faces),
            "face_materials": [0] * len(faces),
            "uv_sets": [],
            "active_uv_set": None,
            "subd_viewport_level": 0,
            "subd_render_level": 0,
        },
        "materials": [{"name": "Felt", "shader": "Iray Uber", "properties": {}}],
        "morphs": [],
    }


GRAFT_GAP_CM = 0.01  # the graft's own corners sit this far above the cube's top: Daz draws the cube's vertices
CAP_FIX_KEYS = [[0.0, 0.0], [90.0, 1.0]]  # CapFix: linear in upper's X rotation


def cube_cap_graft():
    """A pyramid cap grafted onto the cube's top: its 4 corners pair with the cube's top vertices (8-11), the cube's
    top face (1) is hidden, and its apex is its own. Weighted to `upper`; follows the cube's Stretch and BendFix, and
    has a corrective of its own, CapFix, driven by its `upper` bone (like G9 Base Shorts' own correctives)."""
    fig = cube_figure()
    top = [fig["mesh"]["vertices"][v] for v in (8, 9, 10, 11)]
    vertices = [[x, y + GRAFT_GAP_CM, z] for x, y, z in top] + [[0.0, 24.0, 0.0]]
    faces = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]
    coords = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.5, 0.5]]
    skeleton = [dict(b) for b in fig["skeleton"]]
    channels = [dict(c) for c in fig["pose"]]
    return {
        "id": "CubeCap",
        "type": "figure",
        "name": "CubeCap",
        "label": "Cube Cap",
        "parent": "CubeFigure",
        "conform_target": "CubeFigure",
        "graft": {"vertex_pairs": [[0, 8], [1, 9], [2, 10], [3, 11]], "hidden_faces": [1]},
        "source": {
            "asset_url": "/data/DazBlenderBridge/Tests/CubeCap.dsf#CubeCap",
            "geometry_url": "/data/DazBlenderBridge/Tests/CubeCap.dsf#CubeCap-1",
            "vertex_count": len(vertices),
        },
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": len(vertices),
            "vertices": vertices,
            "faces": faces,
            "face_groups": ["Cap"],
            "face_group_indices": [0] * len(faces),
            "face_materials": [0] * len(faces),
            "uv_sets": [{"name": "Cap UV", "coords": coords, "face_indices": [list(f) for f in faces]}],
            "active_uv_set": "Cap UV",
            "subd_viewport_level": 1,
            "subd_render_level": 2,
        },
        "materials": [{"name": "Point", "shader": "Iray Uber",
                       "properties": {"Base Color": {"value": [0.9, 0.1, 0.1], "image": None}}}],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": {"upper": [[v, 1.0] for v in range(len(vertices))]}},
        "pose": channels,
        "morphs": [
            {
                "name": "Stretch", "label": "Stretch", "group": "/Morphs/Tests", "kind": "shape",
                "value": 0.5, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[v, 0.0, 5.0, 0.0] for v in range(len(vertices))], "control": None,
            },
            {
                "name": "BendFix", "label": "Bend Fix", "group": "/Pose Controls/Tests", "kind": "corrective",
                "value": 0.0, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[4, 0.0, 0.0, 1.0]], "control": None,
            },
            {
                "name": "CapFix", "label": "Cap Fix", "group": "/Pose Controls/Tests", "kind": "corrective",
                "value": 0.0, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[4, 2.0, 0.0, 0.0]], "control": "CapFix:Value",
            },
        ],
        "controls": [
            {"id": "CapFix:Value", "label": "Cap Fix", "value": 0.0, "min": 0.0, "max": 1.0, "clamped": True,
             "inputs": [{"op": "spline", "source": {"bone": "upper", "channel": "rotation", "axis": "x"},
                         "keys": [list(k) for k in CAP_FIX_KEYS], "interpolation": "linear"}]},
        ],
        "driven_channels": [],
    }


SHELL_OFFSET_CM = 0.5


def cube_shell():
    """A geometry shell on the cube (like a make-up layer): Daz draws the cube's deformed mesh 0.5 cm out along its
    normals with the shell's own surfaces, which have the cube's material names; the Cap faces are hidden."""
    return {
        "id": "CubePaint",
        "type": "prop",
        "name": "CubePaint",
        "label": "Cube Paint",
        "parent": "CubeFigure",
        "conform_target": None,
        "shell": {"target": "CubeFigure", "offset": SHELL_OFFSET_CM, "materials": [0, None],
                  "face_groups": [True, True]},
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/CubePaint.dsf#CubePaint", "geometry_url": None,
                   "vertex_count": 0},
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": 0, "vertices": [], "faces": [], "face_groups": [], "face_group_indices": [],
            "face_materials": [], "uv_sets": [], "active_uv_set": None, "subd_viewport_level": 0,
            "subd_render_level": 0,
        },
        "materials": [
            {"name": "Skin", "shader": "Iray Uber",
             "properties": {"Base Color": {"value": [0.1, 0.8, 0.2], "image": None}}},
            {"name": "Cap", "shader": "DAZ Studio Default", "properties": {}},
        ],
        "morphs": [],
    }


HAIR_POINTS = 5
HAIR_STEP_CM = 1.5


def cube_hair_strands():
    """(counts, materials, points) of the cube's hair at rest with Stretch at 0.5 (the top face at y 22.5): a 3 x 3
    grid of strands standing on the top face, two lying out of the +X side of the upper half (one rooted 0.2 cm off
    the face), each curling a little; the second material on every other strand."""
    roots = [([x, 22.5, z], [0.0, 1.0, 0.0]) for x in (-3.0, 0.0, 3.0) for z in (-3.0, 0.0, 3.0)]
    roots += [([5.0, 15.0, -2.0], [1.0, 0.0, 0.0]), ([5.2, 18.0, 2.0], [1.0, 0.0, 0.0])]
    counts, materials, points = [], [], []
    for i, (root, d) in enumerate(roots):
        counts.append(HAIR_POINTS)
        materials.append(i % 2)
        for k in range(HAIR_POINTS):
            curl = 0.1 * k * k
            points += [root[0] + HAIR_STEP_CM * k * d[0], root[1] + HAIR_STEP_CM * k * d[1], root[2] + curl]
    return counts, materials, points


def cube_hair():
    """Hair on the cube written as strands (the binary file comes from cube_hair_strands())."""
    counts, _, _ = cube_hair_strands()
    # the labels of Iray Uber on dForce hair (HairA) and of Strand-Based Hair's materials (HairB, no unit)
    line = {"Line Start Width (mm)": {"value": 0.2, "image": None},
            "Line End Width (mm)": {"value": 0.05, "image": None}}
    line_b = {"Line Start Width": {"value": 0.3, "image": None}, "Line End Width": {"value": 0.1, "image": None}}
    return {
        "id": "CubeHair",
        "type": "prop",
        "name": "CubeHair",
        "label": "Cube Hair",
        "parent": "CubeFigure",
        "conform_target": None,
        "strands": {"file": "strands/CubeHair.bin", "strand_count": len(counts), "point_count": sum(counts),
                    "surface": "CubeFigure"},
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/CubeHair.dsf#CubeHair", "geometry_url": None,
                   "vertex_count": 0},
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": 0, "vertices": [], "faces": [], "face_groups": [], "face_group_indices": [],
            "face_materials": [], "uv_sets": [], "active_uv_set": None, "subd_viewport_level": 0,
            "subd_render_level": 0,
        },
        "materials": [
            {"name": "HairA", "shader": "Iray Uber",
             "properties": dict(line, **{"Base Color": {"value": [0.3, 0.15, 0.05], "image": None}})},
            {"name": "HairB", "shader": "Iray Uber",
             "properties": dict(line_b, **{"Base Color": {"value": [0.6, 0.5, 0.3], "image": None}})},
        ],
        "morphs": [],
    }


def write_cube_hair(folder, objects):
    """Writes the strand file of `objects["CubeHair"]` into a package folder."""
    return strands.write(folder, objects["CubeHair"]["strands"], *cube_hair_strands())


HD_LEVEL = 2
HD_BUMP_CM = 0.3


def cube_rest_with_morphs(fig=None):
    """The cube figure's rest vertices with every shape morph at its value (Stretch 0.5: the top at y 22.5)."""
    fig = fig or cube_figure()
    rest = [list(v) for v in fig["mesh"]["vertices"]]
    for mo in fig["morphs"]:
        if mo["kind"] == "shape":
            for i, dx, dy, dz in mo["deltas"]:
                rest[i][0] += dx * mo["value"]
                rest[i][1] += dy * mo["value"]
                rest[i][2] += dz * mo["value"]
    return rest


def cube_hd_points(level=HD_LEVEL):
    """Flat points (Daz order, subd.grid) of the cube figure's HD shape: every grid point on its base face (bilinear,
    with the shape morphs at their values), and inside the top face a bump of up to HD_BUMP_CM along +Y, the "HD
    detail". Not a Catmull-Clark surface: importers must carry any shape, so the points are easy to check."""
    fig = cube_figure()
    m = fig["mesh"]
    rest = cube_rest_with_morphs(fig)
    s, table, count = subd.grid(m["faces"], m["vertex_count"], level)
    w = s + 1
    pts = [0.0] * (3 * count)
    for fi, f in enumerate(m["faces"]):
        p = [rest[k] for k in f]
        top = all(abs(c[1] - 22.5) < 1e-9 for c in p)
        for y in range(w):
            for x in range(w):
                u, v = x / s, y / s
                pos = [(1 - u) * (1 - v) * p[0][c] + u * (1 - v) * p[1][c] + u * v * p[2][c] + (1 - u) * v * p[3][c]
                       for c in range(3)]
                if top and 0 < x < s and 0 < y < s:
                    pos[1] += HD_BUMP_CM * math.sin(math.pi * u) * math.sin(math.pi * v)
                i = table[(fi * w + y) * w + x]
                pts[3 * i:3 * i + 3] = pos
    return pts


def write_cube_hd(folder, objects):
    """Writes the HD file of `objects["CubeFigure"]` into a package folder."""
    return hd.write(folder, objects["CubeFigure"]["hd"], cube_hd_points(objects["CubeFigure"]["hd"]["level"]))


def cube_figure_package(graft=False, shell=False, hair=False, hd_level=0):
    """(manifest, objects) for a daz_to_blender package with the cube figure and the hat prop (and the cap graft,
    the paint shell, the hair: write its strand file with write_cube_hair(); an HD shape of the figure at hd_level:
    write its file with write_cube_hd())."""
    fig = cube_figure()
    if hd_level:
        fig["hd"] = {"file": hd.file_name(fig["id"]), "level": hd_level,
                     "vertex_count": hd.vertex_count(fig["mesh"], hd_level)}
    objects = [fig, box_prop()] + ([cube_cap_graft()] if graft else []) + ([cube_shell()] if shell else [])
    objects += [cube_hair()] if hair else []
    manifest = package.new_manifest(
        "daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION, objects=objects, created=CREATED
    )
    return manifest, {o["id"]: o for o in objects}


def displacement_asset(content_dir="C:/Temp/DbbContent", material="Skin"):
    """An AssetEntry of a displacement map of the cube figure (format/SPEC.md "Displacement maps")."""
    name = f"Cube_Figure_{material}_20261205-120000"
    return {"type": "displacement", "path": f"{content_dir}/Runtime/Textures/DazBlenderBridge/Cube Figure/{name}.png",
            "content_dir": content_dir, "name": name,
            "target_geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "target_label": "Cube Figure", "value": None, "material": material, "displacement_min": -0.25,
            "displacement_max": 0.25, "detail_level": HD_LEVEL}


def clothing_asset(content_dir="C:/Temp/DbbContent", package_dir="C:/Temp/DbbPackage", saved=True):
    """An AssetEntry of clothing for the cube figure (format/SPEC.md "Clothing")."""
    return {"type": "clothing", "path": f"{package_dir}/clothing/Skirt-20261205-120000.duf",
            "content_dir": content_dir, "name": "Skirt",
            "target_geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "target_label": "Cube Figure", "value": None, "projection": "dress_loose",
            "saved_path": f"{content_dir}/People/Cube Figure/Clothing/DazBlenderBridge/Skirt.duf" if saved else None}


def blender_to_daz_manifest(content_dir="C:/Temp/DbbContent", displacement=False, clothing=False):
    """A blender_to_daz manifest listing one morph and one pose preset (with `displacement`, a displacement map
    first; with `clothing`, a clothing asset first)."""
    assets = [clothing_asset(content_dir)] if clothing else []
    assets += [displacement_asset(content_dir)] if displacement else []
    assets += [
        {
            "type": "morph",
            "path": f"{content_dir}/data/DazBlenderBridge/Tests/Morphs/DazBlenderBridge/Bulge.dsf",
            "content_dir": content_dir,
            "name": "Bulge",
            "target_geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "target_label": "Cube Figure",
            "value": 1.0,
        },
        {
            "type": "pose",
            "path": f"{content_dir}/People/DazBlenderBridge/Bend.duf",
            "content_dir": content_dir,
            "name": "Bend",
            "target_geometry_url": None,
            "target_label": "Cube Figure",
            "value": None,
        },
    ]
    return package.new_manifest("blender_to_daz", "Blender", "5.3.0", PLUGIN_VERSION, assets=assets, created=CREATED)
