# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Objects made in Blender as props in Daz Studio (spec/FORMAT.md "Props", plan item 101).

Each selected mesh becomes a prop: as the viewport shows it (modifiers applied), where it is, turned as it is, with its
origin as the point Daz turns it about, on the selected mesh that is its parent. Its scale goes into its vertices, so
that a mirrored or skewed one looks the same in Daz. A prop and what hangs from it are one scene file. Each says which
object it is (sent.owner): one that Daz has already, once, gives its place to the new one.
"""

import os
import time

import bpy
import numpy as np
from mathutils import Matrix

from . import clothing, collide, exporter, sent, uber
from .dbb_format import axes, dson, package, schema

SENT, SAVED = sent.PROP, sent.PROP_SAVED


class PropError(Exception):
    pass


def sent_before(objects):
    """Those that went to Daz as props already."""
    return [o for o in objects if o.get(SENT) == o.name]


def last_saved(objects):
    """Whether `objects` were saved in the content library as well the last time, None when that is no answer for the
    next: one of them never went as a prop or was something else since, or not all went the same way."""
    choices = {bool(o[SAVED]) if SAVED in o else None for o in objects}
    return choices.pop() if len(choices) == 1 and sent_before(objects) == list(objects) else None


def can_go(obj):
    """Whether `obj` is a mesh made in Blender."""
    return obj.type == "MESH" and not exporter.from_daz(obj)


def _place(ev):
    """Where the evaluated object is, without its scale: a turn and a position in the world (4x4, Blender's space)."""
    m = np.array(ev.matrix_world, dtype=np.float64)
    u, _, vt = np.linalg.svd(m[:3, :3])
    turn = u @ vt  # the closest to the matrix; a negative scale is still in it
    signs = np.where(np.array(ev.scale) < 0.0, -1.0, 1.0)
    if np.linalg.det(turn) * signs.prod() < 0.0:  # mirrored by something else, its parent's scale for one
        signs[0] = -signs[0]
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = turn * signs, m[:3, 3]
    return out


def _unplace(place):
    """The inverse of a turn and a position."""
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = place[:3, :3].T, -place[:3, :3].T @ place[:3, 3]
    return out


def _makes_instances(ev):
    """Whether its geometry nodes leave instances that are not real geometry (the mesh does not have them)."""
    geometry = ev.evaluated_geometry()  # the points are gone with it
    points = geometry.instances_pointcloud()
    return points is not None and len(points.points) > 0


def _trees(meshes, warnings):
    """[[(object, index of its parent in the same list or None)]]: a list for each mesh without a parent among them, the
    parents before their children."""
    chosen = set(meshes)

    def holder(obj):
        up = obj.parent
        while up is not None and up not in chosen:
            up = up.parent
        return up
    under = {}
    for obj in meshes:
        up = holder(obj)
        under.setdefault(up, []).append(obj)
        if up is None and obj.parent is not None:
            warnings.append(f"{obj.name}: {obj.parent.name}, its parent, is not sent; in Daz it stands where it is, "
                            "on its own")
    out = []
    for root in under.get(None, []):
        tree = [(root, None)]
        for at, (obj, _up) in enumerate(tree):  # grows as it goes
            tree += [(child, at) for child in under.get(obj, [])]
        out.append(tree)
    return out


def plan_props(context, objects, content_dir, package_dir, save_asset=False, author=dson.DEFAULT_AUTHOR):
    """Check everything and build what would be written: ([(path, dson dict or bytes)], manifest, warnings). With
    `save_asset` each tree of props is also a file in Props/<author> of `content_dir`, which is not used without it."""
    warnings, meshes = [], []
    for obj in objects:
        if can_go(obj):
            meshes.append(obj)
        elif obj.type != "MESH":
            warnings.append(f"{obj.name} is not a mesh: not sent")
        else:
            warnings.append(f"{obj.name} came from Daz: not sent")
    if not meshes:
        raise PropError("select the meshes made in Blender to send to Daz as props")
    if save_asset:
        content_dir, package_dir = exporter.check_folders(content_dir, package_dir)
    elif not package_dir:
        raise PropError("Choose a package folder")
    else:
        content_dir, package_dir = "", os.path.abspath(package_dir)
    stamp, taken, stored, files, assets = time.strftime("%Y%m%d-%H%M%S"), set(), set(), {}, []

    def free(text):
        base = name = exporter.safe_name(text)
        n = 2
        while name.casefold() in taken:  # "A.b" and "A b"; on Windows, files "crate" and "Crate"
            name, n = f"{base}_{n}", n + 1
        taken.add(name.casefold())
        return name
    for tree in _trees(meshes, warnings):
        names = [free(obj.name) for obj, _up in tree]
        pictures = uber.Pictures(os.path.join(content_dir, "Runtime", "Textures", author, names[0]) if save_asset else
                                 os.path.join(package_dir, "props", "textures"))
        places, records = [], []
        for (obj, up), name in zip(tree, names):
            with collide.off(obj):
                ev = obj.evaluated_get(context.evaluated_depsgraph_get())
                place = _place(ev)
                left = _unplace(place) @ np.array(ev.matrix_world, dtype=np.float64)
                left[:3, 3] = 0.0
                mesh, materials = clothing.mesh_as_shown(ev, Matrix(left.tolist()), warnings, pictures)
                if _makes_instances(ev):
                    warnings.append(f"{obj.name}: the instances its geometry nodes make are not sent; add a Realize "
                                    "Instances node to send them")
            in_parent = place if up is None else _unplace(places[up]) @ place
            places.append(place)
            records.append({"name": name, "label": obj.name, "mesh": mesh, "materials": materials, "parent": up,
                            "matrix": axes.matrix_to_daz(in_parent.tolist())[:3]})
        # a new name each time: Daz keeps what it loaded from a path
        path = os.path.join(package_dir, "props", f"{names[0]}-{stamp}.duf")
        try:
            data = dson.props_duf(dson.file_url(path), records, author=author)
        except dson.DsonError as e:
            raise PropError(f"{tree[0][0].name}: {e}") from None
        files.update(pictures.files)
        files[path] = data
        saved = None
        if save_asset:
            owner = sent.owner(tree[0][0])

            def in_library(n):
                return os.path.join(content_dir, "Props", author, n + ".duf")

            def whose(n):  # one that goes along may have taken a name that is not there yet
                return "taken" if os.path.normcase(in_library(n)) in stored else exporter.whose_files([in_library(n)], owner)
            saved = in_library(exporter.library_name(names[0], whose, tree[0][0].name, warnings))
            stored.add(os.path.normcase(saved))
            info = {**data["asset_info"], "id": dson.content_asset_id(content_dir, saved)}
            files[saved] = exporter.signed({**data, "asset_info": info}, owner)
            saved = saved.replace("\\", "/")
        assets += [{"type": "prop", "path": path.replace("\\", "/"), "content_dir": content_dir.replace("\\", "/"),
                    "name": name, "target_geometry_url": None, "target_label": obj.name, "value": None,
                    "saved_path": saved, "owner": sent.owner(obj)} for (obj, _up), name in zip(tree, names)]
    manifest = package.new_manifest("blender_to_daz", "Blender", bpy.app.version_string, exporter.PLUGIN_VERSION,
                                    assets=assets)
    errors = schema.validate_manifest(manifest)
    if errors:
        raise PropError("; ".join(errors[:3]))
    return list(files.items()), manifest, warnings


def note_sent(objects, saved=None):
    """Remember that they went, for the next time. `saved`: the user's choice whether they are saved in the content library
    as well (None: nobody was asked, one made before stays)."""
    for obj in objects:
        if can_go(obj) and obj.library is None:
            if saved is not None:
                obj[SAVED] = saved
            elif obj.get(SENT) != obj.name:  # a copy has the one of its original
                obj.pop(SAVED, None)
            obj[SENT] = obj.name
            obj.pop(sent.CLOTHING, None)  # not the way it went the last time any more
            sent.keep(obj, SENT, SAVED, sent.CLOTHING)


def export_props(context, objects, content_dir, package_dir, save_asset=False, **options):
    """Write the props and the package. Returns a report dict."""
    with exporter.edits_in_mesh(context):
        files, manifest, warnings = plan_props(context, objects, content_dir, package_dir, save_asset, **options)
    exporter.write_export(files, manifest, package_dir)
    note_sent(objects, save_asset)
    return {"package": os.path.abspath(package_dir), "assets": manifest["assets"], "warnings": warnings}
