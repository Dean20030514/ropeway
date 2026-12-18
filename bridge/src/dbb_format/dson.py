# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Write DSON assets Daz Studio loads: `.dsf` morph assets and `.duf` pose presets.

Field shapes follow format/SPEC.md "DSON assets written by Blender to Daz", taken from Genesis 9 morphs and pose
presets that Daz Studio ships and loads.
"""

import array
import gzip
import hashlib
import json
import math
import ntpath
import os
import re
import sys
import urllib.parse

from .package import utc_now

DSF_FILE_VERSION = "0.6.1.0"
DUF_FILE_VERSION = "0.6.0.0"
DEFAULT_AUTHOR = "DazBlenderBridge"
DELTA_THRESHOLD = 1e-5  # cm; smaller offsets are not written

NAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")
FOLDER_PATTERN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_ .-]*$")
POSE_CHANNELS = (
    ("rotation", ("x", "y", "z")),
    ("translation", ("x", "y", "z")),
    ("scale", ("x", "y", "z")),
)


class DsonError(ValueError):
    pass


class MorphMismatch(DsonError):
    """The edited mesh cannot become a morph of the original (vertex count differs)."""


def quote(path):
    """URL-encode a DSON path or fragment the way Daz Studio writes them (`Daz 3D` -> `Daz%203D`)."""
    return urllib.parse.quote(path, safe="/-._~")


def unquote(url):
    return urllib.parse.unquote(url)


def split_url(url):
    """'/data/a%20b/x.dsf#id' -> ('/data/a b/x.dsf', 'id') with both parts decoded."""
    path, _, fragment = url.partition("#")
    return unquote(path), unquote(fragment)


def _check_name(name, what="name"):
    if not isinstance(name, str) or not NAME_PATTERN.match(name):
        raise DsonError(f"{what} {name!r} may use only letters, digits and '_'")


def _check_folder(folder):
    if not isinstance(folder, str) or not FOLDER_PATTERN.match(folder) or folder.strip(". ") != folder:
        raise DsonError(f"folder name {folder!r} may use only letters, digits, spaces, '_', '-', '.'")


def morph_asset_location(content_dir, geometry_url, name, author=DEFAULT_AUTHOR, file_name=None):
    """Where a morph for the figure goes: (file path, asset id).

    `<content dir>/data/<figure folder>/Morphs/<author>/<name>.dsf`; Daz Studio loads morphs from the figure's
    Morphs folder when it loads the figure. `file_name` (without `.dsf`) replaces the morph name in the file name, for
    two figures that share a folder and get a morph of the same name (a geograft and its target).
    """
    _check_name(name, "morph name")
    _check_folder(author)
    if file_name is not None:
        _check_name(file_name, "file name")
    path, fragment = split_url(geometry_url)
    if not path.startswith("/data/") or not path.lower().endswith(".dsf") or not fragment:
        raise DsonError(f"not a figure geometry URL: {geometry_url!r}")
    figure_folder = path.rsplit("/", 1)[0]
    rel = f"{figure_folder}/Morphs/{author}/{file_name or name}.dsf"
    file_path = os.path.join(content_dir, *rel.strip("/").split("/"))
    return file_path, quote(rel)


def content_asset_id(content_dir, file_path):
    """Asset id of a file inside a content directory: '/People/My Poses/p.duf' (URL-encoded)."""
    rel = os.path.relpath(os.path.abspath(file_path), os.path.abspath(content_dir))
    if rel.startswith("..") or os.path.isabs(rel):
        raise DsonError(f"{file_path} is not inside the content directory {content_dir}")
    return quote("/" + rel.replace(os.sep, "/"))


def topology_fingerprint(vertex_count, faces):
    """SHA-1 (hex) of the vertex count and every face's vertex indices in order.

    Two meshes with the same fingerprint have the same vertices in the same order as far as a morph can tell:
    importers store it, exporters compare before writing a morph.
    """
    flat = array.array("i", (vertex_count, len(faces)))
    for f in faces:
        flat.append(len(f))
        flat.extend(f)
    if sys.byteorder != "little":
        flat.byteswap()
    return hashlib.sha1(flat.tobytes()).hexdigest()


def compute_deltas(base, edited, threshold=DELTA_THRESHOLD):
    """Sparse morph deltas [[index, dx, dy, dz], ...] from two vertex lists in Daz space (cm)."""
    if len(base) != len(edited):
        raise MorphMismatch(
            f"the edited mesh has {len(edited)} vertices but the original has {len(base)}; "
            "a morph needs the same vertices in the same order (remove modifiers that add or remove vertices)"
        )
    deltas = []
    t2 = threshold * threshold
    for i, (a, b) in enumerate(zip(base, edited)):
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        if dx * dx + dy * dy + dz * dz > t2:
            deltas.append([i, dx, dy, dz])
    return deltas


def _asset_info(asset_id, type_, author, modified):
    return {
        "id": asset_id,
        "type": type_,
        "contributor": {"author": author, "email": "", "website": ""},
        "revision": "1.0",
        "modified": modified or utc_now(),
    }


def morph_dsf(asset_id, geometry_url, name, label, group, vertex_count, deltas,
              min_value=0.0, max_value=1.0, author=DEFAULT_AUTHOR, modified=None):
    """A DSON morph asset (dict) for `geometry_url` (the figure's Source.geometry_url)."""
    _check_name(name, "morph name")
    if not group.startswith("/"):
        raise DsonError(f"group {group!r} must start with '/'")
    if min_value > max_value:
        raise DsonError("min_value is greater than max_value")
    for d in deltas:
        if not (0 <= d[0] < vertex_count) or not all(math.isfinite(x) for x in d[1:]):
            raise DsonError(f"bad delta {d!r} for {vertex_count} vertices")
    return {
        "file_version": DSF_FILE_VERSION,
        "asset_info": _asset_info(asset_id, "modifier", author, modified),
        "modifier_library": [
            {
                "id": name,
                "name": name,
                "parent": geometry_url,
                "presentation": {
                    "type": "Modifier/Shape",
                    "label": "",
                    "description": "",
                    "icon_large": "",
                    "colors": [[0.3529412, 0.3529412, 0.3529412], [1, 1, 1]],
                },
                "channel": {
                    "id": "value",
                    "type": "float",
                    "name": "Value",
                    "label": label,
                    "auto_follow": True,
                    "value": 0,
                    "min": min_value,
                    "max": max_value,
                    "clamped": True,
                    "display_as_percent": True,
                    "step_size": 0.01,
                },
                "group": group,
                "morph": {
                    "vertex_count": vertex_count,
                    "deltas": {"count": len(deltas), "values": [list(d) for d in deltas]},
                },
            }
        ],
        # instance id "<name>-1" as in Daz's own morphs: reusing the library id is a "Duplicate id" in Daz
        "scene": {"modifiers": [{"id": name + "-1", "url": "#" + quote(name)}]},
    }


def _channel_entries(prefix, pose):
    out = []
    for channel, axes in POSE_CHANNELS:
        if channel not in pose:
            continue
        values = pose[channel]
        for axis, value in zip(axes, values):
            out.append((f"{prefix}?{channel}/{axis}/value", value))
    if "general_scale" in pose:
        out.append((f"{prefix}?scale/general/value", pose["general_scale"]))
    return out


def _pose_values(bones, figure=None, morphs=None):
    """[(preset URL, value)] of a pose (see `pose_duf`), checked."""
    out = []
    if figure:
        out.extend(_channel_entries("name://@selection:", figure))
    for pose in bones:
        bone = pose["bone"]
        if not bone or any(c in bone for c in ":/?#"):
            raise DsonError(f"bad bone name {bone!r}")
        out.extend(_channel_entries(f"name://@selection/{bone}:", pose))
    for name, value in (morphs or {}).items():
        if not isinstance(name, str) or not name.strip() or any(c in name for c in ":/?#") or \
                any(ord(c) < 32 for c in name):
            raise DsonError(f"bad modifier name {name!r}")
        out.append((f"name://@selection#{quote(name)}:?value/value", value))
    for url, value in out:
        if not math.isfinite(value):
            raise DsonError(f"{url}: value is not a finite number")
    return out


def _preset(asset_id, animations, author, modified, type_="preset_pose"):
    return {
        "file_version": DUF_FILE_VERSION,
        "asset_info": _asset_info(asset_id, type_, author, modified),
        "scene": {"animations": animations},
    }


def pose_duf(asset_id, bones, figure=None, morphs=None, author=DEFAULT_AUTHOR, modified=None):
    """A DSON pose preset (dict).

    `bones`: list of BonePose-like dicts (`bone` plus any of `rotation`, `translation`, `scale`, `general_scale`),
    applied to the selected figure's bones. `figure`: the same channels for the figure node. `morphs`: modifier name
    to value (any Daz modifier name: Genesis 9's own expression presets set "Manic EF 01" as `#Manic%20EF%2001`).
    """
    animations = [{"url": url, "keys": [[0, value]]} for url, value in _pose_values(bones, figure, morphs)]
    return _preset(asset_id, animations, author, modified)


def shape_duf(asset_id, morphs, author=DEFAULT_AUTHOR, modified=None):
    """A DSON shape preset (dict; plan item 21.2c): `morphs`, modifier name to value, as Daz's own shape presets set
    them (`asset_info.type` `preset_shape`, one `name://@selection#<modifier>:?value/value` entry each, 0 included)."""
    if not morphs:
        raise DsonError("a shape preset needs at least one value")
    animations = [{"url": url, "keys": [[0, value]]} for url, value in _pose_values([], morphs=morphs)]
    return _preset(asset_id, animations, author, modified, "preset_shape")


CONSTANT_TOLERANCE = 1e-7  # degrees, cm or scale units: a series closer than this to its first value is one key


def animated_pose_duf(asset_id, frames, fps, start_frame, author=DEFAULT_AUTHOR, modified=None):
    """An animated DSON pose preset (dict; format/SPEC.md "Animation", plan item 10.2).

    `frames`: per frame from `start_frame` on, a dict with the `pose_duf` arguments `bones`, `figure` (optional) and
    `morphs`, every frame the same properties. Each property gets one key `[frame / fps, value]` per frame, or a
    single key at `start_frame / fps` when its values stay within CONSTANT_TOLERANCE of the first."""
    if not frames:
        raise DsonError("an animated pose needs at least one frame")
    if not (isinstance(fps, (int, float)) and math.isfinite(fps) and fps > 0):
        raise DsonError(f"bad frame rate {fps!r}")
    series = {}
    order = []
    for i, fr in enumerate(frames):
        values = _pose_values(fr["bones"], fr.get("figure"), fr.get("morphs"))
        if i == 0:
            order = [url for url, _ in values]
            series = {url: [v] for url, v in values}
            if len(series) != len(order):
                raise DsonError("a property is listed twice")
            continue
        if len(values) != len(order) or any(url not in series for url, _ in values):
            raise DsonError(f"frame {start_frame + i} does not have the same properties as the first frame")
        for url, v in values:
            series[url].append(v)
    times = [(start_frame + i) / fps for i in range(len(frames))]
    animations = []
    for url in order:
        vals = series[url]
        if all(abs(v - vals[0]) <= CONSTANT_TOLERANCE for v in vals):
            keys = [[times[0], vals[0]]]
        else:
            keys = [[t, v] for t, v in zip(times, vals)]
        animations.append({"url": url, "keys": keys})
    return _preset(asset_id, animations, author, modified)


def shown_values(shown, own):
    """`AssetEntry.shown` of a pose preset (format/SPEC.md "DSON assets written by Blender to Daz"): preset URL -> what
    Daz shows at each frame, for the channels whose own value (`own`) differs from it (`shown`) at some frame by more
    than CONSTANT_TOLERANCE; a single value when it is the same at every frame. `shown` and `own`: frames as
    `animated_pose_duf` takes them (`bones`, `figure`); a single pose is one frame."""
    series, differs = {}, set()
    for s, o in zip(shown, own):
        mine = dict(_pose_values(o["bones"], o.get("figure")))
        for url, v in _pose_values(s["bones"], s.get("figure")):
            series.setdefault(url, []).append(v)
            if abs(v - mine.get(url, v)) > CONSTANT_TOLERANCE:
                differs.add(url)
    out = {}
    for url, vals in series.items():
        if url in differs:
            out[url] = vals[:1] if all(abs(v - vals[0]) <= CONSTANT_TOLERANCE for v in vals) else vals
    return out


# ------------------------------------------------------------------ static props (plan item 8.4)

# Iray Uber channels a prop's materials set: id -> (type, label, min, max). Ids and labels as in material files Daz
# Studio saves; "diffuse" (Base Color) is a top-level material key, the rest go into `studio_material_channels`.
UBER_CHANNELS = {
    "diffuse": ("float_color", "Base Color", 0.0, 1.0),
    "Metallic Weight": ("float", "Metallicity", 0.0, 1.0),
    "Glossy Layered Weight": ("float", "Glossy Layered Weight", 0.0, 1.0),
    "Glossy Reflectivity": ("float", "Glossy Reflectivity", 0.0, 1.0),
    "Glossy Roughness": ("float", "Glossy Roughness", 0.0, 1.0),
    "Normal Map": ("float", "Normal Map", 0.0, 2.0),
    "Cutout Opacity": ("float", "Cutout Opacity", 0.0, 1.0),
}
UBER_TYPE = {"type": "studio/material/uber_iray", "version": "1.1.0.0"}


def file_url(path):
    """DSON URL of a file outside the content directories, as Daz writes it: '/C%3A/Users/.../x.duf'. A Windows path
    with a drive is absolute wherever this runs (on Linux `os.path.abspath` would put the working folder in front)."""
    full = ntpath.normpath(path) if ntpath.splitdrive(path)[0] and ntpath.isabs(path) else os.path.abspath(path)
    return "/" + quote(full.replace("\\", "/").lstrip("/"))


def uber_channels(base_color=(0.8, 0.8, 0.8), base_image=None, metallic=0.0, metallic_image=None, roughness=0.5,
                  roughness_image=None, specular=0.5, normal_image=None, normal_strength=1.0, alpha=1.0,
                  alpha_image=None):
    """Iray Uber channel values {id: {"value", "image"}} of a PBR metallic/roughness material: the inverse of
    material.py's reading (Principled Specular IOR Level = Glossy Layered Weight x Glossy Reflectivity)."""
    out = {
        "diffuse": {"value": [float(c) for c in base_color[:3]], "image": base_image},
        "Metallic Weight": {"value": float(metallic), "image": metallic_image},
        "Glossy Layered Weight": {"value": 1.0, "image": None},
        "Glossy Reflectivity": {"value": float(specular), "image": None},
        "Glossy Roughness": {"value": float(roughness), "image": roughness_image},
        "Cutout Opacity": {"value": float(alpha), "image": alpha_image},
    }
    if normal_image:
        out["Normal Map"] = {"value": float(normal_strength), "image": normal_image}
    return out


def split_faces(faces):
    """Daz polygons have 3 or 4 corners: larger faces become a fan of triangles from their first corner. Returns
    (polygons, source face of each polygon)."""
    polys, source = [], []
    for i, f in enumerate(faces):
        if len(f) < 3:
            raise DsonError(f"face {i} has {len(f)} corners")
        if len(f) <= 4:
            polys.append(list(f))
            source.append(i)
        else:
            for k in range(1, len(f) - 1):
                polys.append([f[0], f[k], f[k + 1]])
                source.append(i)
    return polys, source


def _uv_set(uv_id, label, vertex_count, coords, face_uvs, polys, source, faces):
    """A DSON uv_set: one UV per vertex (the first corner's), then the other corners' UVs as overrides."""
    corner_uv = {}  # (face, corner vertex) -> uv index into coords
    for fi, (f, fu) in enumerate(zip(faces, face_uvs)):
        if len(fu) != len(f):
            raise DsonError(f"face {fi}: {len(f)} corners but {len(fu)} UVs")
        for v, u in zip(f, fu):
            corner_uv[(fi, v)] = u
    default = [None] * vertex_count
    for fi, f in enumerate(faces):
        for v in f:
            if default[v] is None:
                default[v] = corner_uv[(fi, v)]
    values = [list(map(float, coords[u])) if u is not None else [0.0, 0.0] for u in default]
    extra = {}  # coords index -> uv index in values
    overrides = []
    for pi, (p, fi) in enumerate(zip(polys, source)):
        for v in p:
            u = corner_uv[(fi, v)]
            if u == default[v] or coords[u] == coords[default[v]]:
                continue
            if u not in extra:
                extra[u] = len(values)
                values.append(list(map(float, coords[u])))
            overrides.append([pi, v, extra[u]])
    return {"id": uv_id, "name": uv_id, "label": label, "vertex_count": vertex_count,
            "uvs": {"count": len(values), "values": values}, "polygon_vertex_indices": overrides}


def _channel(cid, entry, instance):
    type_, label, lo, hi = UBER_CHANNELS[cid]
    ch = {"id": cid, "type": type_, "label": label, "value": entry["value"], "current_value": entry["value"]}
    if not instance:
        ch.update({"min": lo, "max": hi, "clamped": True, "mappable": True})
    if entry.get("image"):
        ch["image_file"] = file_url(entry["image"])
    return ch


def _material(mat_id, channels, instance):
    m = {"id": mat_id}
    if "diffuse" in channels:
        m["diffuse"] = {"channel": _channel("diffuse", channels["diffuse"], instance)}
    rest = [{"channel": _channel(cid, e, instance)} for cid, e in channels.items() if cid != "diffuse"]
    m["extra"] = [dict(UBER_TYPE), {"type": "studio_material_channels", "channels": rest}]
    return m


def prop_duf(asset_id, name, label, mesh, materials, author=DEFAULT_AUTHOR, modified=None):
    """A DSON scene file (dict) holding one static prop with its geometry, UVs and Iray Uber materials embedded, as
    Daz Studio itself saves scenes (format/SPEC.md "DSON assets written by Blender to Daz").

    `mesh`: `vertices` (Daz cm, in the order Daz must keep), `faces` (vertex index lists), `face_groups` and
    `face_group_indices`, `face_materials` (index into `materials`), optional `uv` ({"name", "coords",
    "face_indices"}, per face and corner an index into coords). `materials`: [(name, channels)] with channels from
    `uber_channels()`. Returns (dict, source face of each Daz polygon)."""
    _check_name(name, "prop name")
    verts = mesh["vertices"]
    faces = mesh["faces"]
    n = len(verts)
    for i, f in enumerate(faces):
        if any(not (0 <= v < n) for v in f) or len(set(f)) != len(f):
            raise DsonError(f"face {i} has a vertex index out of range or twice")
    if not all(math.isfinite(c) for v in verts for c in v):
        raise DsonError("a vertex coordinate is not a finite number")
    groups = list(mesh["face_groups"])
    mats = [m for m, _ in materials]
    if len(set(mats)) != len(mats) or len(set(groups)) != len(groups):
        raise DsonError("material and face group names must be unique")
    gi, mi = mesh["face_group_indices"], mesh["face_materials"]
    if len(gi) != len(faces) or len(mi) != len(faces):
        raise DsonError("face_group_indices and face_materials need one entry per face")
    if any(not (0 <= g < len(groups)) for g in gi) or any(not (0 <= m < len(mats)) for m in mi):
        raise DsonError("a face group or material index is out of range")
    polys, source = split_faces(faces)
    geom_id = name + "-geometry"
    geometry = {
        "id": geom_id, "name": geom_id, "type": "polygon_mesh",
        "vertices": {"count": n, "values": [[float(c) for c in v] for v in verts]},
        "polygon_groups": {"count": len(groups), "values": groups},
        "polygon_material_groups": {"count": len(mats), "values": mats},
        "polylist": {"count": len(polys), "values": [[gi[s], mi[s]] + p for p, s in zip(polys, source)]},
    }
    uv = mesh.get("uv")
    uv_lib = []
    if uv:
        uv_id = re.sub(r"[^A-Za-z0-9_ .-]+", "_", uv["name"]) or "UVs"
        uv_lib.append(_uv_set(uv_id, uv["name"], n, uv["coords"], uv["face_indices"], polys, source, faces))
        geometry["default_uv_set"] = "#" + quote(uv_id)
    lo = [min(v[k] for v in verts) for k in range(3)] if verts else [0.0] * 3
    hi = [max(v[k] for v in verts) for k in range(3)] if verts else [0.0] * 3
    center = [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]
    node = {
        "id": name, "name": name, "type": "node", "label": label, "rotation_order": "XYZ", "inherits_scale": True,
        "center_point": [{"id": a, "type": "float", "value": c} for a, c in zip("xyz", center)],
        "end_point": [{"id": a, "type": "float", "value": c} for a, c in zip("xyz", (center[0], hi[1], center[2]))],
        "presentation": {"type": "Prop", "label": "", "description": ""},
    }
    geom_inst = geom_id + "-1"
    scene_node = {"id": name + "-1", "url": "#" + quote(name), "name": name, "label": label,
                  "geometries": [{"id": geom_inst, "url": "#" + quote(geom_id), "name": geom_id,
                                  "type": "polygon_mesh"}]}
    instances = []
    for mat_name, channels in materials:
        inst = _material(mat_name + "-1", channels, True)
        inst["url"] = "#" + quote(mat_name)
        inst["geometry"] = "#" + geom_inst
        inst["groups"] = [mat_name]
        if uv_lib:
            inst["uv_set"] = "#" + quote(uv_lib[0]["id"])
        instances.append(inst)
    scene = {"nodes": [scene_node], "materials": instances}
    if uv_lib:
        scene["uvs"] = [{"id": uv_lib[0]["id"] + "-1", "url": "#" + quote(uv_lib[0]["id"]), "parent": "#" + geom_inst}]
    data = {
        "file_version": DSF_FILE_VERSION,
        "asset_info": _asset_info(asset_id, "scene_subset", author, modified),
        "geometry_library": [geometry],
        "node_library": [node],
        "material_library": [_material(m, ch, False) for m, ch in materials],
        "scene": scene,
    }
    if uv_lib:
        data["uv_set_library"] = uv_lib
    return data, source


def write_dson(path, data, compress=False):
    """Write a DSON dict as UTF-8 JSON (gzip-compressed when `compress`, as Daz Studio does by default)."""
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":"))
    raw = text.encode("utf-8")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(gzip.compress(raw, mtime=0) if compress else raw)
    os.replace(tmp, path)


def read_dson(path):
    """Read a DSON file, compressed or not."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))
