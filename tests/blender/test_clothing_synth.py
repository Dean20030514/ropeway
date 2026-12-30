# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Blender-made clothing on the generated cube figure (spec/FORMAT.md "Clothing"): the mesh as the viewport shows it
becomes a static prop .duf in the figure's rest space, with its UVs, materials and Principled values; posed figures,
meshes from Daz and objects that are not figures are refused. Pictures without a file of their own as they are now
(packed, generated, painted and not saved; plan item 99) go along as new files.

Run: cargo xtask blender-run --version all tests/blender/test_clothing_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import math
import os
import sys
import tempfile

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import max_error, to_daz  # noqa: E402
from dbb_format import axes, dson, package, png  # noqa: E402

TOL_CM = 1e-4
SEGMENTS = 8


def fresh(pkg_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    clothing = importlib.import_module(_ext.MODULE + ".clothing")
    report = importer.import_package(pkg_dir, bpy.context)
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    return clothing, mesh, arm


def principled(name, **values):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for key, v in values.items():
        bsdf.inputs[key].default_value = v
    return mat, bsdf


def image_node(mat, path, generated=False):
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.new("generated", 4, 4) if generated else bpy.data.images.load(path)
    return tex


def make_skirt(tmp):
    """A tube of SEGMENTS quads with an 8-cornered top (a fan in Daz), a UV seam, a Mirror modifier and four
    material slots (Fabric, Trim, empty, Fabric again)."""
    verts, faces = [], []
    for ring, (z, r) in enumerate(((0.012, 0.004), (0.004, 0.006))):
        for s in range(SEGMENTS):
            a = 2 * math.pi * s / SEGMENTS
            verts.append((0.003 + r * math.cos(a), r * math.sin(a), z))
    for s in range(SEGMENTS):
        s1 = (s + 1) % SEGMENTS
        faces.append((s, SEGMENTS + s, SEGMENTS + s1, s1))
    faces.append(tuple(reversed(range(SEGMENTS))))  # the 8-cornered top
    me = bpy.data.meshes.new("Skirt")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="Skirt UVs")
    for poly in me.polygons:
        for li in poly.loop_indices:
            v = me.loops[li].vertex_index
            if poly.index < SEGMENTS:
                s = v % SEGMENTS
                if poly.index == SEGMENTS - 1 and s == 0:
                    s = SEGMENTS  # the seam: the last column ends at u = 1
                uv.uv[li].vector = (s / SEGMENTS, 1.0 - v // SEGMENTS)
            else:
                uv.uv[li].vector = (0.5 + verts[v][0] * 50, 0.5 + verts[v][1] * 50)
    obj = bpy.data.objects.new("Skirt", me)
    bpy.context.scene.collection.objects.link(obj)

    fabric, _ = principled("Fabric", **{"Base Color": (0.1, 0.2, 0.6, 1.0), "Roughness": 0.7, "Metallic": 0.0,
                                        "Specular IOR Level": 0.4})
    trim, bsdf = principled("Trim", **{"Roughness": 0.3, "Metallic": 0.2, "Alpha": 0.9})
    tex_path = os.path.join(tmp, "trim col.png")
    png.write_gray16(tex_path, 2, 2, [0, 30000, 60000, 65535])
    links = trim.node_tree.links
    links.new(image_node(trim, tex_path).outputs["Color"], bsdf.inputs["Base Color"])
    nmap = trim.node_tree.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.5
    links.new(image_node(trim, tex_path).outputs["Color"], nmap.inputs["Color"])
    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    links.new(image_node(trim, "", generated=True).outputs["Color"], bsdf.inputs["Metallic"])
    for mat in (fabric, trim, None, fabric):
        obj.data.materials.append(mat)
    obj.data.polygons.foreach_set("material_index", [0, 1, 2, 3, 0, 1, 2, 3, 1])
    mirror = obj.modifiers.new("Mirror", "MIRROR")
    mirror.use_axis = (False, True, False)
    mirror.use_mirror_merge = False
    obj.location = (0.002, -0.001, 0.003)
    obj.rotation_euler = (0.0, 0.0, math.radians(20.0))
    return obj


def evaluated(obj, fig_mesh):
    """(Daz points relative to the figure, faces, (face, vertex) -> uv, face material slot, world normals)."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        to_fig = fig_mesh.evaluated_get(dg).matrix_world.inverted() @ ev.matrix_world
        pts = [axes.point_to_daz(tuple(to_fig @ v.co)) for v in me.vertices]
        faces = [list(p.vertices) for p in me.polygons]
        uv = {}
        for p in me.polygons:
            for li in p.loop_indices:
                uv[(p.index, me.loops[li].vertex_index)] = tuple(me.uv_layers.active.uv[li].vector)
        mats = [p.material_index for p in me.polygons]
        normals = [axes.vector_to_daz(tuple((to_fig.to_3x3() @ p.normal))) for p in me.polygons]
    finally:
        ev.to_mesh_clear()
    return pts, faces, uv, mats, normals


def polygon_uvs(duf):
    """(polygon, vertex) -> uv of the .duf's UV set, defaults and overrides."""
    (uvset,) = duf["uv_set_library"]
    values = uvset["uvs"]["values"]
    over = {(p, v): u for p, v, u in uvset["polygon_vertex_indices"]}
    out = {}
    for pi, poly in enumerate(duf["geometry_library"][0]["polylist"]["values"]):
        for v in poly[2:]:
            out[(pi, v)] = tuple(values[over.get((pi, v), v)])
    return out


def source_faces(faces):
    return dson.split_faces(faces)[1]


def refused(clothing, obj, figure, content, pkg, **kw):
    try:
        clothing.export_clothing(bpy.context, obj, figure, content, pkg, **kw)
    except Exception as e:  # the extension's own exception classes
        return str(e), os.path.exists(pkg)
    return None, True


def pictures(tmp, checks, info, clothing, arm):
    """Each case is a quad with a material of its own, whose Base Color a picture gives."""
    folder = os.path.join(tmp, "pictures")
    os.makedirs(folder)
    content = os.path.join(tmp, "content-pictures")
    os.makedirs(content)

    def on_disk(name, value):
        path = os.path.join(folder, name)
        img = bpy.data.images.new(name, 4, 4)
        img.pixels = [value, value, value, 1.0] * 16
        img.file_format = "JPEG" if name.endswith("jpg") else "PNG"
        img.save(filepath=path)
        bpy.data.images.remove(img)
        return path

    def fill(img, value):
        img.pixels = [value, value, value, 1.0] * 16
        return img

    images = {
        "own file": bpy.data.images.load(on_disk("own.png", 0.2)),
        "packed": bpy.data.images.load(on_disk("packed.jpg", 0.4)),
        "generated": fill(bpy.data.images.new("Image", 4, 4), 0.6),
        "namesake": fill(bpy.data.images.new("Image", 4, 4), 0.8),
        "painted": bpy.data.images.load(on_disk("painted.png", 0.2)),
        "values": bpy.data.images.new("values", 4, 4),
        "missing": bpy.data.images.load(on_disk("missing.png", 0.2)),
        "tiles": bpy.data.images.new("tiles", 4, 4, tiled=True)}
    images["packed"].pack()
    with open(os.path.join(folder, "packed.jpg"), "rb") as f:
        packed = f.read()
    os.remove(os.path.join(folder, "packed.jpg"))
    fill(images["painted"], 1.0)
    images["values"].colorspace_settings.name = "Non-Color"
    fill(images["values"], 0.5)
    images["values"].file_format = "TARGA"
    os.remove(os.path.join(folder, "missing.png"))
    images["missing"].reload()
    kept = {k: (i.source, i.filepath, i.is_dirty, i.file_format, len(i.packed_files)) for k, i in images.items()}

    me = bpy.data.meshes.new("Quads")
    me.from_pydata([(x * 0.01, y * 0.01, 0) for y in range(2) for x in range(len(images) + 1)], [],
                   [(k, k + 1, k + len(images) + 2, k + len(images) + 1) for k in range(len(images))])
    me.uv_layers.new(name="UV")
    quads = bpy.data.objects.new("Quads", me)
    bpy.context.scene.collection.objects.link(quads)
    for k, (name, img) in enumerate(images.items()):
        mat, bsdf = principled(name)
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = img
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        me.materials.append(mat)
        me.polygons[k].material_index = k

    def sent(folder, save_asset):
        r = clothing.export_clothing(bpy.context, quads, arm, content, os.path.join(tmp, folder), save_asset=save_asset)
        lib = {m["id"]: m for m in dson.read_dson(r["assets"][0]["path"])["material_library"]}
        return r, {k: lib[f"{r['assets'][0]['name']}-{k}-material"]["diffuse"]["channel"].get("image_file") for k in images}

    def value(url):
        """The first pixel's red, 0 to 255, of the picture at `url` as it is in the file."""
        img = bpy.data.images.load(path_of[url])
        img.colorspace_settings.name = "Non-Color"
        try:
            return round(img.pixels[0] * 255)
        finally:
            bpy.data.images.remove(img)

    r, urls = sent("pkg-pictures", True)
    inside = os.path.join(content, "Runtime", "Textures", "DazBlenderBridge", "Quads")
    path_of = {dson.file_url(os.path.join(d, f)): os.path.join(d, f) for d in (inside, folder) if os.path.isdir(d)
               for f in os.listdir(d)}
    info["pictures"] = {k: path_of.get(u, u) for k, u in urls.items()}, r["warnings"]
    made = {k: path_of.get(u) for k, u in urls.items() if u and u != dson.file_url(os.path.join(folder, "own.png"))}
    checks["pictures_go_along"] = set(made) == {"packed", "generated", "namesake", "painted", "values"} \
        and all(p and os.path.dirname(p) == inside for p in made.values()) and len(set(made.values())) == 5
    if not checks["pictures_go_along"]:
        return
    checks["a_file_of_its_own_stays_where_it_is"] = path_of.get(urls["own file"]) == os.path.join(folder, "own.png")
    with open(made["packed"], "rb") as f:
        checks["a_packed_one_as_it_was"] = f.read() == packed and made["packed"].endswith(".jpg")
    got = {k: value(urls[k]) for k in ("generated", "namesake", "painted", "values")}
    info["picture_values"] = got
    checks["with_their_pixels_now"] = got == {"generated": 153, "namesake": 204, "painted": 255, "values": 128}
    checks["what_cannot_go_is_named"] = len(r["warnings"]) == 2 and any("missing.png is missing" in w for w in r["warnings"]) \
        and any("tiles is a film, an image sequence or a UDIM set" in w for w in r["warnings"])
    checks["pictures_in_blender_unchanged"] = kept == {
        k: (i.source, i.filepath, i.is_dirty, i.file_format, len(i.packed_files)) for k, i in images.items()}
    before = sorted(os.listdir(inside))
    files, _, _ = clothing.plan_clothing(bpy.context, quads, arm, content, os.path.join(tmp, "pkg-again"))
    checks["sent_again_nothing_new"] = [os.path.basename(p) for p, _ in files[:-1]] == [
        os.path.basename(files[0][0])] and files[-1][0].endswith(clothing.MARK) and sent("pkg-again", True)[1] == urls \
        and sorted(os.listdir(inside)) == before
    # not saved as a Daz asset: beside the package, not in the content library
    for name in before:
        os.remove(os.path.join(inside, name))
    _, urls = sent("pkg-beside", False)
    checks["unsaved_clothing_leaves_the_library_alone"] = not os.listdir(inside) and urls["generated"].startswith(
        dson.file_url(os.path.join(tmp, "pkg-beside", "clothing", "textures", "Image_")))


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package()
    fig = objects["CubeFigure"]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "from-daz")
        package.write_package(src, manifest, objects)
        content = os.path.join(tmp, "content")
        os.makedirs(content)

        clothing, fig_mesh, arm = fresh(src)
        skirt = make_skirt(tmp)
        # the imported figure is posed (the package's pose): refused until it is at rest
        msg, wrote = refused(clothing, skirt, arm, content, os.path.join(tmp, "pkg-posed"))
        info["refuse_posed"] = msg
        checks["refuse_posed"] = bool(msg) and "is posed" in msg and not wrote
        # only `tip` turned (no vertex is weighted to it, like Genesis 9's eyes at Daz's rest): the mesh is at rest, so
        # it exports. Its driver (it follows `upper`) is muted meanwhile.
        upper, tip = arm.pose.bones["upper"], arm.pose.bones["tip"]
        bent, tip_basis = upper.matrix_basis.copy(), tip.matrix_basis.copy()
        drivers = [fc for fc in (arm.animation_data.drivers if arm.animation_data else [])
                   if fc.data_path.startswith('pose.bones["tip"]') and not fc.mute]
        for fc in drivers:
            fc.mute = True
        upper.matrix_basis = Matrix.Identity(4)
        tip.matrix_basis = Matrix.Rotation(math.radians(20.0), 4, "X")
        bpy.context.view_layer.update()
        tip_turned = max(abs(a - b) for ra, rb in zip(tip.matrix, tip.bone.matrix_local) for a, b in zip(ra, rb))
        msg, wrote = refused(clothing, skirt, arm, content, os.path.join(tmp, "pkg-tip"), save_asset=False)
        info["unweighted_bone"] = {"tip_turned": tip_turned, "message": msg, "muted_drivers": len(drivers)}
        checks["unweighted_bone_posed_exports"] = tip_turned > 0.1 and msg is None and wrote
        upper.matrix_basis, tip.matrix_basis = bent, tip_basis
        for fc in drivers:
            fc.mute = False
        bpy.context.view_layer.update()
        arm.data.pose_position = "REST"
        checks["default_figure"] = clothing.default_figure(bpy.context, skirt) == arm

        # where the skirt sits around the figure, then both moved together: the prop keeps the relative place
        expected, faces, uvs, mats, normals = evaluated(skirt, fig_mesh)
        skirt.parent = arm
        skirt.matrix_parent_inverse = arm.matrix_world.inverted()
        arm.matrix_world = Matrix.Translation((0.5, -0.2, 0.1)) @ Matrix.Rotation(math.radians(30), 4, "Z")
        bpy.context.view_layer.update()
        info["moved_skirt_point_cm"] = to_daz(skirt.matrix_world @ Vector(skirt.data.vertices[0].co))

        pkg = os.path.join(tmp, "pkg")
        for o in bpy.context.view_layer.objects.selected:
            o.select_set(False)
        bpy.context.view_layer.objects.active = skirt
        r = bpy.ops.export_scene.dbb_clothing_to_daz(content_dir=content, package_dir=pkg, figure=arm.name,
                                                     projection="dress_loose", save_asset=True, send=False)
        checks["operator_finished"] = r == {"FINISHED"}
        out = package.read_package(pkg, strict=True)
        (asset,) = out.manifest["assets"]
        content_posix = os.path.abspath(content).replace("\\", "/")
        checks["asset_fields"] = (
            asset["type"] == "clothing" and asset["name"] == "Skirt" and asset["projection"] == "dress_loose"
            and asset["target_geometry_url"] == fig["source"]["geometry_url"]
            and asset["target_label"] == "Cube Figure" and asset["value"] is None
            and asset["content_dir"] == content_posix
            and asset["saved_path"] == content_posix + "/People/Cube Figure/Clothing/DazBlenderBridge/Skirt.duf"
            and asset["path"].startswith(os.path.abspath(pkg).replace("\\", "/") + "/clothing/Skirt-"))
        info["asset"] = asset
        # plan item 20: by default the smoothing Daz's own clothing has (G9 Base Shirt), the figure's face groups
        checks["default_smoothing"] = asset.get("smoothing") == {
            "type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3}
        checks["default_face_groups_and_type"] = (asset.get("face_groups") == "figure"
                                                  and asset.get("content_type") == "Follower/Wardrobe")
        r3 = bpy.ops.export_scene.dbb_clothing_to_daz(
            content_dir=content, package_dir=os.path.join(tmp, "pkg-o"), figure=arm.name, projection="dress_loose",
            save_asset=False, send=False, smoothing_type="generic", smoothing_iterations=5, collide=False,
            collision_iterations=7, keep_face_groups=True, content_type="Follower/Wardrobe/Skirt")
        (a3,) = package.read_package(os.path.join(tmp, "pkg-o"), strict=True).manifest["assets"]
        checks["options_written"] = r3 == {"FINISHED"} and a3["smoothing"] == {
            "type": "generic", "iterations": 5, "collide": False, "collision_iterations": 0} and (
            a3["face_groups"] == "blender" and a3["content_type"] == "Follower/Wardrobe/Skirt")
        bpy.ops.export_scene.dbb_clothing_to_daz(
            content_dir=content, package_dir=os.path.join(tmp, "pkg-n"), figure=arm.name, projection="dress_loose",
            save_asset=False, send=False, smoothing=False)
        (a4,) = package.read_package(os.path.join(tmp, "pkg-n"), strict=True).manifest["assets"]
        checks["smoothing_off_is_null"] = a4["smoothing"] is None
        # kept face groups change Daz's deformation only with a projection template: warned then, not otherwise
        warned = {}
        for proj in ("dress_loose", "figure"):
            _, _, w = clothing.plan_clothing(bpy.context, skirt, arm, content, os.path.join(tmp, "pkg-w"),
                                             projection=proj, save_asset=False, face_groups="blender")
            warned[proj] = any("face groups kept" in x for x in w)
        _, _, w = clothing.plan_clothing(bpy.context, skirt, arm, content, os.path.join(tmp, "pkg-w"),
                                         projection="dress_loose", save_asset=False)
        checks["face_groups_template_warned"] = warned == {"dress_loose": True, "figure": False} and not any(
            "face groups kept" in x for x in w)
        msg, wrote = refused(clothing, skirt, arm, content, os.path.join(tmp, "pkg-r6"), save_asset=False,
                             smoothing={"type": "generic", "iterations": 0, "collide": True,
                                        "collision_iterations": 3})
        checks["refuse_bad_smoothing"] = bool(msg) and "iterations" in msg and not wrote
        msg, wrote = refused(clothing, skirt, arm, content, os.path.join(tmp, "pkg-r7"), save_asset=False,
                             content_type="Prop")
        checks["refuse_bad_content_type"] = bool(msg) and "content_type" in msg and not wrote
        duf = dson.read_dson(asset["path"])
        geo = duf["geometry_library"][0]
        got = geo["vertices"]["values"]
        err = max_error(got, expected) if len(got) == len(expected) else float("inf")
        info["vertex_count"] = [len(got), len(expected)]
        info["vertex_error_cm"] = err
        checks["vertices_with_modifiers_relative_to_figure"] = err < TOL_CM and len(got) == 2 * 2 * SEGMENTS
        polys = geo["polylist"]["values"]
        src_faces = source_faces(faces)
        checks["ngon_fanned"] = len(polys) == 2 * (SEGMENTS + SEGMENTS - 2) and all(3 <= len(p) - 2 <= 4 for p in polys)
        names = geo["polygon_material_groups"]["values"]
        info["materials"] = names
        checks["materials_per_slot"] = names == ["Fabric", "Trim", "Default"]
        slot_to = [0, 1, 2, 0]
        checks["face_materials"] = all(p[1] == slot_to[mats[s]] for p, s in zip(polys, src_faces))
        checks["face_group"] = geo["polygon_groups"]["values"] == ["Skirt"] and all(p[0] == 0 for p in polys)
        got_uv = polygon_uvs(duf)
        uv_err = max(max(abs(a - b) for a, b in zip(got_uv[(pi, v)], uvs[(s, v)]))
                     for pi, (p, s) in enumerate(zip(polys, src_faces)) for v in p[2:])
        info["uv_error"] = uv_err
        checks["uvs_per_corner"] = uv_err < 1e-6 and duf["uv_set_library"][0]["label"] == "Skirt UVs"
        checks["seam_has_overrides"] = bool(duf["uv_set_library"][0]["polygon_vertex_indices"])

        def normal(poly):
            a, b, c = (Vector(got[v]) for v in poly[2:5])
            return (b - a).cross(c - a)
        checks["winding_kept"] = all(normal(p).dot(Vector(normals[s])) > 0 for p, s in zip(polys, src_faces))

        lib = {m["id"].removeprefix("Skirt-").removesuffix("-material"): m for m in duf["material_library"]}
        fab = lib["Fabric"]
        chans = {c["channel"]["id"]: c["channel"] for c in fab["extra"][1]["channels"]}
        checks["fabric_values"] = (  # 0.1, 0.2, 0.6 to the power of 1 / 2.2: Daz reads its colours with gamma 2.2
            max(abs(a - b) for a, b in zip(fab["diffuse"]["channel"]["value"], (0.351119, 0.481157, 0.792793))) < 1e-6
            and abs(chans["Glossy Roughness"]["value"] - 0.7) < 1e-6
            and abs(chans["Glossy Reflectivity"]["value"] - 0.4) < 1e-6
            and chans["Glossy Layered Weight"]["value"] == 1.0 and "Normal Map" not in chans)
        trim = lib["Trim"]
        tchans = {c["channel"]["id"]: c["channel"] for c in trim["extra"][1]["channels"]}
        url = dson.file_url(os.path.join(tmp, "trim col.png"))
        info["trim_diffuse"] = trim["diffuse"]["channel"]
        checks["trim_images"] = (
            trim["diffuse"]["channel"].get("image_file") == url and trim["diffuse"]["channel"]["value"] == [1, 1, 1]
            and tchans["Normal Map"]["image_file"] == url and abs(tchans["Normal Map"]["value"] - 0.5) < 1e-6
            and abs(tchans["Cutout Opacity"]["value"] - 0.9) < 1e-6
            and tchans["Metallic Weight"].get("image_file", "").startswith(
                dson.file_url(os.path.join(content, "Runtime", "Textures", "DazBlenderBridge", "Skirt", "generated_"))))
        r2 = clothing.export_clothing(bpy.context, skirt, arm, content, os.path.join(tmp, "pkg-w"),
                                      projection="figure", save_asset=False)
        info["warnings"] = r2["warnings"]
        checks["no_picture_left_out"] = not any("image" in w for w in r2["warnings"])
        checks["unsaved_has_null_path"] = r2["assets"][0]["saved_path"] is None
        checks["only_the_picture_and_the_mark_in_content"] = sorted(
            f[:10] for _, _, files in os.walk(content) for f in files) == ["generated_", clothing.MARK[:10]]
        pictures(tmp, checks, info, clothing, arm)
        bpy.context.view_layer.objects.active = skirt

        # a mirroring transform turns the faces around: the winding is fixed
        skirt.scale = (-1.0, 1.0, 1.0)
        expected_m, faces_m, _, _, normals_m = evaluated(skirt, fig_mesh)
        r3 = clothing.export_clothing(bpy.context, skirt, arm, content, os.path.join(tmp, "pkg-m"), save_asset=False)
        geo_m = dson.read_dson(r3["assets"][0]["path"])["geometry_library"][0]
        got_m = geo_m["vertices"]["values"]
        flipped = [list(reversed(f)) for f in faces_m]
        checks["mirrored_vertices"] = max_error(got_m, expected_m) < TOL_CM

        def normal_m(poly):
            a, b, c = (Vector(got_m[v]) for v in poly[2:5])
            return (b - a).cross(c - a)
        checks["mirrored_winding_fixed"] = all(
            normal_m(p).dot(Vector(normals_m[s])) > 0
            for p, s in zip(geo_m["polylist"]["values"], source_faces(flipped)))
        skirt.scale = (1.0, 1.0, 1.0)

        # a changed figure shape key is a warning (Daz fits to the figure as Daz shows it)
        kb = fig_mesh.data.shape_keys.key_blocks["Stretch"]
        kb.value = kb.value + 0.5
        r4 = clothing.export_clothing(bpy.context, skirt, arm, content, os.path.join(tmp, "pkg-k"), save_asset=False)
        checks["changed_shape_key_warned"] = any("Stretch" in w and "shape keys" in w for w in r4["warnings"])
        kb.value = kb.value - 0.5

        # refusals: nothing is written
        msg, wrote = refused(clothing, fig_mesh, arm, content, os.path.join(tmp, "pkg-r1"))
        info["refuse_from_daz"] = msg
        checks["refuse_mesh_from_daz"] = bool(msg) and "came from Daz" in msg and not wrote
        cube = bpy.data.objects.new("NotAFigure", bpy.data.meshes.new("NotAFigure"))
        bpy.context.scene.collection.objects.link(cube)
        msg, wrote = refused(clothing, skirt, cube, content, os.path.join(tmp, "pkg-r2"))
        info["refuse_not_figure"] = msg
        checks["refuse_not_a_figure"] = bool(msg) and "Daz" in msg and not wrote
        msg, wrote = refused(clothing, skirt, None, content, os.path.join(tmp, "pkg-r3"))
        checks["refuse_no_figure"] = bool(msg) and "pick the Daz figure" in msg and not wrote
        arm.data.pose_position = "POSE"
        msg, wrote = refused(clothing, skirt, arm, content, os.path.join(tmp, "pkg-r4"))
        checks["refuse_posed_again"] = bool(msg) and "is posed" in msg and not wrote
        # negative control: the same skirt and figure at rest export
        arm.data.pose_position = "REST"
        msg, wrote = refused(clothing, skirt, arm, content, os.path.join(tmp, "pkg-r5"), save_asset=False)
        checks["control_exports"] = msg is None and wrote

    _ext.finish(args, checks, info)


main()
