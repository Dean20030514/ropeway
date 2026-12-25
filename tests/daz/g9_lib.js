// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// What the Genesis 9 tests record of a figure (plan item 34; sliders_g9.dsa, shape_g9.dsa, anim_to_daz_g9.dsa). A job
// loads it with require(job.repoRoot + "/tests/daz/g9_lib.js"). No state: require() loads a file once per run.
"use strict";

// the figures fitted to fig, in scene order
function followersOf(fig) {
    const list = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        const n = Scene.getNode(i);
        if (n.inherits("DzFigure") && n.getFollowTarget() && n.getFollowTarget().getName() === fig.getName()) {
            list.push(n);
        }
    }
    return list;
}

// A recorder for fig. opts:
// - family: the nodes whose vertices record() writes: "fixed" (fig and its followers now) or "current" (fig and its
//   followers at each record)
// - followerBones: the followers' own bones too (Genesis 9 Mouth's tongue), else the root's only
// - atBase: "set" (record() puts a node at base resolution) or "require" (it throws "not at base resolution": a job
//   that keys sets the level once, at frame 0)
// - asciiJson: dbb_export.js's
// Its fields: family (the fixed one, else null), bones ("figure/bone" -> bone), byName (bare names), propOf(id) for
// "<owner>:<property>" ids (a bone, the figure or a morph), baseCached(node) (the cached vertices as text),
// record(label, ids, ownIds) (one JSON text: label, vertices, bones' world transforms, values, own values).
function recorder(fig, opts) {
    const figName = String(fig.getName());
    const fixed = opts.family === "fixed" ? [fig].concat(followersOf(fig)) : null;
    const bones = {}, byName = {};
    fig.getAllBones().forEach(function (b) {
        bones[figName + "/" + b.getName()] = b;
        byName[String(b.getName())] = b;
    });
    if (opts.followerBones) {
        (fixed || followersOf(fig)).forEach(function (f) {
            f.getAllBones().forEach(function (b) {
                const name = String(b.getName());
                if (!byName[name]) {
                    bones[String(f.getName()) + "/" + name] = b;
                    byName[name] = b;
                }
            });
        });
    }
    const obj = fig.getObject();

    function propOf(id) {
        const k = id.lastIndexOf(":");
        const owner = id.slice(0, k), name = id.slice(k + 1);
        let o = byName[owner] || null;
        if (!o && owner === figName) { o = fig; }
        if (!o) {
            const m = obj.findModifier(owner);
            if (m && m.getValueControl && String(m.getValueControl().getName()) === name) { return m.getValueControl(); }
            o = m;
        }
        return o && o.findProperty ? o.findProperty(name) : null;
    }

    function baseCached(node) {
        const o = node.getObject();
        const shape = o.getCurrentShape();
        const lod = shape.getLODControl ? shape.getLODControl() : null;
        if (lod && lod.getValue() !== 0) {
            if (opts.atBase === "require") { throw new Error(node.getName() + ": not at base resolution"); }
            lod.setValue(0);
        }
        try { o.forceCacheUpdate(node, false); } catch (e) { try { o.forceCacheUpdate(node); } catch (e2) { /* older API */ } }
        const g = o.getCachedGeom();
        const n = g.getNumVertices();
        const base = shape.getGeometry().getNumVertices();
        if (n !== base) { throw new Error(node.getName() + ": cached geometry has " + n + " vertices, base " + base); }
        const parts = new Array(n);
        for (let i = 0; i < n; i++) {
            const v = g.getVertex(i);
            parts[i] = v.x.toFixed(5) + "," + v.y.toFixed(5) + "," + v.z.toFixed(5);
        }
        return "[" + parts.join(",") + "]";
    }

    function record(label, ids, ownIds) {
        processEvents(); // what Daz shows: auto-follow morphs are added from the event loop
        const family = fixed || [fig].concat(followersOf(fig));
        const verts = family.map(function (n) { return JSON.stringify(String(n.getName())) + ":" + baseCached(n); });
        const bonesTxt = Object.keys(bones).map(function (key) {
            const b = bones[key];
            const m = b.getWSTransform();
            const o = b.getOrigin();
            const v = [m.m11, m.m12, m.m13, m.m14, m.m21, m.m22, m.m23, m.m24, m.m31, m.m32, m.m33, m.m34, o.x, o.y, o.z];
            return JSON.stringify(key) + ":[" + v.map(function (x) { return x.toFixed(7); }).join(",") + "]";
        });
        const values = {}, own = {};
        (ids || []).forEach(function (id) {
            const p = propOf(id);
            values[id] = p ? p.getValue() : null;
        });
        (ownIds || []).forEach(function (id) {
            const p = propOf(id);
            own[id] = p ? p.getRawValue() : null;
        });
        return "{\"label\":" + JSON.stringify(label) + ",\"vertices\":{" + verts.join(",") + "},\"bones\":{"
            + bonesTxt.join(",") + "},\"values\":" + opts.asciiJson(values, false) + ",\"own\":"
            + opts.asciiJson(own, false) + "}";
    }

    return { family: fixed, bones: bones, byName: byName, propOf: propOf, baseCached: baseCached, record: record };
}

