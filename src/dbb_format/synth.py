"""Small generated packages for tests: no Daz content involved.

`cube_figure_package()` is a two-bone box "figure" plus a prop that uses every record of the format.
"""

import math

from . import package

PLUGIN_VERSION = "0.0.0-test"
CREATED = "2026-12-04T00:00:00Z"


def _identity():
    return [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def _rotation_x_about(deg, center):
    """World matrix of a rotation about the X axis through `center` (Daz space)."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    _, cy, cz = center
    # T(center) * Rx * T(-center): translation = center - Rx * center
    ty = cy - (c * cy - s * cz)
    tz = cz - (s * cy + c * cz)
    return [[1.0, 0.0, 0.0, 0.0], [0.0, c, -s, ty], [0.0, s, c, tz], [0.0, 0.0, 0.0, 1.0]]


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


def cube_figure():
    """A box 'figure' 20 cm tall with bones `lower` and `upper`; `upper` is bent 30 degrees about X."""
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
        "skeleton": [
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
        ],
        "skin": {"method": "linear", "weights": weights},
        "pose": [
            {
                "bone": "lower", "rotation": [0.0, 0.0, 0.0], "translation": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0], "general_scale": 1.0, "world_matrix": _identity(),
            },
            {
                "bone": "upper", "rotation": [30.0, 0.0, 0.0], "translation": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0], "general_scale": 1.0,
                "world_matrix": _rotation_x_about(30.0, (0.0, 10.0, 0.0)),
            },
        ],
        "morphs": [
            {
                "name": "Stretch", "label": "Stretch", "group": "/Morphs/Tests", "kind": "shape",
                "value": 0.5, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[v, 0.0, 5.0, 0.0] for v in upper],
            },
        ],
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
