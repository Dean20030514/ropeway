# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Shared test setup: puts src/ on sys.path (tests run with `python -I`, which leaves it off)."""

import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from dbb_format import schema, synth  # noqa: E402


def sample_d2b():
    """Fresh copy of the generated daz_to_blender package (cube figure with sliders, an HD shape, animation and a vertex
    cache, hat prop, cap graft, paint shell, hair, and a shirt fitted to a cube figure the package does not carry) as
    a root dict (the strand, HD and cache files are not written)."""
    manifest, objects = synth.cube_figure_package(graft=True, shell=True, hair=True, hd_level=1, sliders=True,
                                                  animated=True)
    synth.add_cube_cache(manifest, objects)
    manifest["content_dirs"] = ["C:/Daz Library", "/mnt/More Daz"]  # plan item 12.2 (rule 24); never opened
    _, alone = synth.cube_shirt_alone_package()  # plan item 12.4 (rule 25)
    alone["CubeShirt"]["fitted_to"]["samples"] = alone["CubeShirt"]["fitted_to"]["samples"][::5]
    objects.update(alone)
    manifest["objects"].append({"id": "CubeShirt", "type": "figure", "file": "objects/CubeShirt.json",
                                "label": alone["CubeShirt"]["label"]})
    synth.add_cube_cameras(manifest, objects)  # plan item 19.1 (rule 30)
    synth.add_cube_lights(manifest, objects)  # plan item 19.2 (rule 31)
    return {"manifest": copy.deepcopy(manifest), "objects": copy.deepcopy(objects)}


def validate_root(root, strict=True):
    return schema.validate_package_data(root["manifest"], root["objects"], strict)


def get_path(root, keys):
    v = root
    for k in keys:
        v = v[k]
    return v


def strip_type(type_):
    """Yield (kind, inner) for walking: 'record', 'array', 'map' or 'base'."""
    if type_.endswith("|null"):
        type_ = type_[: -len("|null")]
    if type_.startswith("array<"):
        return "array", type_[len("array<"):-1]
    if type_.startswith("map<"):
        return "map", type_[len("map<"):-1]
    if type_ in schema.RECORDS:
        return "record", type_
    return "base", type_


def iter_records(value, type_, keys=()):
    """Yield (record name, key path) for every record instance inside `value` of type `type_`."""
    kind, inner = strip_type(type_)
    if value is None:
        return
    if kind == "record":
        yield inner, keys
        for name, field in schema.RECORDS[inner].items():
            if name in value:
                yield from iter_records(value[name], field.type, keys + (name,))
    elif kind == "array":
        for i, item in enumerate(value):
            yield from iter_records(item, inner, keys + (i,))
    elif kind == "map":
        for k, item in value.items():
            yield from iter_records(item, inner, keys + (k,))