// the JSON file at path (throws when it cannot be read)
function readJson(path) {
    const f = new DzFile(path);
    if (!f.open(DzFile.ReadOnly)) { throw new Error("cannot read " + path); }
    const j = JSON.parse(f.read());
    f.close();
    return j;
}

// A box around its own centre point (no Daz content), written into dir as a scene subset and loaded; the node it
// becomes. orientation: its node's, three angles.
function box(dir, name, label, orientation) {
    const v = [[-5, -5, -5], [5, -5, -5], [5, -5, 5], [-5, -5, 5], [-5, 25, -5], [5, 25, -5], [5, 25, 5], [-5, 25, 5]];
    const faces = [[0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]];
    const at = function (x, y, z) {
        return ["x", "y", "z"].map(function (id, i) { return { id: id, type: "float", value: [x, y, z][i] }; });
    };
    const file = { file_version: "0.6.1.0",
        asset_info: { id: "/" + name + ".duf", type: "scene_subset", contributor: { author: "Ropeway test", email: "", website: "" },
            revision: "1.0", modified: "2026-12-24T00:00:00Z" },
        geometry_library: [{ id: name + "-g", name: name + "-g", type: "polygon_mesh", vertices: { count: v.length, values: v },
            polygon_groups: { count: 1, values: ["default"] }, polygon_material_groups: { count: 1, values: ["default"] },
            polylist: { count: faces.length, values: faces.map(function (f) { return [0, 0].concat(f); }) },
            default_uv_set: "#" + name + "-uv" }],
        uv_set_library: [{ id: name + "-uv", name: name + "-uv", label: "default", vertex_count: v.length,
            uvs: { count: v.length, values: v.map(function (p) { return [(p[0] + 5) / 10, (p[1] + 5) / 30]; }) },
            polygon_vertex_indices: [] }],
        node_library: [{ id: name, name: name, type: "node", label: label, rotation_order: "YZX", inherits_scale: true,
            center_point: at(2, 7, -1), end_point: at(2, 25, -1), orientation: at.apply(null, orientation || [0, 0, 0]),
            presentation: { type: "Prop", label: "", description: "" } }],
        material_library: [{ id: "default", diffuse: { channel: { id: "diffuse", type: "float_color", label: "Base Color",
            value: [0.8, 0.8, 0.8], current_value: [0.8, 0.8, 0.8] } } }],
        scene: { nodes: [{ id: name + "-1", url: "#" + name, name: name, label: label,
            geometries: [{ id: name + "-g-1", url: "#" + name + "-g", name: name + "-g", type: "polygon_mesh" }] }],
            materials: [{ id: "default-1", url: "#default", geometry: "#" + name + "-g-1", groups: ["default"],
                uv_set: "#" + name + "-uv" }],
            uvs: [{ id: name + "-uv-1", url: "#" + name + "-uv", parent: "#" + name + "-g-1" }] } };
    const path = dir + "/" + name + ".duf";
    const f = new DzFile(path);
    if (!f.open(DzFile.WriteOnly)) { throw new Error("cannot write " + path); }
    f.write(JSON.stringify(file));
    f.close();
    Scene.selectAllNodes(false);
    App.getContentMgr().openFile(path, true);
    processEvents();
    const node = Scene.findNode(name);
    if (!node) { throw new Error("no node from " + path); }
    return node;
}

module.exports = { followersOf: followersOf, recorder: recorder, readJson: readJson, box: box };
