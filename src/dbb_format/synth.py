"""Small generated packages for tests: no Daz content involved.

`cube_figure_package()` is a box "figure" (bones `lower`, `upper` and a driven `tip`) plus a prop that uses every
record of the format.
"""

from . import package, pose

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


def cube_figure_package():
    """(manifest, objects) for a daz_to_blender package with the cube figure and the hat prop."""
    objects = [cube_figure(), box_prop()]
    manifest = package.new_manifest(
        "daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION, objects=objects, created=CREATED
    )
    return manifest, {o["id"]: o for o in objects}


def blender_to_daz_manifest(content_dir="C:/Temp/DbbContent"):
    """A blender_to_daz manifest listing one morph and one pose preset."""
    assets = [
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
