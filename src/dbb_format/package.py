# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Read and write exchange packages (format/SPEC.md "Package layout")."""

import datetime
import json
import os

from . import arrays, hd, pointcache, schema, strands


class PackageError(Exception):
    """A package that cannot be read or written; `errors` lists every problem found."""

    def __init__(self, message, errors=()):
        self.errors = list(errors)
        detail = "".join(f"\n  - {e}" for e in self.errors[:50])
        more = f"\n  ... and {len(self.errors) - 50} more" if len(self.errors) > 50 else ""
        super().__init__(message + detail + more)


class Package:
    __slots__ = ("manifest", "objects")

    def __init__(self, manifest, objects):
        self.manifest = manifest
        self.objects = objects

    def object_list(self):
        """Objects in manifest order."""
        return [self.objects[e["id"]] for e in self.manifest["objects"]]


def resolve_image(folder, image):
    """Absolute OS path of a MaterialValue.image: package-relative paths (rule 11) are joined to `folder`."""
    if image is None:
        return None
    if schema.ABSOLUTE_PATH_PATTERN.match(image):
        return os.path.normpath(image)
    return os.path.join(folder, *image.split("/"))


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_manifest(direction, app, app_version, plugin_version, objects=(), assets=(), created=None):
    """A Manifest record. `objects` are Object records (entries are derived) or ObjectEntry records."""
    entries = []
    for obj in objects:
        entries.append({
            "id": obj["id"],
            "type": obj["type"],
            "file": f"objects/{obj['id']}.json",
            "label": obj["label"],
        })
    return {
        "format": schema.FORMAT,
        "format_version": schema.FORMAT_VERSION,
        "direction": direction,
        "created": created or utc_now(),
        "generator": {"app": app, "app_version": app_version, "plugin_version": plugin_version},
        "units": "cm",
        "up_axis": "Y",
        "objects": entries,
        "assets": list(assets),
    }


def _reject_constant(name):
    raise ValueError(f"{name} is not allowed in exchange packages")


def load_json(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise PackageError(f"{path}: starts with a UTF-8 byte order mark (not allowed)")
    try:
        return json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError) as e:
        raise PackageError(f"{path}: not valid UTF-8 JSON: {e}") from None


def dump_json(data, path, pretty=False):
    # Pure ASCII (SPEC "Package layout"): DAZ Script's DzFile handles text as Latin-1.
    text = json.dumps(
        data,
        ensure_ascii=True,
        allow_nan=False,
        indent=2 if pretty else None,
        separators=(",", ": ") if pretty else (",", ":"),
    )
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
        f.write("\n")
    os.replace(tmp, path)


def write_package(folder, manifest, objects, strict=True):
    """Validate, then write `manifest` and the Object records (dict id -> Object or list) into `folder`.

    Nothing is written when validation fails.
    """
    if isinstance(objects, (list, tuple)):
        objects = {o["id"]: o for o in objects}
    errors = schema.validate_package_data(manifest, objects, strict)
    extra = sorted(set(objects) - {e["id"] for e in manifest["objects"]})
    if extra:
        errors.append(f"objects not listed in the manifest: {extra}")
    if errors:
        raise PackageError(f"refusing to write an invalid package to {folder}", errors)
    os.makedirs(os.path.join(folder, "objects"), exist_ok=True)
    for entry in manifest["objects"]:
        record, data = arrays.encode(objects[entry["id"]])
        write_bytes(data, os.path.join(folder, *arrays.file_name(entry["id"]).split("/")))
        dump_json(record, os.path.join(folder, *entry["file"].split("/")))
    dump_json(manifest, os.path.join(folder, "manifest.json"), pretty=True)


def write_bytes(data, path):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def read_object(folder, object_id, errors=None, strict=False):
    """The Object `object_id` of the package in `folder` with its arrays in place (format/SPEC.md "Array files"),
    not validated. Problems with its array file go into `errors` (a list), or raise PackageError when it is None."""
    path = os.path.join(folder, "objects", f"{object_id}.json")
    bin_path = os.path.join(folder, *arrays.file_name(object_id).split("/"))
    for p, name in ((path, f"objects/{object_id}.json"), (bin_path, arrays.file_name(object_id))):
        if not os.path.isfile(p):
            raise PackageError(f"{folder}: {name} is missing")
    rec = load_json(path)
    if not isinstance(rec, dict):
        raise PackageError(f"{path}: expected an Object record")
    with open(bin_path, "rb") as f:
        data = f.read()
    own = [] if errors is None else errors
    arrays.decode(rec, data, f"objects/{object_id}", own, strict)
    if errors is None and own:
        raise PackageError(f"{folder}: invalid array file {arrays.file_name(object_id)}", own)
    return rec


def read_package(folder, strict=False):
    """Read and validate a package. Unknown fields are allowed unless `strict`.

    The cyclic garbage collector stays on: turning it off while reading saved 0.07 s on Genesis 9 but moved its
    collections into whatever Blender ran next (docs/ai/agents/platform-facts.md "Package reading and import speed")."""
    manifest = load_json(os.path.join(folder, "manifest.json"))
    if not isinstance(manifest, dict) or manifest.get("format") != schema.FORMAT:
        raise PackageError(f"{folder}: not an exchange package (manifest.json has no format {schema.FORMAT!r})")
    version = manifest.get("format_version")
    if not schema.is_compatible(version):
        raise PackageError(
            f"{folder}: format_version {version!r} cannot be read by this plugin (it reads {schema.FORMAT_VERSION})"
        )
    errors = schema.validate_manifest(manifest, strict)
    if errors:
        raise PackageError(f"{folder}: invalid manifest", errors)
    objects = {}
    errors = []
    for entry in manifest["objects"]:
        objects[entry["id"]] = read_object(folder, entry["id"], errors, strict)
    errors += schema.validate_package_data(manifest, objects, strict)
    for oid, obj in objects.items():  # rule 18: the strand file is there with the size its record says
        rec = obj.get("strands")
        if rec is None:
            continue
        path = os.path.join(folder, *rec["file"].split("/"))
        want = strands.file_size(rec["strand_count"], rec["point_count"])
        if not os.path.isfile(path):
            errors.append(f"objects/{oid}.strands.file: {rec['file']} is missing")
        elif os.path.getsize(path) != want:
            errors.append(f"objects/{oid}.strands.file: {os.path.getsize(path)} bytes, expected {want}")
    for oid, obj in objects.items():  # rule 19: the HD file is there with the size its record says
        rec = obj.get("hd")
        if rec is None:
            continue
        path = os.path.join(folder, *rec["file"].split("/"))
        want = hd.file_size(rec["vertex_count"])
        if not os.path.isfile(path):
            errors.append(f"objects/{oid}.hd.file: {rec['file']} is missing")
        elif os.path.getsize(path) != want:
            errors.append(f"objects/{oid}.hd.file: {os.path.getsize(path)} bytes, expected {want}")
    for oid, obj in objects.items():  # rule 23: the PC2 file is there with the header and size its record says
        rec = obj.get("cache")
        if not isinstance(rec, dict) or not isinstance(rec.get("file"), str):
            continue
        problem = pointcache.check_file(os.path.join(folder, *rec["file"].split("/")), rec)
        if problem:
            errors.append(f"objects/{oid}.cache.file: {problem}")
    if errors:
        raise PackageError(f"{folder}: invalid package", errors)
    return Package(manifest, objects)
