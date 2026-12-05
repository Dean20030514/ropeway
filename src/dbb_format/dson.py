"""Write DSON assets Daz Studio loads: `.dsf` morph assets and `.duf` pose presets.

Field shapes follow format/SPEC.md "DSON assets written by Blender to Daz", taken from Genesis 9 morphs and pose
presets that Daz Studio ships and loads.
"""

import array
import gzip
import hashlib
import json
import math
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
            out.append({"url": f"{prefix}?{channel}/{axis}/value", "keys": [[0, value]]})
    if "general_scale" in pose:
        out.append({"url": f"{prefix}?scale/general/value", "keys": [[0, pose["general_scale"]]]})
    return out


def pose_duf(asset_id, bones, figure=None, morphs=None, author=DEFAULT_AUTHOR, modified=None):
    """A DSON pose preset (dict).

    `bones`: list of BonePose-like dicts (`bone` plus any of `rotation`, `translation`, `scale`, `general_scale`),
    applied to the selected figure's bones. `figure`: the same channels for the figure node. `morphs`: morph name
    to value.
    """
    animations = []
    if figure:
        animations.extend(_channel_entries("name://@selection:", figure))
    for pose in bones:
        bone = pose["bone"]
        if not bone or any(c in bone for c in ":/?#"):
            raise DsonError(f"bad bone name {bone!r}")
        animations.extend(_channel_entries(f"name://@selection/{bone}:", pose))
    for name, value in (morphs or {}).items():
        _check_name(name, "morph name")
        animations.append({"url": f"name://@selection#{name}:?value/value", "keys": [[0, value]]})
    for a in animations:
        if not math.isfinite(a["keys"][0][1]):
            raise DsonError(f"{a['url']}: value is not a finite number")
    return {
        "file_version": DUF_FILE_VERSION,
        "asset_info": _asset_info(asset_id, "preset_pose", author, modified),
        "scene": {"animations": animations},
    }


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
