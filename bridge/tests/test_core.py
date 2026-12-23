# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format, the compiled module (plan item 29): its modules stand where the Python modules stood, with their
names, signatures, Python types and exceptions. What the functions compute is tested in Rust
(crates/dbb-format/tests); this file tests what only Python sees."""

import array
import copy
import csv
import importlib
import inspect
import os
import pathlib
import pickle
import re
import shutil
import struct
import sys
import tempfile
import unittest

import _support
import _synth as synth
import dbb_format
from dbb_format import (animation, arkit, arrays, axes, camera, dson, facecap, formula, hd, ifacialmocap, lights, mailbox, material, package, png, pointcache, pose, retarget, rotation, schema, shells, sliders,
                        strands, subd)

MODULES = ("axes", "formula", "lights", "png", "retarget", "rotation", "shells", "strands", "subd", "schema", "arrays", "hd",
           "pointcache", "package", "camera", "dson", "pose", "sliders", "arkit", "facecap", "ifacialmocap", "animation",
           "material", "mailbox")

# the signatures the Python modules had (plan item 29.1: Python names stay); cut's default was frozenset()
SIGNATURES = {
    "axes": {"matrix_to_blender": "(m)", "matrix_to_daz": "(m)", "point_to_blender": "(p)", "point_to_daz": "(p)",
             "points_to_blender_flat": "(points)", "quat_to_blender": "(q)", "quat_to_daz": "(q)",
             "quat_to_matrix": "(q)", "transform_point": "(m, p)", "vector_to_blender": "(v)", "vector_to_daz": "(v)"},
    "formula": {"atom": "(s)", "combine": "(control, contributions)",
                "evaluate": "(controls, read_source, own=None, roots=None)", "fold": "(controls, roots, sliders=())",
                "folded_expression": "(folded, cid, var_of, digits=10, cut=None)",
                "input_expression": "(inp, var, scale=1.0, digits=None)", "input_value": "(inp, x)",
                "node_value": "(node, values)", "num": "(x, digits=None)", "order": "(controls)",
                "plan_drivers": "(folded, targets, keyof, limit=255)", "product_node": "(folded, factors, divisors=())",
                "segments": "(keys, interpolation)", "spline": "(keys, interpolation, x)",
                "spline_expression": "(keys, interpolation, var, scale=1.0, digits=None)",
                "sum_node": "(folded, terms, constant=0.0)", "variable_name": "(i)"},
    "lights": {"_mul": "(a, b)", "_rot": "(axis, degrees)", "blender_light": "(light)", "candela": "(light)",
               "dome_mapping": "(env)", "dome_matrix": "(env)", "emission_strength": "(units, value, efficacy=15.0)",
               "euler_xyz": "(m)", "exposure": "(tm)", "exposure_scale": "(tm)", "flux": "(light)",
               "ies_flux": "(text)", "ies_scale": "(text, light)", "light_rgb": "(light)", "linear_color": "(color)",
               "luminance": "(rgb)", "sky_ratios": "(elevation)", "sky_rotation": "(x, y)", "sky_strength": "(sky)",
               "sky_world": "(sky)", "spot_cos": "(light)", "spot_exponent": "(light)",
               "spot_profile": "(light, angle)", "sun_direction": "(sky)", "temperature_rgb": "(kelvin)"},
    "png": {"encode_gray16": "(width, height, values)", "encode_gray16_raw": "(width, height, raw)",
            "read_gray16": "(path)", "write_gray16": "(path, width, height, values)"},
    "retarget": {"bone_map": "(source_names, target_names, kind=None, leaves=())",
                 "canonical_pairs": "(mapping, source_kind_, target_kind_)", "is_leaf": "(name, children=0)",
                 "normalize": "(name)", "source_kind": "(names)", "target_kind": "(names)",
                 "twist_pairs": "(target_kind_, mapping)"},
    "rotation": {"axis_angle_quat": "(axis, degrees)", "channel_rotation": "(channels, rotation_order)",
                 "channels_from_matrix": "(r, rotation_order)", "channels_near": "(r, rotation_order, near)",
                 "compatible_euler": "(eul, old)", "euler_solutions": "(r, rotation_order)",
                 "local_rotation": "(channels, rotation_order, orientation)", "quat_conj": "(q)",
                 "quat_from_daz": "(q)", "quat_mul": "(a, b)", "quat_to_daz": "(q)", "rotate_vector": "(q, v)"},
    "shells": {"drawn_faces": "(target, shell)"},
    "strands": {"check": "(counts, materials, points, n_materials)", "file_name": "(object_id)",
                "file_size": "(strand_count, point_count)", "pack": "(counts, materials, points)",
                "read": "(folder, obj)", "unpack": "(data, strand_count, point_count)",
                "write": "(folder, record, counts, materials, points)"},
    "subd": {"base_edges": "(faces)", "blender_order": "(faces, nv, edges, level)", "counts": "(nv, nf, ne, level)",
             "faces_at": "(faces, nv, level, interior_from_face=True, halves_from_mid=True)",
             "grid": "(faces, nv, level, interior_from_face=True, halves_from_mid=True)"},
    # plan item 29.2; the old modules' regex constants (ABSOLUTE_PATH_PATTERN and so on) and pointcache.HEADER had no
    # user outside them, here or in DazBlenderMCP, and are gone
    "schema": {"check_record": "(value, record, path, errors, strict)",
               "check_type": "(value, type_, path, errors, strict)", "image_path_problem": "(image)",
               "is_compatible": f"(version, own={schema.FORMAT_VERSION!r})",
               "validate_mailbox_message": "(message, record, strict=True)",
               "validate_manifest": "(manifest, strict=True)", "validate_object": "(obj, strict=True, path='object')",
               "validate_package_data": "(manifest, objects, strict=True)"},
    "arrays": {"decode": "(rec, data, path, errors, strict=False)", "encode": "(obj)", "file_name": "(object_id)",
               # plan item 29.2's buffers for foreach_set
               "blender_points": "(vertices, double=False)", "face_values": "(values, typecode)",
               "key_coordinates": "(basis, deltas)", "loops": "(faces)", "uv_loops": "(coords, face_indices)"},
    "hd": {"file_name": "(object_id)", "file_size": "(vertex_count)", "pack": "(points)", "read": "(folder, obj)",
           "to_blender": "(points, perm)", "unpack": "(data, count)", "vertex_count": "(mesh, level)",
           "write": "(folder, record, points)"},
    "pointcache": {"check_file": "(path, record)", "file_name": "(object_id)",
                   "file_size": "(vertex_count, frame_count)", "from_daz": "(points)",
                   "header": "(vertex_count, frame_count, start_frame)",
                   "pack": "(points, vertex_count, frame_count, start_frame)", "read": "(folder, obj)",
                   "read_header": "(data)", "to_daz": "(points)", "unpack": "(data, vertex_count, frame_count)",
                   "write": "(folder, record, points, start_frame)"},
    "package": {"dump_json": "(data, path, pretty=False)", "load_json": "(path)",
                "new_manifest": "(direction, app, app_version, plugin_version, objects=(), assets=(), created=None)",
                "read_object": "(folder, object_id, errors=None, strict=False, buffers=False)",
                "read_package": "(folder, strict=False, buffers=False)",
                "resolve_image": "(folder, image)", "utc_now": "()", "write_bytes": "(data, path)",
                "write_package": "(folder, manifest, objects, strict=True)"},
    # plan item 29.3; dson's NAME_PATTERN and FOLDER_PATTERN (regex constants) and camera's _C had no user outside them,
    # here or in DazBlenderMCP, and are gone
    "camera": {"blender_matrix": "(matrix)", "blender_settings": "(cam, frame=None)", "daz_camera": "(settings, matrix, size)",
               "daz_matrix": "(matrix)", "fitted": "(settings, size)", "frame_values": "(cam, frame=None)",
               "object_matrix": "(matrix)", "ortho_height": "(focal, focal_distance)",
               "project": "(cam, point, frame=None, size=None)", "shift_offset": "(focal, frame_width)"},
    "dson": {"animated_pose_duf": "(asset_id, frames, fps, start_frame, author='DazBlenderBridge', modified=None)",
             "compute_deltas": "(base, edited, threshold=1e-05)", "content_asset_id": "(content_dir, file_path)",
             "file_url": "(path)",
             "morph_asset_location": "(content_dir, geometry_url, name, author='DazBlenderBridge', file_name=None)",
             "morph_dsf": "(asset_id, geometry_url, name, label, group, vertex_count, deltas, min_value=0.0, max_value=1.0, "
                          "author='DazBlenderBridge', modified=None)",
             "pose_duf": "(asset_id, bones, figure=None, morphs=None, author='DazBlenderBridge', modified=None)",
             "prop_duf": "(asset_id, name, label, mesh, materials, author='DazBlenderBridge', modified=None)",
             "quote": "(path)", "read_dson": "(path)",
             "shape_duf": "(asset_id, morphs, author='DazBlenderBridge', modified=None)", "shown_values": "(shown, own)",
             "split_faces": "(faces)", "split_url": "(url)", "topology_fingerprint": "(vertex_count, faces)",
             "uber_channels": "(base_color=(0.8, 0.8, 0.8), base_image=None, metallic=0.0, metallic_image=None, "
                              "roughness=0.5, roughness_image=None, specular=0.5, normal_image=None, normal_strength=1.0, "
                              "alpha=1.0, alpha_image=None)",
             "unquote": "(url)", "write_dson": "(path, data, compress=False)"},
    "pose": {"channels_from_local": "(bone, local, near=None)",
             "channels_from_world": f"(skeleton, world_by_bone, object_matrix={pose.IDENTITY!r}, near=None)",
             "compose": "(bone, parent, local, center=None)",
             "current_centers": "(skeleton, driven_pivots, values, point='center')",
             "deviation": f"(skeleton, pose, object_matrix={pose.IDENTITY!r}, centers=None)",
             "local_from_world": "(bone, parent, world)", "local_matrix": "(bone, bone_pose, center=None)",
             "mat_inverse": "(m)", "mat_mul": "(a, b)", "rigid_inverse": "(m)", "translation": "(t)",
             "world_matrices": f"(skeleton, pose, object_matrix={pose.IDENTITY!r}, centers=None)"},
    "sliders": {"channel_offsets": "(offset_channels, values)", "group_key": "(path)", "helper_name": "(bone, role)",
                "helper_scale": "(entry, values)", "hidden_name": "(cid)", "modifier_name": "(control_id, figure_name)",
                "own_pose": "(pose, formulas, own=None)", "own_scale": "(channels, scale)", "property_name": "(name)",
                "scale_helpers": "(bones, scale_channels)", "scale_values": "(formulas, own=None)",
                "slider_ids": "(controls)"},
    # plan item 29.3's second commit; the old private helpers (facecap._rx, _ry, _rz, _BY_LOWER, _TIMECODE,
    # animation._closure, _flat, _uniform_scale) had no user outside their modules and are gone
    "arkit": {"from_properties": "(props)", "layer": "(controls, figure_name, table=None)",
              "own_property": "(slider_id)", "own_value": "(user, target, values)",
              "own_values": "(user, targets, values)", "to_properties": "(lay)"},
    "facecap": {"angle_between": "(a, b)", "apply": "(m, v)", "arkit_name": "(column)", "axis_angle": "(m)",
                "calibrate": "(cap, row)", "facecap_rotation": "(x, y, z)", "frames": "(times, fps, start)",
                "llf_rotation": "(yaw, pitch, roll)", "matmul": "(a, b)", "mirrored": "(name)",
                "read_capture": "(text)", "read_facecap": "(text)", "read_llf": "(text)", "rotation": "(axis, angle)",
                "split_rotation": "(m, fractions)", "swap_sides": "(cap)", "timecode_parts": "(tc)",
                "timecode_rate": "(frame_fields)", "transpose": "(a)"},
    "ifacialmocap": {"parse_frame": "(data)", "slots": "(previous, count, now)"},
    "animation": {"animated": "(rec, count)", "channel_record": "(key, values)", "family_skeleton": "(family)",
                  "figure_keys": "(family, chains, count, label=None)", "frames": "(timeline)",
                  "pose_properties": "(bone_poses)", "property_key": "(ch)", "same": "(a, b, eps=1e-09)",
                  "series": "(values, count)", "to_channels": "(static, per_frame)", "varies": "(values, eps=1e-09)",
                  "world_series": "(obj, count)"},
    # plan item 29.3's third commit; recipe's default resolve was `lambda path: path` (None now, the same); the old
    # private helpers (_mul, _div, _add, _sub, _lerp, _product, _Props, _uber...) and volume (whose first argument was
    # a _Props) had no user outside the module and its tests, here or in DazBlenderMCP, and are gone
    "material": {"_mean": "(v)", "_mix": "(fac, a, b)", "_mono": "(ch, mode)", "_one_minus": "(ch)",
                 "_quotient": "(a, b)", "_reduce": "(v, mode)", "_sum": "(*terms)", "_times": "(a, b)",
                 "bias_and_gain": "(t, bias, gain)", "constant": "(ch)", "describe": "(r)", "family": "(shader)",
                 "interior_reflectance": "(vol)", "ior_from_f0": "(f0)", "ior_from_reflectivity": "(r)",
                 "nominal": "(ch)", "recipe": "(material, resolve=None)",
                 "root_to_tip_mean": "(bias, gain, samples=256)", "textures": "(ch)"},
    # plan item 29.3's fourth commit; wait's clock and sleep were time.monotonic and time.sleep (None now: the same,
    # with the GIL released while sleeping); the old private helpers (_check_app, _write, _take_marker, _remove) and
    # the modules it imported (datetime, os, secrets, tempfile, time, package, schema) had no user outside the module
    # and its tests, here or in DazBlenderMCP, and are gone
    "mailbox": {"claim": "(path)", "default_root": "(environ=None)", "finish": "(path)",
                "inbox_path": "(root, to)", "is_claimed": "(root, to, request_id)",
                "listeners": "(root, app, now=None, stale_s=20.0, clean=True)", "marker_path": "(request_file)",
                "new_id": "(app)", "new_request": "(manifest, sender, options=None, action='import_package', app=None)",
                "other_versions": "(found, mine)", "parse_utc": "(text)",
                "pending": "(root, inbox, now=None, max_age_s=86400.0, newest_first=False)",
                "presence_path": "(root, app, pid)", "read_claimed": "(path)", "read_message": "(path, record)",
                "read_reply": "(root, request_id, remove=True)", "remove_presence": "(root, app, pid=None)",
                "reply_path": "(root, request_id)", "request_id_of": "(path)",
                "request_path": "(root, to, request_id)", "send_request": "(root, to, manifest, sender, options=None)",
                "utc": "(t=None)",
                "wait": "(root, to, request_id, claim_timeout=10.0, reply_timeout=300.0, poll=0.1, clock=None, "
                        "sleep=None)",
                "withdraw": "(root, to, request_id)",
                "write_presence": "(root, app, program, pid=None, started=None, actions=('import_package',))",
                "write_reply": "(root, request_id, sender, ok, message, warnings=(), seconds=0.0)"},
}
CONSTANTS = {
    "axes": {"BLENDER_TO_DAZ_SCALE": float, "DAZ_TO_BLENDER_SCALE": float, "_C": tuple, "_CT": tuple},
    "formula": {"DIGITS": int, "EXPAND_LIMIT": float, "EXPRESSION_LIMIT": int, "INTERPOLATIONS": tuple, "OPS": tuple},
    "lights": {"EMISSION_CD": float, "EMISSION_UNITS": dict, "IES_K": float, "LUX": float, "PLAIN_AREA": float,
               "POINT_FLUX": float, "SKY_K": float, "SKY_MULTIPLIER": float, "SKY_TABLE": tuple, "SPOT_PLAIN": float,
               "SPOT_PLAIN_EXPONENT": float, "SPOT_SHAPE_POWER": dict, "TONE_ISO": float, "TONE_ISO0": float,
               "TONE_OFF": float, "_C": list, "_CT": list},
    "png": {"SIGNATURE": bytes},
    "retarget": {n: tuple for n in ("CALIBRATED", "ESSENTIAL", "FEET", "FINGERS", "G38_MIDDLE", "G38_SIDE", "LEFT",
                                    "SIDES", "UP_FROM", "UP_TO")}
    | {n: dict for n in ("FINGERPRINTS", "SOURCES", "SOURCE_LABELS", "TARGETS", "TARGET_LABELS", "TWISTS")},
    "rotation": {"AXES": dict, "ORDERS": tuple},
    "strands": {"MIN_POINTS": int, "STRAND_DIR": str},
    "subd": {"CORNERS": tuple, "HALVES_FROM_MID": bool, "INTERIOR_FROM_FACE": bool, "MAX_LEVEL": int},
    "schema": {n: tuple for n in ("ANIMATED_BONE_CHANNELS", "BASE_TYPES", "CLOTHING_FIELDS", "CLOTHING_OPTIONAL",
                                  "DISPLACEMENT_FIELDS", "ENVIRONMENT_MODES", "FACE_GROUPS", "LIGHT_KINDS",
                                  "LIGHT_SHAPES", "MAILBOX_RECORDS", "PROJECTIONS", "ROTATION_ORDERS",
                                  "SMOOTHING_TYPES", "UPDATES")}
    | {n: str for n in ("CONTENT_TYPE_ROOT", "FORMAT", "FORMAT_VERSION", "MAILBOX_FORMAT", "MAILBOX_VERSION",
                        "TEXTURE_DIR")}
    | {"CREATED_PATTERN": re.Pattern, "ID_PATTERN": re.Pattern, "MAX_DETAIL_LEVEL": int, "RECORDS": dict, "F": type,
       "Field": type},
    "arrays": {"ALIGN": int, "Buffer": type, "FIELDS": tuple, "SUFFIX": str},
    "hd": {"HD_DIR": str},
    "pointcache": {"CACHE_DIR": str, "MAGIC": bytes, "VERSION": int},
    "package": {"Package": type},
    "camera": {n: float for n in ("DOF_FSTOP_SCALE", "ORTHO_VIEW", "SHIFT_MIN", "SHIFT_PER_FOCAL", "SHIFT_PER_FRAME", "SKEW")},
    "dson": {"CONSTANT_TOLERANCE": float, "DEFAULT_AUTHOR": str, "DELTA_THRESHOLD": float, "DSF_FILE_VERSION": str,
             "DUF_FILE_VERSION": str, "POSE_CHANNELS": tuple, "UBER_CHANNELS": dict, "UBER_TYPE": dict},
    "pose": {"IDENTITY": tuple},
    "sliders": {"NAME_BYTES": int, "SAME": float},
    "arkit": {"GENESIS9": dict, "NAMES": tuple},
    "facecap": {"FACECAP_FIXED": int, "HEAD_SPLIT": tuple, "LLF_EYES": tuple, "LLF_FIXED": tuple, "LLF_HEAD": tuple,
                "RATES": tuple},
    "ifacialmocap": {"MAX_DATAGRAM": int, "PORT": int, "RATE": int, "START": str, "TCP_END": str, "TOKEN": str},
    "animation": {"KINDS": tuple, "SAME": float, "UNIFORM": float},
    "material": {n: float for n in ("BUMP_PIXELS", "DEFAULT_SSS_SCALE_M", "LAYER_DARKENING", "LAYER_DARKENING_PBRSKIN",
                                    "LAYER_DARKENING_PBRSKIN_COAT", "MAX_SSS_SCALE_M", "MIN_SSS_SCALE_M",
                                    "QUOTIENT_FLOOR", "REFLECTIVITY_F0", "VOLUME_PASSES_COAT", "VOLUME_PASSES_PBRSKIN",
                                    "VOLUME_PASSES_SPECULAR")}
    | {n: str for n in ("FAMILY_GENERIC", "FAMILY_HAIR", "FAMILY_PBRSKIN", "FAMILY_UBER")}
    | {n: type for n in ("Value", "Texture", "Product", "OneMinus", "Mix", "Sum", "Mono", "Quotient")}
    | {"DEFAULT_RADIUS": tuple, "RECIPE_VERSION": int},
    "mailbox": {n: str for n in ("CLAIM", "ENV", "FORMAT", "VERSION")}
    | {n: float for n in ("CLAIM_WAIT_S", "MAX_AGE_S", "REFRESH_S", "STALE_S")}
    | {"ACTIONS": tuple, "APPS": tuple, "INBOXES": dict},
}
ERRORS = {("formula", "FormulaError"): ValueError, ("png", "PNGError"): Exception,
          ("strands", "StrandsError"): Exception, ("subd", "SubdError"): Exception,
          ("hd", "HDError"): Exception, ("pointcache", "CacheError"): Exception, ("package", "PackageError"): Exception,
          ("dson", "DsonError"): ValueError, ("dson", "MorphMismatch"): dson.DsonError,
          ("mailbox", "MailboxError"): Exception}
CUBE = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]


class ModulesTest(unittest.TestCase):
    def test_registered_where_the_python_modules_were(self):
        self.assertEqual(dbb_format.MODULES, MODULES)
        for name in MODULES:
            module = getattr(dbb_format, name)
            full = f"dbb_format.{name}"
            self.assertEqual(module.__name__, full)
            self.assertIs(sys.modules[full], module, full)
            self.assertIs(importlib.import_module(full), module)
            self.assertFalse(hasattr(module, "__file__"), f"{full} is a Python file, not the Rust module")

    def test_one_file(self):
        """dbb_format is the module `cargo xtask pymodule` built, not a folder left from before plan item 29.4 (one with
        an __init__.py would be imported instead)."""
        src = os.path.join(_support.ROOT, "src")
        name = "dbb_format.pyd" if sys.platform == "win32" else "dbb_format.abi3.so"
        self.assertTrue(os.path.samefile(dbb_format.__file__, os.path.join(src, name)), dbb_format.__file__)
        self.assertFalse(os.path.exists(os.path.join(src, "dbb_format")))

    def test_top_level_names(self):
        names = {"schema": ["FORMAT", "FORMAT_VERSION", "is_compatible", "validate_manifest", "validate_object",
                            "validate_package_data"],
                 "package": ["Package", "PackageError", "new_manifest", "read_package", "write_package"]}
        self.assertEqual(sorted(dbb_format.__all__), sorted(n for public in names.values() for n in public))
        for module, public in names.items():
            for name in public:
                self.assertIs(getattr(dbb_format, name), getattr(getattr(dbb_format, module), name), name)

    def test_submodule_imports(self):
        from dbb_format.subd import grid  # noqa: PLC0415  (the form the other modules use)
        self.assertIs(grid, subd.grid)
        # every way to import one gives the registered module, relative imports as the extension's files write them too
        self.assertIs(_support.schema, schema)
        inside = {"__name__": "dbb_format.other", "__package__": "dbb_format"}
        exec("from . import package, subd", inside)
        self.assertIs(inside["package"], package)
        self.assertIs(inside["subd"], subd)

    def test_names_and_signatures(self):
        for name, functions in SIGNATURES.items():
            module = getattr(dbb_format, name)
            for fn, signature in functions.items():
                self.assertEqual(str(inspect.signature(getattr(module, fn))), signature, f"{name}.{fn}")
            for const, kind in CONSTANTS.get(name, {}).items():
                self.assertIs(type(getattr(module, const)), kind, f"{name}.{const}")
            public = {n for n in dir(module) if not n.startswith("__")}
            known = set(functions) | set(CONSTANTS.get(name, {})) | {e for m, e in ERRORS if m == name}
            self.assertEqual(public - known, set(), f"{name}: new names (add them here, and to the docs)")

    def test_errors(self):
        for (name, error), base in ERRORS.items():
            cls = getattr(getattr(dbb_format, name), error)
            self.assertEqual(cls.__module__, f"dbb_format.{name}")
            self.assertIs(cls.__mro__[1], base, error)

    def test_axes(self):
        self.assertEqual(axes.vector_to_blender((1, 2, 3)), (1, -3, 2))
        self.assertIs(type(axes.vector_to_blender((1, 2, 3))[0]), int)
        self.assertIs(type(axes.point_to_blender((1, 2, 3))), tuple)
        self.assertIs(type(axes.points_to_blender_flat([(1, 2, 3)])), list)
        self.assertIs(type(axes.matrix_to_blender([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]])[0]), list)
        with self.assertRaisesRegex(ValueError, "not enough values to unpack"):
            axes.vector_to_blender([1, 2])
        with self.assertRaises(TypeError):
            axes.vector_to_blender(5)

    def test_rotation(self):
        self.assertIs(type(rotation.euler_solutions([[1, 0, 0], [0, 1, 0], [0, 0, 1]], "XYZ")[0]), tuple)
        self.assertEqual(rotation.compatible_euler([1, 2, 3], [0, 0, 0]), (1, 2, 3))
        with self.assertRaisesRegex(ValueError, "unknown rotation order 'XXY'"):
            rotation.channel_rotation([1, 2, 3], "XXY")

    def test_shells(self):
        target = {"mesh": {"face_materials": [0, 1], "face_group_indices": [0, 0]}}
        # a material is drawn where its entry is not None (Daz's material index), a face group where it is truthy
        self.assertEqual(shells.drawn_faces(target, {"materials": [0, None], "face_groups": [1]}), [True, False])

    def test_strands(self):
        data = strands.pack([2], [0], [0.5] * 6)
        self.assertIs(type(data), bytes)
        self.assertEqual(struct.unpack("<2I6f", data), (2, 0) + (0.5,) * 6)
        counts, materials, points = strands.unpack(data, 1, 2)
        self.assertEqual((counts.typecode, materials.typecode, points.typecode), ("I", "I", "f"))
        self.assertIs(type(strands.check([2], [0], [0.0] * 6, 1)), list)
        with self.assertRaises(strands.StrandsError):
            strands.unpack(b"abc", 1, 2)
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            record = {"strands": {"file": "strands/x.bin", "strand_count": 1, "point_count": 2}, "materials": []}
            with self.assertRaises(FileNotFoundError) as cm:
                strands.read(d, record)
            self.assertEqual(os.path.normcase(cm.exception.filename),
                             os.path.normcase(os.path.join(d, "strands", "x.bin")))

    def test_png(self):
        with self.assertRaises(png.PNGError):
            png.encode_gray16(0, 1, [])
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            path = os.path.join(d, "x.png")
            with self.assertRaises(FileNotFoundError) as cm:
                png.read_gray16(path)
            self.assertEqual(cm.exception.filename, path)
            self.assertIs(png.write_gray16(path, 1, 1, [7]), path)
            width, height, values = png.read_gray16(path)
            self.assertEqual((width, height, values.typecode, list(values)), (1, 1, "H", [7]))

    def test_subd(self):
        size, table, vertex_count = subd.grid(CUBE, 8, 1)
        self.assertEqual((size, table.typecode, vertex_count), (2, "i", 26))
        edges, directions, n = subd.base_edges(CUBE)
        self.assertEqual((edges.typecode, directions.typecode, n), ("i", "b", 12))
        self.assertIsInstance(subd.faces_at(CUBE, 8, 1), array.array)
        self.assertIs(type(subd.counts(8, 6, 12, 1)), tuple)
        with self.assertRaises(subd.SubdError):
            subd.grid(CUBE, 8, 5)

    def test_lights(self):
        self.assertIs(type(lights.temperature_rgb(6500)), list)
        self.assertIs(type(lights.emission_strength("cd/m^2", 5)), tuple)
        self.assertIs(type(lights.sky_ratios(30)[0]), list)
        with self.assertRaises(ValueError):
            lights.blender_light({"kind": "point", "photometric": True, "flux": float("nan"), "color": [1, 1, 1]})

    def test_retarget(self):
        # a bone with children is never a leaf, whatever its name (the binding checks this before the name rules)
        self.assertEqual([retarget.is_leaf("LeftToe_End"), retarget.is_leaf("LeftToe_End", children=1),
                          retarget.is_leaf("LeftToe_End", 0)], [True, False, True])
        mapping = retarget.bone_map(["Hips", "Spine"], list(retarget.TARGETS["genesis9"].values()))
        self.assertEqual(list(mapping), ["source", "target", "map", "unknown", "missing"])
        self.assertIs(type(retarget.source_kind(["Hips"])), tuple)

    def test_formula(self):
        """formula takes any hashable id and hands the caller's own objects back (exporter keys are tuples)."""
        self.assertIs(type(formula.segments([[0, 0], [1, 1]], "tcb")[0]), tuple)
        with self.assertRaises(formula.FormulaError):
            formula.segments([], "tcb")
        controls = {("a", 1): {"value": 0.5, "clamped": False, "min": 0, "max": 1, "inputs": []}}
        self.assertEqual(formula.evaluate(controls, lambda s: 0), {("a", 1): 0.5})
        self.assertEqual(formula.order(controls), [("a", 1)])
        raised = KeyError("custom")

        def read(_src):
            raise raised

        bone = {"b": {"value": 0, "clamped": False, "min": 0, "max": 1,
                      "inputs": [{"op": "add", "source": {"bone": "x"}, "scalar": 1, "addend": 0}]}}
        with self.assertRaises(KeyError) as cm:
            formula.evaluate(bone, read)
        self.assertIs(cm.exception, raised)

    def test_schema(self):
        """What the Rust tests (crates/dbb-format/tests/schema*.rs) cannot see: Python types and the caller's list."""
        field = schema.RECORDS["Manifest"]["format"]
        self.assertIs(type(field), schema.Field)
        self.assertIs(schema.F, schema.Field)
        self.assertEqual((field.type, field.required, field.values), ("string", "yes", ("dazblender-exchange",)))
        made = schema.Field("integer", "figure", ("a",))
        self.assertEqual((made.type, made.required, made.values), ("integer", "figure", ("a",)))
        self.assertIs(type(schema.RECORDS["Mesh"]), dict)
        errors = ["kept"]  # the checks append to the caller's list and return nothing
        self.assertIsNone(schema.check_type("x", "integer", "p", errors, True))
        self.assertIsNone(schema.check_record({"zz": 1}, "Generator", "g", errors, True))
        self.assertEqual(errors, ["kept", "p: expected integer", "g.app: missing", "g.app_version: missing",
                                  "g.plugin_version: missing", "g.zz: unknown field"])
        self.assertFalse(schema.is_compatible(1))  # not a str
        with self.assertRaises(ValueError):
            schema.is_compatible("0.12", "x")
        self.assertIn("object.id: expected string", schema.validate_object({"id": True}, True))  # bool is no str
        manifest = dict(package.new_manifest("daz_to_blender", "a", "b", "c"), objects=())
        self.assertIn("objects: expected array<ObjectEntry>", schema.validate_manifest(manifest, True))  # nor a tuple
        self.assertTrue(schema.ID_PATTERN.match("Cube_1.a-b"))
        self.assertIsNone(schema.ID_PATTERN.match("../x"))

    def test_package(self):
        e = package.PackageError("bad", ["a", "b"])
        self.assertEqual((e.errors, str(e), package.PackageError("x").errors), (["a", "b"], "bad\n  - a\n  - b", []))
        e.errors = ["z"]  # settable; the text is made once
        self.assertEqual((e.errors, str(e)), (["z"], "bad\n  - a\n  - b"))

        class Mine(package.PackageError):
            pass

        self.assertEqual(str(Mine("m", ["q"])), "m\n  - q")
        pkg = package.Package({"objects": [{"id": "b"}, {"id": "a"}]}, {"a": 1, "b": 2})
        self.assertEqual((pkg.object_list(), pkg.objects), ([2, 1], {"a": 1, "b": 2}))
        asset = {"k": 1}
        self.assertIs(package.new_manifest("blender_to_daz", "a", "b", "c", assets=[asset])["assets"][0], asset)
        self.assertIsNone(package.resolve_image("C:/pkg", None))
        manifest, objects = synth.cube_figure_package()
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            missing = os.path.join(d, "none")
            with self.assertRaises(FileNotFoundError) as cm:
                package.read_package(missing)
            self.assertEqual(cm.exception.filename, os.path.join(missing, "manifest.json"))
            folder = os.path.join(d, "pkg")
            package.write_package(folder, manifest, list(objects.values()))  # a list of Objects as well as a dict
            pkg = package.read_package(folder)
            mesh = pkg.objects["CubeFigure"]["mesh"]
            self.assertEqual((type(pkg.objects), type(mesh["vertices"]), type(mesh["vertices"][0])), (dict, list, list))
            self.assertEqual((type(mesh["vertices"][0][0]), type(mesh["faces"][0][0])), (float, int))
            self.assertIs(type(pkg.objects["CubeFigure"]["morphs"][0]["deltas"][0][0]), int)

    def test_arrays(self):
        obj = synth.cube_figure()
        rec, data = arrays.encode(obj)
        self.assertEqual((type(rec), type(data), rec["mesh"]["vertices"]), (dict, bytes, {"offset": 0, "count": 12}))
        rec["mesh"] = dict(rec["mesh"])
        target, errors = dict(rec), []
        self.assertIs(arrays.decode(target, data, "o", errors), target)  # in place, as the old code
        self.assertEqual((type(target["mesh"]["vertices"]), errors), (list, []))

    def test_buffers(self):
        """read_package(buffers=True) (plan item 29.2): the array file's arrays as arrays.Buffer, which read as the lists
        the reader gives by default; the arrays functions give from either what the importer made from the lists."""
        manifest, objects = synth.cube_figure_package()
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            folder, again = os.path.join(d, "pkg"), os.path.join(d, "again")
            package.write_package(folder, manifest, objects)
            lists, bufs = package.read_package(folder), package.read_package(folder, buffers=True)
            # written back from Buffers, the package is the same bytes
            package.write_package(again, bufs.manifest, bufs.objects)
            for name in sorted(os.listdir(os.path.join(folder, "objects"))):
                with open(os.path.join(folder, "objects", name), "rb") as a, \
                        open(os.path.join(again, "objects", name), "rb") as b:
                    self.assertEqual(a.read(), b.read(), name)
            one = package.read_object(folder, "CubeFigure", buffers=True)
        rec, plain = bufs.objects["CubeFigure"], lists.objects["CubeFigure"]
        self.assertEqual(one, rec)
        m, pm = rec["mesh"], plain["mesh"]
        uv, puv = m["uv_sets"][0], pm["uv_sets"][0]
        skin = next(iter(rec["skin"]["weights"]))
        pairs = [(m["vertices"], pm["vertices"]), (m["faces"], pm["faces"]),
                 (m["face_group_indices"], pm["face_group_indices"]), (m["face_materials"], pm["face_materials"]),
                 (uv["coords"], puv["coords"]), (uv["face_indices"], puv["face_indices"]),
                 (rec["skin"]["weights"][skin], plain["skin"]["weights"][skin]),
                 (rec["morphs"][0]["deltas"], plain["morphs"][0]["deltas"])]
        for buf, want in pairs:
            self.assertIs(type(buf), arrays.Buffer)
            self.assertEqual((len(buf), buf, list(buf), buf[0], buf[-1], buf[1:3]),
                             (len(want), want, want, want[0], want[-1], want[1:3]))
            self.assertFalse(buf != want)
            made = buf.tolist()
            self.assertEqual(made, want)
            self.assertIsNot(made, buf.tolist())
        self.assertEqual((m["vertex_count"], m["face_groups"]), (pm["vertex_count"], pm["face_groups"]))
        self.assertIs(copy.deepcopy(rec)["mesh"]["vertices"], m["vertices"])  # read-only, so shared
        self.assertEqual(schema.validate_object(rec, True), [])
        with self.assertRaises(TypeError):
            m["vertices"][0] = [0.0, 0.0, 0.0]

        s = axes.DAZ_TO_BLENDER_SCALE
        flat = axes.points_to_blender_flat(pm["vertices"])
        corners = [k for f in pm["faces"] for k in f]
        starts = [sum(len(f) for f in pm["faces"][:j]) for j in range(len(pm["faces"]))]
        uvs = [x for k in (k for f in puv["face_indices"] for k in f) for x in puv["coords"][k]]
        basis = array.array("d", flat)
        co = list(flat)  # importer.key_coordinates before plan item 29.2, without numpy
        for i, dx, dy, dz in plain["morphs"][0]["deltas"]:
            co[3 * i], co[3 * i + 1], co[3 * i + 2] = (basis[3 * i] + dx * s, basis[3 * i + 1] + -(dz * s),
                                                      basis[3 * i + 2] + dy * s)
        for src, p in ((m, rec), (pm, plain)):  # a Buffer or the lists: the same buffers
            out = arrays.blender_points(src["vertices"])
            self.assertEqual((out.typecode, out.tobytes()), ("f", array.array("f", flat).tobytes()))
            self.assertEqual(arrays.blender_points(src["vertices"], double=True).tobytes(), basis.tobytes())
            vertex_index, loop_start = arrays.loops(src["faces"])
            self.assertEqual((vertex_index.typecode, list(vertex_index), loop_start.typecode, list(loop_start)),
                             ("I", corners, "I", starts))
            uv_out = arrays.uv_loops(src["uv_sets"][0]["coords"], src["uv_sets"][0]["face_indices"])
            self.assertEqual(uv_out.tobytes(), array.array("f", uvs).tobytes())
            self.assertEqual(arrays.face_values(src["face_group_indices"], "i"), array.array("i", pm["face_group_indices"]))
            self.assertEqual(arrays.face_values(src["face_materials"], "I"), array.array("I", pm["face_materials"]))
            for b in (basis, list(basis)):
                key = arrays.key_coordinates(b, p["morphs"][0]["deltas"])
                self.assertEqual((key.typecode, key.tobytes()), ("f", array.array("f", co).tobytes()))
        # the importer hands topology_fingerprint the mesh's faces as a Buffer (plan item 29.3)
        self.assertEqual(dson.topology_fingerprint(m["vertex_count"], m["faces"]),
                         dson.topology_fingerprint(pm["vertex_count"], pm["faces"]))
        with self.assertRaises(ValueError):
            arrays.face_values([1], "q")
        with self.assertRaises(OverflowError):
            arrays.face_values([2 ** 31], "i")
        with self.assertRaisesRegex(IndexError, "index 9 is out of bounds for axis 0 with size 2"):
            arrays.key_coordinates([0.0] * 6, [[9, 1.0, 0.0, 0.0]])
        with self.assertRaises(IndexError):
            arrays.uv_loops([[0.0, 0.0]], [[0, 1]])

    def test_hd(self):
        data = hd.pack([1.0] * 6)
        self.assertIs(type(data), bytes)
        self.assertEqual(hd.unpack(data, 2).typecode, "f")
        out = hd.to_blender([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], [1, 0])
        self.assertEqual((out.typecode, list(out)), ("f", list(array.array("f", [0.04, -0.06, 0.05, 0.01, -0.03, 0.02]))))
        with self.assertRaises(IndexError):
            hd.to_blender([1.0, 2.0, 3.0], [5])
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            with self.assertRaises(FileNotFoundError) as cm:
                hd.read(d, {"hd": {"file": "hd/x.bin", "vertex_count": 2}})
            self.assertEqual(os.path.normcase(cm.exception.filename), os.path.normcase(os.path.join(d, "hd", "x.bin")))

    def test_pointcache(self):
        self.assertEqual((pointcache.MAGIC, pointcache.VERSION), (b"POINTCACHE2\x00", 1))
        data = pointcache.pack([0.0] * 3, 1, 1, 2)
        self.assertEqual(pointcache.read_header(data), (1, 1, 2.0, 1.0))
        self.assertEqual(pointcache.unpack(data, 1, 1).typecode, "f")
        self.assertEqual(pointcache.from_daz([1.0, 2.0, 3.0]).typecode, "f")
        self.assertEqual(pointcache.to_daz([1.0, 2.0, 3.0]), [100.0, 300.0, -200.0])
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            with self.assertRaises(FileNotFoundError) as cm:
                pointcache.read(d, {"cache": {"file": "cache/x.pc2", "vertex_count": 1, "frame_count": 1}})
            self.assertEqual(os.path.normcase(cm.exception.filename),
                             os.path.normcase(os.path.join(d, "cache", "x.pc2")))


    def test_pose(self):
        self.assertIs(type(pose.IDENTITY[0]), tuple)
        fig = synth.cube_figure()
        world = pose.world_matrices(fig["skeleton"], fig["pose"])
        self.assertEqual(list(world), [b["name"] for b in fig["skeleton"]])
        self.assertEqual((type(world["upper"]), type(world["upper"][0])), (list, list))
        # an object_matrix of None is the identity (the Python module failed on it; nothing passed it)
        self.assertEqual(pose.world_matrices(fig["skeleton"], fig["pose"], None), world)
        got = pose.channels_from_world(fig["skeleton"], world)
        self.assertEqual(list(got["upper"]), ["rotation", "translation", "scale", "general_scale"])
        self.assertEqual(got["upper"]["general_scale"], 1.0)
        self.assertIs(type(pose.translation((1, 2, 3))[0][3]), int)
        self.assertIs(type(pose.mat_inverse(pose.IDENTITY)[0][0]), float)
        with self.assertRaisesRegex(ValueError, "singular"):
            pose.mat_inverse([[0] * 4] * 4)
        # `values` is read with values[cid]: its own exception comes through
        fig = synth.cube_figure(sliders=True)
        with self.assertRaises(KeyError):
            pose.current_centers(fig["skeleton"], fig["driven_pivots"], {})

    def test_camera(self):
        manifest, objects = synth.cube_figure_package()
        manifest, objects = synth.add_cube_cameras(manifest, objects)
        cam = manifest["cameras"][0]
        self.assertIs(type(camera.frame_values(cam)), tuple)
        settings = camera.blender_settings(cam)
        m = camera.blender_matrix(cam["world_matrix"])
        self.assertEqual((type(settings), type(m), type(m[0])), (dict, list, list))
        rec, problems = camera.daz_camera(settings, m, cam["render_size"])
        self.assertEqual((type(rec), problems), (dict, []))
        self.assertEqual((type(camera.fitted(settings, (800, 450))), type(camera.daz_matrix(m))), (tuple, tuple))
        self.assertIs(type(camera.project(cam, (0.0, 10.0, 0.0))), tuple)
        eye = [r[3] for r in cam["world_matrix"][:3]]
        self.assertIsNone(camera.project(cam, [2 * eye[0], 2 * eye[1] - 10.0, 2 * eye[2]]))  # behind the camera

    def test_sliders(self):
        fig = synth.cube_figure(sliders=True)
        before = copy.deepcopy(fig["pose"])
        got, changed = sliders.own_pose(fig["pose"], fig, {"CubeFigure:Smile": 0.5})
        self.assertEqual((type(got), type(changed)), (list, int))
        self.assertIsNot(got[0], fig["pose"][0])
        self.assertEqual(fig["pose"], before)  # new dicts: the pose given is left as it was
        off = sliders.channel_offsets(fig["offset_channels"], synth.cube_slider_values())
        self.assertIs(type(off[("upper", "rotation")]), list)
        with self.assertRaises(KeyError):  # `values` is read with values[cid]
            sliders.channel_offsets(fig["offset_channels"], {})
        bones = [{"name": "a", "parent": None, "inherits_scale": True}]
        self.assertEqual(sliders.scale_helpers(bones, [{"bone": "a", "control": "s"}]), {"a": (["s"], [])})
        self.assertEqual(sliders.scale_values({"controls": [], "scale_channels": []}), {})
        self.assertIs(type(sliders.own_scale({"scale": [1, 1, 1], "general_scale": 1.0}, (2.0, 1.0))["scale"]), list)

    def test_dson(self):
        g9 = "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9-1"
        self.assertEqual(dson.compute_deltas([(0, 0, 0)], [(0, 1, 0)]), [[0, 0, 1, 0]])
        self.assertIs(type(dson.compute_deltas([(0, 0, 0)], [(0, 1, 0)])[0]), list)
        with self.assertRaises(dson.MorphMismatch):
            dson.compute_deltas([], [(0, 1, 0)])
        # a None given is not the default: the Python module told them apart
        with self.assertRaisesRegex(dson.DsonError, "folder name None"):
            dson.morph_asset_location("C:/c", g9, "Ok", author=None)
        for call in (lambda: dson.uber_channels(specular=None), lambda: dson.compute_deltas([], [], threshold=None)):
            with self.assertRaises(TypeError):
                call()
        self.assertEqual(dson.uber_channels(base_color=(1, 0, 0, 1))["diffuse"]["value"], [1.0, 0.0, 0.0])
        self.assertIs(type(dson.split_faces([[0, 1, 2]])), tuple)
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            path = pathlib.Path(d) / "sub" / "x.duf"
            dson.write_dson(path, {"a": [1, 2.5, "é"]}, compress=1)  # a path object; any true value compresses
            self.assertEqual(path.read_bytes()[:2], b"\x1f\x8b")
            self.assertEqual(dson.read_dson(path), {"a": [1, 2.5, "é"]})
            with self.assertRaises(FileNotFoundError):
                dson.read_dson(os.path.join(d, "missing.duf"))
            path.write_bytes(b'{"a": 1,}')
            with self.assertRaises(ValueError):
                dson.read_dson(path)

    def test_arkit(self):
        controls = [{"id": "Genesis9:facs_bs_JawOpen", "min": 0.0, "max": 1.0, "clamped": True, "slider": True}]
        self.assertEqual(arkit.layer(controls, "Genesis9")["names"], ["jawOpen"])
        saved = arkit.GENESIS9
        try:  # layer's default table is the module's GENESIS9 when it is called
            arkit.GENESIS9 = {"jawOpen": ("facs_bs_Other", 1.0)}
            self.assertEqual(arkit.layer(controls, "Genesis9")["names"], [])
        finally:
            arkit.GENESIS9 = saved
        with self.assertRaisesRegex(AttributeError, "'list' object has no attribute 'get'"):
            arkit.layer([["jawOpen"]], "Genesis9")
        jaw = {"id": "J", "min": 0, "max": 1, "clamped": True, "terms": [["jawOpen", 1.0]]}
        self.assertIs(type(arkit.own_value(0.5, jaw, {"jawOpen": 1.0})), int)
        self.assertIs(arkit.own_value(0.5, dict(jaw, max=True), {"jawOpen": 1.0}), True)  # the bound that wins, as given
        self.assertIs(arkit.own_values({"J": 0.5}, [dict(jaw, max=True)], {"jawOpen": 1.0})["J"], True)
        with self.assertRaisesRegex(TypeError, "can't multiply sequence"):
            arkit.own_value(0.0, dict(jaw, terms=[["jawOpen", "1"]]), {})

    def test_facecap(self):
        values, head = synth.capture_curves(3)
        cap = facecap.read_capture(synth.llf_csv(values, head)[0])
        swapped = facecap.swap_sides(cap)
        self.assertIs(swapped["names"]["eyeBlinkRight"], cap["names"]["eyeBlinkLeft"])  # the same lists, moved
        self.assertEqual((swapped["times"], swapped["format"]), (cap["times"], cap["format"]))
        self.assertIn("eyeBlinkLeft", cap["names"])  # the capture given is left as it was
        cal = facecap.calibrate(cap, 1)
        self.assertEqual(set(cal["names"]), set(cap["names"]))
        with self.assertRaisesRegex(ValueError, "neutral row 4 is not in the file"):
            facecap.calibrate(cap, 3)
        with self.assertRaises(csv.Error):  # read with Python's csv module's rules: its error
            facecap.read_capture("Timecode,BlendShapeCount,EyeBlinkLeft\n" + "x" * 131073 + "\n")
        with self.assertRaisesRegex(TypeError, "must be real number, not str"):
            facecap.rotation([0.0, 1.0, 0.0], "1")
        with self.assertRaisesRegex(TypeError, "bad operand type for unary -: 'str'"):
            facecap.llf_rotation("1", 0.0, 0.0)
        self.assertIs(type(facecap.llf_rotation(0, 0, 0)), list)

    def test_ifacialmocap(self):
        values, head = synth.capture_curves(2)
        data, sent = synth.ifacialmocap_frame(values, 0, head)
        self.assertIs(type(data), bytes)
        self.assertEqual(ifacialmocap.parse_frame(data)["names"], sent)  # bytes, as a socket gives them
        self.assertEqual(ifacialmocap.parse_frame(bytearray(b"jawOpen&40"))["names"], {"jawOpen": 0.4})
        empty = ifacialmocap.parse_frame(b"\xff\xfe|||")  # not UTF-8: replaced, not refused
        self.assertEqual((empty["names"], empty["head"]), ({}, None))

    def test_animation(self):
        manifest, objects = synth.cube_figure_package(sliders=True, graft=True, animated=True)
        fig, cap = objects["CubeFigure"], objects["CubeCap"]
        chains = {"CubeFigure": [fig], "CubeCap": [cap, fig]}
        count = manifest["timeline"]["frame_count"]
        keys = animation.figure_keys([fig, cap], chains, count)
        self.assertIs(type(keys["driven"]), set)
        self.assertIn(("tip", "rotation", "x"), keys["driven"])
        self.assertIs(type(keys["bones"][("upper", "rotation")]), list)

        class Missing(dict):
            def __getitem__(self, k):
                raise LookupError(f"no chain {k}")

        with self.assertRaisesRegex(LookupError, "no chain CubeFigure"):  # `chains` is read with chains[id]
            animation.figure_keys([fig, cap], Missing(), count)
        self.assertEqual(animation.varies([]), False)
        self.assertEqual(animation.same([[1, 2]], [(1.0, 2.0)]), True)
        with self.assertRaises(TypeError):  # a str is no sequence of numbers here
            animation.same("ab", "ab")

    def test_material(self):
        M = material
        # the channel classes: built as the Python ones were, equal by type and fields, unhashable
        v = M.Value([1, "0.5", True])
        self.assertEqual(v.v, (1.0, 0.5, 1.0))
        self.assertIs(type(M.Value(2).v), float)
        t = M.Texture("C:/t/a.png", 1)
        self.assertIs(t.data, True)
        p = M.Product((t, v))
        self.assertIs(type(p.factors), list)
        self.assertEqual(M.Sum("ab").terms, ["a", "b"])
        self.assertEqual(M.Mix(t, v, v), M.Mix(M.Texture("C:/t/a.png", True), M.Value((1, 0.5, 1)), v))
        self.assertNotEqual(M.Value(0.5), 0.5)
        self.assertNotEqual(M.OneMinus(t), M.Mono(t, "max"))
        self.assertNotEqual(M.Mono(t, "max"), M.Mono(t, "average"))
        with self.assertRaisesRegex(TypeError, "unhashable type"):  # 'dbb_format.material.Value' (was 'Value')
            hash(v)
        self.assertEqual(type(v).__name__, "Value")
        self.assertEqual(repr(p), "Product([Texture('C:/t/a.png', data=True), Value((1.0, 0.5, 1.0))])")
        self.assertEqual(repr(M.Mono(t, "max")), "Mono(Texture('C:/t/a.png', data=True), 'max')")
        q = M.Quotient(M.Mix(p, M.OneMinus(t), M.Sum([v])), M.Mono(t, "max"))
        self.assertEqual(copy.deepcopy(q), q)
        self.assertEqual(pickle.loads(pickle.dumps(q)), q)
        self.assertEqual(M.Value.__module__, "dbb_format.material")
        t.path = "C:/t/b.png"
        self.assertEqual(t, M.Texture("C:/t/b.png", True))
        # trees go to the crate and back: images and anything that is no channel come back as the same objects
        marker = object()
        tex = M.Texture(marker, False)
        self.assertIs(M.textures(M.Mix(tex, M.Value(1.0), M.OneMinus(tex)))[1].path, marker)
        self.assertIs(M._times(M.Value(1.0), marker), marker)
        self.assertEqual((M.constant(marker), M.nominal(marker)), (None, 0.0))
        self.assertIs(type(M._mono(M.Value((0.2, 0.4)), "max")), M.Value)
        with self.assertRaisesRegex(TypeError, "Mono.mode must be a str"):
            M.constant(M.Mono(M.Value(0.5), 3))
        deep = M.Value(0.5)
        for _ in range(500):
            deep = M.OneMinus(deep)
        with self.assertRaises(RecursionError):
            M.constant(deep)
        self.assertIs(type(M.interior_reflectance([[0.0] * 3, [1.0] * 3])), tuple)
        self.assertEqual(M.describe({"family": 1, "surface": None}), "1/None")
        # recipe: the old dict, resolve called with each true image, what it gives kept (a false answer: no map)
        img = object()
        seen = []

        def resolve(path):
            seen.append(path)
            return img if path == "a.png" else ""

        rec = {"shader": "Iray Uber", "properties": {
            "Base Color": {"value": [1, 1, 1], "image": "a.png"}, "Normal Map": {"value": 1.0, "image": "n.png"},
            "Emission Color": {"value": [1, 1, 1], "image": None}, "Luminance Units": {"value": "W", "image": None}}}
        r = M.recipe(rec, resolve)
        self.assertEqual(list(r), ["family", "surface", "inputs", "specular", "normal", "bump", "uv", "thin_glass",
                                   "thin_walled", "hair", "warnings", "transparent", "emission_per_area"])
        self.assertEqual(seen, ["a.png", "n.png"])
        self.assertIs(r["inputs"]["Base Color"].path, img)
        self.assertIsNone(r["normal"])
        self.assertEqual(r["uv"], {"set": None, "tiles": (1.0, 1.0), "offset": (0.0, 0.0)})
        self.assertIs(type(r["uv"]["tiles"]), tuple)
        self.assertNotIn("emission_per_area", M.recipe({"shader": "Iray Uber"}))
        self.assertEqual(M.recipe(rec)["inputs"]["Base Color"], M.Texture("a.png", False))  # default: the path itself

        class Gone(LookupError):
            pass

        def boom(path):
            raise Gone(path)

        with self.assertRaises(Gone):  # resolve's own error comes out
            M.recipe(rec, boom)
        with self.assertRaisesRegex(TypeError, "string indices must be integers"):
            M.recipe({"shader": "PBRSkin", "properties": {"Diffuse Enable": "on"}})

    def test_mailbox(self):
        # what the Python layer adds to crates/dbb-format/tests/mailbox.rs: the arguments as the Python module took
        # them, its errors (link.py catches OSError and MailboxError), and wait's Python clock and sleep
        M = mailbox
        blender = {"app": "Blender", "app_version": "5.3.0", "plugin_version": "0.0.0-test"}
        root = tempfile.mkdtemp(prefix="dbb-core-mailbox-")
        self.addCleanup(shutil.rmtree, root, True)
        self.assertEqual(M.default_root({"DBB_MAILBOX": root}), root.replace("\\", "/"))  # the plugin's form
        self.assertEqual(M.default_root({}), M.default_root({"DBB_MAILBOX": ""}))
        self.assertEqual(M.INBOXES, {"blender": "to-blender", "daz": "to-daz"})
        with self.assertRaisesRegex(ValueError, r"app must be one of \('blender', 'daz'\), not 'maya'"):
            M.inbox_path(root, "maya")
        with self.assertRaisesRegex(TypeError, r"unsupported operand type\(s\) for \+: 'int' and 'str'"):
            M.request_path(root, "daz", 5)
        with self.assertRaisesRegex(AttributeError, "'int' object has no attribute 'endswith'"):
            M.marker_path(5)
        with self.assertRaisesRegex(TypeError, "'str' object cannot be interpreted as an integer"):
            M.utc("1")
        self.assertEqual(M.utc(1796476530), "2026-12-05T13:15:30.000Z")

        req = M.send_request(root, "daz", root, blender, [("subdivision", False)])
        self.assertIn("-blender-", req["id"])
        self.assertEqual(req["options"], {"subdivision": False})
        self.assertEqual(req["manifest"], root.replace("\\", "/") + "/manifest.json")
        path = M.pending(root, "daz")[0]
        self.assertIs(type(path), str)
        self.assertIs(M.claim(path), path)  # the same object back
        self.assertIsNone(M.claim(path))
        self.assertEqual(M.read_claimed(path), req)
        reply = M.write_reply(root, req["id"], blender, 0, 5, [1, "w"], "1.5")
        self.assertEqual((reply["ok"], reply["message"], reply["warnings"], reply["seconds"]),
                         (False, "5", ["1", "w"], 1.5))
        M.finish(path)

        presence = M.write_presence(root, "blender", blender)
        self.assertEqual(presence["pid"], os.getpid())
        self.assertEqual(presence["actions"], ["import_package"])
        self.assertEqual([p["pid"] for p in M.listeners(root, "blender")], [os.getpid()])
        self.assertTrue(M.remove_presence(root, "blender"))
        afile = os.path.join(root, "a file")
        with open(afile, "w"):
            pass
        with self.assertRaises(OSError):  # link.py's refresh_presence catches OSError
            M.write_presence(afile, "blender", blender)
        with self.assertRaisesRegex(M.MailboxError, "refusing to write an invalid MailboxPresence"):
            M.write_presence(root, "blender", {"app": 1})
        gone = os.path.join(root, "gone.json")
        with self.assertRaisesRegex(M.MailboxError, r"^cannot read .*gone\.json: \[Errno 2\] "):
            M.read_message(gone, "MailboxReply")

        # wait: the default clock and sleep are real (a short wait), a given sleep gets the poll object itself,
        # and errors from either come out as they were raised
        req = M.send_request(root, "blender", root, blender)
        self.assertEqual(M.wait(root, "blender", req["id"], claim_timeout=0.05, poll=0.01), ("withdrawn", None))
        req = M.send_request(root, "blender", root, blender)
        poll, seen, t = 0.25, [], [0.0]

        def sleep(s):
            seen.append(s)
            t[0] += s

        self.assertEqual(M.wait(root, "blender", req["id"], claim_timeout=1, poll=poll, clock=lambda: t[0],
                                sleep=sleep), ("withdrawn", None))
        self.assertIs(seen[0], poll)

        class Stop(Exception):
            pass

        def stop():
            raise Stop

        req = M.send_request(root, "blender", root, blender)
        with self.assertRaises(Stop):
            M.wait(root, "blender", req["id"], clock=stop)
        with self.assertRaises(Stop):
            M.wait(root, "blender", req["id"], clock=lambda: 0.0, sleep=lambda s: stop())
        with self.assertRaisesRegex(ValueError, "sleep length must be non-negative"):
            M.wait(root, "blender", req["id"], poll=-1)


if __name__ == "__main__":
    unittest.main()
