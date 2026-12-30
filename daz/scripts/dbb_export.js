// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// "Daz to Blender" exporter: writes an exchange package (spec/FORMAT.md, format 0.12) for figures, props, cameras,
// lights, Iray's environment and its tone mapper.
// CommonJS module (Daz Studio 6.26 supports require()): const dbb = require("./dbb_export.js");
//   dbb.exportPackage({ folder: "C:/.../MyPackage", nodes: [node, ...] | null, morphs: ["name or label", ...],
//                       activeMorphs: false, hd: false, sliders: [group key, ...], animation: false,
//                       simulation: false, simulate: false, poseOnly: false, slidersOnly: false, allCameras: false,
//                       allLights: false, view: false, asSent: false })
// returns { ok, folder, objects: [{ id, type, label, vertices, morphs, hd, update }], warnings: [...], timings: {...},
// animation: { fps, frames, objects, caches } or null, simulation: { ran, seconds, objects: [label] } or null, cameras:
// [{ id, label, animated }], lights: [{ id, label }], figures: [{ key, label, sliders, morphs, activeMorphs }] }: the
// figures that are not fitted to another, each with its elementID, the slider groups it went with and the morphs asked for
// that it has (dbb_sent.js).
// animation: the play range
// frame by frame (spec/FORMAT.md "Animation"); simulation: the shape Daz shows of every object a simulation moves, at
// every frame or, without animation, as it is now ("Vertex caches"); simulate (root plan item 84): run dForce for it
// first (dbb_simulate.js), for the exported objects alone, which nothing can stop: nothing is exported when that fails,
// and clothing it does not move (frozen, hidden) goes as it looks now.
// Cameras among the nodes go as cameras (plan item 19.1, spec/FORMAT.md "Cameras");
// allCameras: every camera in the scene too (sceneCameras()), also with no node given or selected; view (root plan item
// 122): what the user sees in the viewport as a camera "Daz View", unless that is a camera of the scene. Lights among the
// nodes go as lights, and allLights adds every point, spot and distant light (sceneLights()); every package but one of
// updates carries Iray's environment and tone mapper when the scene has them (plan item 19.2, spec/FORMAT.md "Lights
// and environment"): a scene Daz has not rendered yet may have neither node, and the package then goes without them,
// with no warning (Iray has nothing set up to carry; a warning would cost the one-click send its quiet ending).
// poseOnly (plan item 14.2, spec/FORMAT.md "Pose updates"): the figures of the selection (a selected follower's own
// figure) and the figures fitted to them as pose updates of figures already in Blender: pose, transform, slider values
// and animation, no geometry, materials, morphs or skin weights; update "pose" on their result entries. Morphs and
// sliders should be chosen as for the whole send: they decide the rest shape Blender recognises the figure by.
// slidersOnly (plan item 14.3, spec/FORMAT.md "Slider updates"): the same figures as slider updates adding the groups
// `sliders` names (only the new ones) to figures sent without them: controls as a whole send with only those groups
// has them, the expression morphs, no geometry, materials, skin weights or animation; update "sliders". The figure is
// recognised by its rest shape with every pose control that could be a slider at 0.
// asSent (root plan item 125), for a pose update or a whole package that updates the figure in Blender: a figure that has
// a note of what it was last sent with goes with those slider groups and morphs, whatever `sliders` and `morphs` say.
// Nothing here changes the scene for good: morph values that are switched to measure morph effects are restored, and
// so are the keys of animated properties (finishKeys) and the current time.
"use strict";

// the same as dbb_util.js's (xtask release versions() checks): the AI tools read the version from this line
const PLUGIN_VERSION = "0.5.0";
const FORMAT = "dazblender-exchange";
const FORMAT_VERSION = "0.12";

// ---------------------------------------------------------------- files

const util = require("./dbb_util.js");
const dforce = require("./dbb_simulate.js");
const sent = require("./dbb_sent.js");
const asciiJson = util.asciiJson;
const writeText = util.writeText;
const readText = util.readText;
const folderOf = util.folderOf;

function noFolder(path) {
    return new Error("cannot create folder " + path + ": choose another folder under Advanced");
}

// A warning that asks nothing of the user: what goes is as it should be, or as good as Blender can have it (root plan
// item 123). The report has these also as `notes`, and Send to Blender stays quiet when there is nothing else.
function note(warnings, text) {
    warnings.push(text);
    warnings.notes = (warnings.notes || []).concat([text]);
}

function prepareFolder(folder, keepFiles) {
    // keepFiles (a pose update): only the object files go; textures, strands and caches a Blender scene may still use
    // stay
    const dir = new DzDir(folder);
    if (!dir.exists() && !dir.mkpath(folder)) {
        throw noFolder(folder);
    }
    const objects = folder + "/objects";
    if (!new DzDir(objects).exists() && !dir.mkpath(objects)) {
        throw noFolder(objects);
    }
    // A package written earlier into the same folder: its files go, so none are left over. Only those the exporter wrote
    // for the objects its manifest lists and the textures these name, never another file: the user chose the folder.
    const old = readText(folder + "/manifest.json");
    if (!old || old.indexOf(FORMAT) < 0) {
        return;
    }
    let ids = [];
    try {
        ids = JSON.parse(old).objects.map(function (o) { return String(o.id); })
            .filter(function (id) { return /^[A-Za-z0-9_.-]+$/.test(id); });
    } catch (e) {
        // a manifest nobody can read: only it goes
    }
    const files = [];
    if (!keepFiles) {
        [old].concat(ids.map(function (id) { return readText(objects + "/" + id + ".json") || ""; })).forEach(function (t) {
            packedTextures(t).forEach(function (path) { files.push(path); });
        });
        ids.forEach(function (id) {
            files.push(STRAND_DIR + "/" + id + ".bin", CACHE_DIR + "/" + id + ".pc2", HD_DIR + "/" + id + ".bin");
        });
    }
    ids.forEach(function (id) { files.push("objects/" + id + ".json", "objects/" + id + ARRAY_SUFFIX); });
    // the manifest first: an export that fails from here on must not leave the old package looking whole
    ["manifest.json"].concat(files).forEach(function (path) {
        const f = new DzFile(folder + "/" + path);
        if (f.exists() && !f.remove() && path === "manifest.json") {
            throw new Error("cannot replace " + folder + "/manifest.json");
        }
    });
}

function packedTextures(text) {
    // the files in the package's textures folder that the JSON `text` names (asciiJson(): \uXXXX is the only escape)
    return (text.match(/"textures\/(?:[^"\\\/]|\\u[0-9a-f]{4})+"/g) || []).map(function (s) { return JSON.parse(s); })
        .filter(function (path) { return /^textures\/[^\\\/]+$/.test(path); });
}

// ---------------------------------------------------------------- array files

// spec/FORMAT.md "Array files" (plan item 15.3): the large arrays of an Object go to objects/<id>.bin, and its JSON
// file holds a Block ({ offset, count }) in their place. Typed arrays are little-endian on Windows.
const ARRAY_SUFFIX = ".bin";

function ArrayWriter() {
    this.buffers = [];
    this.size = 0;
}

ArrayWriter.prototype.block = function (count, parts) {
    if (parts.length && parts[0] instanceof Float64Array && this.size % 8) {
        const pad = 8 - this.size % 8;
        this.buffers.push(new ArrayBuffer(pad));
        this.size += pad;
    }
    const offset = this.size;
    for (let i = 0; i < parts.length; i++) {
        if (parts[i].byteLength) {
            this.buffers.push(parts[i].buffer);
            this.size += parts[i].byteLength;
        }
    }
    return { offset: offset, count: count };
};

function cornerList(polys) {
    // [corner counts (Uint32Array), every corner (Uint32Array)] of an array of polygons
    const n = polys.length;
    const sizes = new Uint32Array(n);
    let total = 0;
    for (let i = 0; i < n; i++) {
        sizes[i] = polys[i].length;
        total += polys[i].length;
    }
    const flat = new Uint32Array(total);
    let k = 0;
    for (let i = 0; i < n; i++) {
        const p = polys[i];
        for (let j = 0; j < p.length; j++) {
            flat[k++] = p[j];
        }
    }
    return [sizes, flat];
}

function copyOf(record) {
    const out = {};
    Object.keys(record).forEach(function (k) { out[k] = record[k]; });
    return out;
}

function encodeArrays(record) {
    // { record: a copy of the Object with Blocks in place of its large arrays, buffers: the array file's bytes }
    const w = new ArrayWriter();
    const rec = copyOf(record);
    const mesh = rec.mesh = copyOf(record.mesh);
    const nv = mesh.vertices.length;
    const v = new Float64Array(nv * 3);
    for (let i = 0; i < nv; i++) {
        const p = mesh.vertices[i];
        v[i * 3] = p[0]; v[i * 3 + 1] = p[1]; v[i * 3 + 2] = p[2];
    }
    mesh.vertices = w.block(nv, [v]);
    mesh.faces = w.block(mesh.faces.length, cornerList(mesh.faces));
    ["face_group_indices", "face_materials"].forEach(function (name) {
        mesh[name] = w.block(mesh[name].length, [new Uint32Array(mesh[name])]);
    });
    mesh.uv_sets = mesh.uv_sets.map(function (uv) {
        const out = copyOf(uv);
        const n = uv.coords.length;
        const c = new Float32Array(n * 2);
        for (let i = 0; i < n; i++) {
            c[i * 2] = uv.coords[i][0]; c[i * 2 + 1] = uv.coords[i][1];
        }
        out.coords = w.block(n, [c]);
        out.face_indices = w.block(uv.face_indices.length, [cornerList(uv.face_indices)[1]]);
        return out;
    });
    if (record.skin) {
        const skin = rec.skin = copyOf(record.skin);
        skin.weights = {};
        Object.keys(record.skin.weights).forEach(function (bone) {
            const list = record.skin.weights[bone];
            const idx = new Uint32Array(list.length), wt = new Float32Array(list.length);
            for (let i = 0; i < list.length; i++) {
                idx[i] = list[i][0]; wt[i] = list[i][1];
            }
            skin.weights[bone] = w.block(list.length, [idx, wt]);
        });
    }
    rec.morphs = record.morphs.map(function (m) {
        const out = copyOf(m);
        const d = m.deltas, n = d.length;
        const idx = new Uint32Array(n), xyz = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) {
            const e = d[i];
            idx[i] = e[0]; xyz[i * 3] = e[1]; xyz[i * 3 + 1] = e[2]; xyz[i * 3 + 2] = e[3];
        }
        out.deltas = w.block(n, [idx, xyz]);
        return out;
    });
    return { record: rec, buffers: w.buffers };
}

// ---------------------------------------------------------------- textures

const TEXTURE_DIR = "textures";

function cleanPath(p) {
    return p ? String(p).replace(/\\/g, "/") : "";
}

// Daz converts its 8-bit colour properties with gamma 2.2, not the sRGB curve (docs/ai/agents/platform-facts.md
// "Colours"; SPEC 0.12)
function byteToLinear(b) {
    return Math.pow(b / 255, 2.2);
}

// Image paths for MaterialValue.image. Images that exist only in Daz's temporary folder, such as the composites of
// layered images (Layered Image Editor), are copied into <package>/textures/ (SPEC "Package layout"); images in
// content libraries are referenced where they are.
class TextureStore {
    constructor(folder, warnings) {
        this.folder = folder;
        this.warnings = warnings;
        this.temp = cleanPath(App.getTempPath()).replace(/\/+$/, "").toLowerCase();
        this.copied = {};
        this.used = {};
    }

    isTemporary(path) {
        return this.temp.length > 0 && path.toLowerCase().indexOf(this.temp + "/") === 0;
    }

    pathOf(map) {
        const layered = map.inherits && map.inherits("DzLayeredTexture");
        if (layered && map.getPreviewPixmap) {
            try {
                map.getPreviewPixmap(1, 1); // makes Daz write the composite into its temporary folder
            } catch (e) {
                // keep whatever file the texture already has
            }
        }
        let file = cleanPath(map.getFilename ? map.getFilename() : "");
        if (layered && (!file || /\.dsi$/i.test(file) || !new DzFileInfo(file).exists()) && map.getTempFilename) {
            file = cleanPath(map.getTempFilename());
        }
        return this.pathOfFile(file);
    }

    pathOfFile(file) {
        // a file Daz reads (an image, an IES profile): where it is, or a copy in the package when it is temporary
        if (!file) {
            return null;
        }
        if (!this.isTemporary(file)) {
            return file;
        }
        const key = file.toLowerCase();
        if (this.copied[key]) {
            return this.copied[key];
        }
        const dirPath = this.folder + "/" + TEXTURE_DIR;
        const dir = new DzDir(dirPath);
        if (!dir.exists() && !dir.mkpath(dirPath)) {
            this.warnings.push("cannot create " + dirPath + "; " + file + " is referenced in Daz's temporary folder");
            return file;
        }
        const base = file.slice(file.lastIndexOf("/") + 1).replace(/[\\:*?"<>|]/g, "_");
        let name = base;
        for (let n = 2; this.used[name.toLowerCase()]; n++) {
            const dot = base.lastIndexOf(".");
            name = dot > 0 ? base.slice(0, dot) + "-" + n + base.slice(dot) : base + "-" + n;
        }
        const target = dirPath + "/" + name;
        const out = new DzFile(target);
        if (out.exists()) {
            out.remove();
        }
        if (!new DzFile(file).copy(target)) {
            this.warnings.push("cannot copy " + file + " into the package; referenced in Daz's temporary folder");
            return file;
        }
        this.used[name.toLowerCase()] = true;
        this.copied[key] = TEXTURE_DIR + "/" + name;
        return this.copied[key];
    }
}

// ---------------------------------------------------------------- small helpers

function vec3(v) {
    return [v.x, v.y, v.z];
}

function quatHamilton(q) {
    // DzQuat is the conjugate of the Hamilton quaternion (SPEC "Space and units").
    return [q.w, -q.x, -q.y, -q.z];
}

function restWorldMatrix(node) {
    // getWSTransform() maps points relative to the node's centre to world space; the package's matrices map
    // rest-space points (Mesh.vertices, Bone.center) to world space: M * T(-center).
    return offCentre(node.getWSTransform(), node.getOrigin());
}

function offCentre(m, c) {
    return [
        [m.m11, m.m12, m.m13, m.m14 - (m.m11 * c.x + m.m12 * c.y + m.m13 * c.z)],
        [m.m21, m.m22, m.m23, m.m24 - (m.m21 * c.x + m.m22 * c.y + m.m23 * c.z)],
        [m.m31, m.m32, m.m33, m.m34 - (m.m31 * c.x + m.m32 * c.y + m.m33 * c.z)],
        [0, 0, 0, 1],
    ];
}

function nodeKey(node) {
    return node.elementID !== undefined ? String(node.elementID) : node.getName();
}

function groupName(group) {
    if (!group) {
        return "";
    }
    if (typeof group.getName === "function") {
        return String(group.getName());
    }
    return String(group.name);
}

function assetUrl(element) {
    try {
        const u = element.assetUri;
        return u ? String(u) : null;
    } catch (e) {
        return null;
    }
}

function geometryOf(node) {
    const obj = node.getObject ? node.getObject() : null;
    const shape = obj ? obj.getCurrentShape() : null;
    const mesh = shape ? shape.getGeometry() : null;
    return mesh ? { obj: obj, shape: shape, mesh: mesh } : null;
}

// ---------------------------------------------------------------- which nodes

// Groups and instances (root plan item 98, spec/FORMAT.md "Groups and instances")

function isInstance(node) {
    return node.inherits("DzInstanceNode"); // an instance group is one too
}

function isGroup(node) {
    // a group, or a null: a plain node without geometry (a prop is a plain node too)
    return node.inherits("DzGroupNode") || (String(node.className()) === "DzNode" && !geometryOf(node));
}

function gather(nodes) {
    // what the given nodes stand for: { nodes, groups: [{ node, members }], instances }, each node once; a group's
    // members, what is directly in it, are gathered with it
    const out = { nodes: [], groups: [], instances: [] };
    const seen = {};
    function visit(node) {
        if (seen[nodeKey(node)]) {
            return;
        }
        seen[nodeKey(node)] = true;
        const inside = isInstance(node) || isGroup(node) ? node.getNodeChildren(false) : [];
        if (isInstance(node)) {
            out.instances.push(node);
        } else if (isGroup(node)) {
            out.groups.push({ node: node, members: inside });
        } else {
            out.nodes.push(node);
        }
        for (let i = 0; i < inside.length; i++) {
            visit(inside[i]);
        }
    }
    for (let i = 0; i < nodes.length; i++) {
        visit(nodes[i]);
    }
    return out;
}

function withInstances(chosen, roots, warnings) {
    // The entries of `roots` (gather()'s nodes without cameras and lights) and of what the instances among and below
    // them draw: { entries, instances: [{ node, target }] }. What only an instance brings has `only`; the groups an
    // instance draws join chosen.groups.
    let said = [];
    let entries = collectEntries(roots, said);
    const have = {};
    const listed = {};
    entries.forEach(function (e) {
        if (!e.reference) {
            have[nodeKey(e.node)] = true;
        }
    });
    chosen.groups.forEach(function (g) { have[nodeKey(g.node)] = true; });
    const found = chosen.instances.slice();
    found.forEach(function (n) { listed[nodeKey(n)] = true; });
    entries.forEach(function (e) {
        const below = e.reference ? [] : e.node.getNodeChildren(true);
        for (let i = 0; i < below.length; i++) {
            if (isInstance(below[i]) && !listed[nodeKey(below[i])]) {
                listed[nodeKey(below[i])] = true;
                found.push(below[i]);
            }
        }
    });
    const only = [];
    const instances = [];
    found.forEach(function (n) {
        let t = n.getTarget();
        for (let k = 0; t && isInstance(t) && k < 64; k++) {
            t = t.getTarget();
        }
        if (!t || isInstance(t)) {
            warnings.push(n.getLabel() + ": an instance of nothing, not sent");
            return;
        }
        if (!have[nodeKey(t)]) {
            const more = gather([t]);
            const objects = more.nodes.filter(function (x) { return geometryOf(x) || isStrands(x); });
            if (!objects.length) {
                warnings.push(n.getLabel() + ": not sent, there is nothing to send in " + t.getLabel()
                    + ", which it is an instance of");
                return;
            }
            Array.prototype.push.apply(only, objects);
            more.groups.forEach(function (g) {
                if (!have[nodeKey(g.node)]) {
                    have[nodeKey(g.node)] = true;
                    g.only = true;
                    chosen.groups.push(g);
                }
            });
            have[nodeKey(t)] = true;
        }
        instances.push({ node: n, target: t });
    });
    if (only.length) {
        const selected = {};
        entries.forEach(function (e) { selected[nodeKey(e.node)] = !e.reference; });
        said = [];
        entries = collectEntries(roots.concat(only), said);
        entries.forEach(function (e) { e.only = !e.reference && !selected[nodeKey(e.node)]; });
    }
    Array.prototype.push.apply(warnings, said);
    return { entries: entries, instances: instances };
}

function sizeOf(m) {
    // the determinant: 0 for something scaled to nothing
    return m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
        + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
}

function instanceRecord(instance, id, targetId, parentIdOf, warnings) {
    // an Instance record, or null (warned) when Daz Studio cannot draw it
    const node = instance.node;
    const parent = parentOf(node, parentIdOf, warnings);
    const centre = instance.target.getOrigin();
    function place(into, m, own) {
        // Daz Studio takes the instance's own centre off the target's points, not the target's
        into.world_matrix = offCentre(m, centre);
        const shift = [centre.x - own.x, centre.y - own.y, centre.z - own.z];
        if (shift.some(function (v) { return Math.abs(v) > 1e-6; })) {
            into.shift = shift;
        }
        return into;
    }
    const rec = {
        id: id,
        name: String(node.getName()),
        label: String(node.getLabel()),
        parent: parent.id,
        world_matrix: restWorldMatrix(node),
        target: targetId,
        single: node.getCopyModeControl().getValue() === 1,
    };
    if (Math.abs(sizeOf(restWorldMatrix(instance.target))) < 1e-12) {
        warnings.push(rec.label + ": not sent, " + instance.target.getLabel() + " is scaled to nothing");
        return null;
    }
    if (parent.id && parent.bone) {
        rec.parent_bone = parent.bone;
    }
    if (node.inherits("DzInstanceGroupNode")) {
        rec.items = [];
        for (let i = 0; i < node.getNumberOfGroupItems(); i++) {
            const item = node.getGroupItem(i);
            rec.items.push(place({ label: String(item.getLabel()) || rec.label }, item.getWSTransform(), item.getOriginValues()));
        }
    } else {
        place(rec, node.getWSTransform(), node.getOrigin());
    }
    noteHidden(node, rec);
    return rec;
}

const MOVE_CONTROLS = ["XPos", "YPos", "ZPos", "XRot", "YRot", "ZRot", "Scale", "XScale", "YScale", "ZScale"];

function hasMoves(node) {
    // whether the node's place, turn or size has keys of its own
    return MOVE_CONTROLS.some(function (k) {
        const p = node["get" + k + "Control"] ? node["get" + k + "Control"]() : null;
        return !!p && p.getNumKeys() > 1;
    });
}

function collectEntries(roots, warnings) {
    // Returns [{ node, type, conform, parent }] where conform/parent are nodes in the list or null; parents first.
    const entries = [];
    const byKey = {};

    function add(node, conform, parent) {
        const key = nodeKey(node);
        // Strand-Based Hair has no shape geometry; it is written as strands (FORMAT.md "Strands")
        if (byKey[key] || (!geometryOf(node) && !node.inherits("DzStrandHairNode"))) {
            return byKey[key] || null;
        }
        const e = { node: node, type: node.inherits("DzFigure") ? "figure" : "prop", conform: conform, parent: parent };
        byKey[key] = e;
        entries.push(e);
        return e;
    }

    function owner(node) {
        // the scene object a node belongs to: a bone belongs to its figure
        let n = node;
        while (n && n.inherits("DzBone")) {
            n = n.getSkeleton ? n.getSkeleton() : n.getNodeParent();
        }
        return n;
    }

    function addTree(node) {
        const e = byKey[nodeKey(node)];
        if (!e) {
            return;
        }
        if (node.inherits("DzFigure")) {
            for (let i = 0; i < Scene.getNumNodes(); i++) {
                const f = Scene.getNode(i);
                const follows = f.inherits("DzFigure") && f.getFollowTarget && f.getFollowTarget()
                    && nodeKey(f.getFollowTarget()) === nodeKey(node);
                const grows = f.inherits("DzStrandHairNode") && f.getTargetNode && f.getTargetNode()
                    && nodeKey(f.getTargetNode()) === nodeKey(node);
                if ((follows || grows) && !byKey[nodeKey(f)]) {
                    if (add(f, node, node)) {
                        addTree(f);
                    }
                }
            }
        }
        const kids = node.getNodeChildren(true);
        for (let i = 0; i < kids.length; i++) {
            const k = kids[i];
            if (k.inherits("DzBone") || byKey[nodeKey(k)]) {
                continue;
            }
            const p = owner(k.getNodeParent());
            if (add(k, null, p && byKey[nodeKey(p)] ? p : node)) {
                addTree(k);
            }
        }
    }

    function followed(node) {
        // what a follower follows, as addTree() records it
        return (node.inherits("DzFigure") && node.getFollowTarget && node.getFollowTarget())
            || (node.inherits("DzStrandHairNode") && node.getTargetNode && node.getTargetNode()) || null;
    }

    const chosen = {};
    for (let i = 0; i < roots.length; i++) {
        const r = owner(roots[i]);
        if (r && geometryOf(r)) {
            chosen[nodeKey(r)] = true;
        }
    }
    function underChosen(node) {
        // whether the node hangs, through bones and groups too, from another selected object
        for (let n = node.getNodeParent(); n; n = n.getNodeParent()) {
            if (chosen[nodeKey(n)]) {
                return true;
            }
        }
        return false;
    }

    // whatever order they were selected in: figures before followers (a follower selected with its figure joins that
    // figure's tree), and what a selected object holds last (it joined its holder's tree by then)
    for (let pass = 0; pass < 3; pass++) {
        for (let i = 0; i < roots.length; i++) {
            const r = owner(roots[i]);
            if (!r || byKey[nodeKey(r)] || pass !== (underChosen(r) ? 2 : followed(r) ? 1 : 0)) {
                continue;
            }
            if (!geometryOf(r)) {
                warnings.push("skipped " + r.getLabel() + ": no geometry");
                continue;
            }
            // the target is dropped below unless it is exported too
            add(r, followed(r), followed(r));
            addTree(r);
        }
    }
    // a figure fitted to a figure that is not exported (plan item 12.4, spec/FORMAT.md "Fitted to a figure not in the
    // package"): that figure joins as a reference, measured with it as in a whole export but not written, so the
    // fitted one comes out as it would with its figure and names it in fitted_to. Not for geografts, strands or a
    // figure fitted to a fitted one: those lose their target.
    const exported = entries.slice();
    for (let i = 0; i < exported.length; i++) {
        const e = exported[i];
        const t = e.conform;
        const te = t ? byKey[nodeKey(t)] : null;
        if (!t || (te && !te.reference)) {
            continue;
        }
        const followsAnother = t.getFollowTarget && t.getFollowTarget();
        const ownWarning = isStrands(e.node) || exportGraft(e.node) || e.node.inherits("DzGeometryShellNode");
        if (e.type === "figure" && t.inherits("DzFigure") && !followsAnother && !ownWarning && geometryOf(t)) {
            if (!te) {
                const ref = { node: t, type: "figure", conform: null, parent: null, reference: true };
                byKey[nodeKey(t)] = ref;
                entries.push(ref);
            }
            continue;
        }
        if (!ownWarning) { // strands, geografts and shells warn when they are written
            warnings.push(e.node.getLabel() + ": exported without " + t.getLabel()
                + ", which it is fitted to; Blender imports it on its own");
        }
        e.conform = null; // also when its target is another one's reference: that is not written
    }
    for (let i = 0; i < entries.length; i++) {
        const e = entries[i];
        if (e.conform && !byKey[nodeKey(e.conform)]) {
            e.conform = null;
        }
        if (e.parent && (!byKey[nodeKey(e.parent)] || byKey[nodeKey(e.parent)].reference)) {
            e.parent = null;
        }
    }
    return entries;
}

// Object.fitted_to: at most this many rest-shape vertices of the figure, dense enough that a body morph dialled since
// moves some of them (tests/daz/attach_g9.dsa counts how many its test morph moves)
const FITTED_SAMPLES = 2048;

function fittedToOf(f, sliders, extra) {
    // Object.fitted_to (plan item 12.4) naming the reference figure of family item f (measured, not written): bone
    // centres as exportFigureData() reads them (pose sliders at 0) and evenly spaced vertices of its rest shape, and
    // the vertices `extra` (indices) lists too
    const node = f.entry.node;
    const nv = f.rest.length / 3;
    const centers = {};
    const saved = [];
    try {
        zeroPoseSliders(sliders, saved);
        sortedBones(node).forEach(function (b) { centers[String(b.getName())] = vec3(b.getOrigin()); });
    } finally {
        restorePose(saved);
    }
    const step = Math.max(1, Math.ceil(nv / FITTED_SAMPLES));
    const picked = {};
    for (let i = 0; i < nv; i += step) {
        picked[i] = true;
    }
    (extra || []).forEach(function (i) { if (i >= 0 && i < nv) { picked[i] = true; } });
    const samples = Object.keys(picked).map(Number).sort(function (a, b) { return a - b; }).map(function (i) {
        return [i, f.rest[i * 3], f.rest[i * 3 + 1], f.rest[i * 3 + 2]];
    });
    return { name: String(node.getName()), label: String(node.getLabel()), asset_url: assetUrl(node),
        vertex_count: nv, centers: centers, samples: samples };
}

function assignIds(entries) {
    const used = {};
    for (let i = 0; i < entries.length; i++) {
        let base = String(entries[i].node.getName()).replace(/[^A-Za-z0-9_.-]/g, "_") || "object";
        let id = base;
        for (let n = 2; used[id]; n++) {
            id = base + "-" + n;
        }
        used[id] = true;
        entries[i].id = id;
    }
}

// ---------------------------------------------------------------- morphs

function morphsOf(obj) {
    const list = [];
    for (let i = 0; i < obj.getNumModifiers(); i++) {
        const m = obj.getModifier(i);
        if (m.inherits("DzMorph")) {
            list.push(m);
        }
    }
    return list;
}

// ---------------------------------------------------------------- sculpts

// What Blender sent here as a morph (spec/FORMAT.md "Sculpts", root plan item 96). Its file is in the folder of the
// morphs the extension writes (dson.DEFAULT_AUTHOR); one whose deltas were replaced, or that came back with a saved
// scene, has no such file (platform-facts.md "Daz: loading what Blender wrote") but is in their property group
// (exporter.DEFAULT_GROUP); and one the user sent to a group of another name is noted on the figure by the loader.
const SCULPT_FILES = "/morphs/dazblenderbridge/";
const SCULPT_GROUP = "/Morphs/DazBlenderBridge";
const SCULPT_NOTE = "RopewaySculpts"; // a data item of the node, saved with the scene: "names", one a line

function notedSculpts(node) {
    const names = {};
    const item = node.findDataItem ? node.findDataItem(SCULPT_NOTE) : null;
    (item ? String(item.getSettings().getStringValue("names", "")).split("\n") : []).forEach(function (n) {
        if (n) { names[n] = true; }
    });
    return names;
}

function noteSculpt(node, name, group) {
    // for the loader: `name` is a morph Blender made, in the property group `group`
    const names = notedSculpts(node);
    if (group === SCULPT_GROUP || names[name]) {
        return;
    }
    names[name] = true;
    let item = node.findDataItem(SCULPT_NOTE);
    if (!item) {
        item = new DzSimpleElementData(SCULPT_NOTE, true);
        node.addDataItem(item);
    }
    item.getSettings().setStringValue("names", Object.keys(names).sort().join("\n"));
}

function isSculpt(m, noted) {
    // noted: notedSculpts() of its node
    return !!noted[String(m.getName())] || String(assetUrl(m) || "").toLowerCase().indexOf(SCULPT_FILES) >= 0
        || String(m.getValueControl().getPath()) === SCULPT_GROUP;
}

function makePoseDrivenTest() {
    // A property is pose-driven when an ERC link (or a follow link) leads, directly or through other properties,
    // to a transform channel of a node: such morphs are joint correctives (exported with their formulas).
    const transformNames = {};

    function isTransform(node, prop) {
        const key = nodeKey(node);
        if (!transformNames[key]) {
            const names = {};
            const getters = ["getXRotControl", "getYRotControl", "getZRotControl", "getXPosControl", "getYPosControl",
                "getZPosControl", "getXScaleControl", "getYScaleControl", "getZScaleControl", "getScaleControl"];
            for (let i = 0; i < getters.length; i++) {
                try {
                    const c = node[getters[i]]();
                    if (c) {
                        names[c.getName()] = true;
                    }
                } catch (e) {
                    // not a transform-bearing node
                }
            }
            transformNames[key] = names;
        }
        return !!transformNames[key][prop.getName()];
    }

    return makeDrivenTest(function (p) {
        const o = p.getOwner ? p.getOwner() : null;
        return !!(o && o.inherits && o.inherits("DzNode") && isTransform(o, p));
    });
}

function makeSliderDrivenTest(sliderIds) {
    // A property is slider-driven when it is one of the sliders (spec/FORMAT.md "Sliders"; sliderIds: control id ->
    // true) or an ERC, link or follow link leads to one, directly or through other properties.
    const driven = makeDrivenTest(function (p) { return !!sliderIds[controlIdOf(resolveProperty(p))]; });
    return function (prop) {
        return !!sliderIds[controlIdOf(resolveProperty(prop))] || driven(prop);
    };
}

function directDrivers(prop) {
    // the properties prop takes its value from: ERC links, a link, and the one it follows (projected morphs on fitted
    // items follow the figure's morph of the same name, JCMs included)
    const out = [];
    const n = prop.getNumControllers ? prop.getNumControllers() : 0;
    for (let i = 0; i < n; i++) {
        const c = prop.getController(i);
        if (c && c.getProperty) {
            out.push(c.getProperty());
        }
    }
    if (prop.isLinked && prop.isLinked() && prop.getLinkProperty) {
        out.push(prop.getLinkProperty());
    }
    if (prop.getFollowProperty) {
        out.push(prop.getFollowProperty());
    }
    return out.filter(function (p) { return !!p; });
}

function makeDrivenTest(isSource) {
    // test(prop): whether one of prop's direct drivers, or one of theirs, and so on, is a source (isSource(p)).
    const memo = {};

    function test(prop, depth) {
        if (depth > 16) {
            return false;
        }
        const owner = prop.getOwner ? prop.getOwner() : null;
        const key = (owner ? nodeKey(owner) : "?") + "|" + prop.getName();
        if (memo[key] !== undefined) {
            return memo[key];
        }
        memo[key] = false; // cycle guard
        let result = false;
        const drivers = directDrivers(prop);
        for (let i = 0; i < drivers.length && !result; i++) {
            result = isSource(drivers[i]) || test(drivers[i], depth + 1);
        }
        memo[key] = result;
        return result;
    }

    return function (prop) { return !!prop && test(prop, 0); };
}

function makeDriverKeys(keyOf) {
    // keys(prop): { key: true } for prop, its direct drivers, theirs, and so on, that keyOf(p) gives a key for. One
    // walk for all the keys, where makeDrivenTest() would walk once per key (shapeGroups()).
    const memo = {};

    function keys(prop, depth) {
        if (depth > 16) {
            return {};
        }
        const owner = prop.getOwner ? prop.getOwner() : null;
        const id = (owner ? nodeKey(owner) : "?") + "|" + prop.getName();
        if (memo[id] !== undefined) {
            return memo[id];
        }
        const out = {};
        memo[id] = out; // cycle guard: what a cycle adds is left out
        const own = keyOf(prop);
        if (own) {
            out[own] = true;
        }
        directDrivers(prop).forEach(function (p) {
            Object.keys(keys(p, depth + 1)).forEach(function (k) { out[k] = true; });
        });
        return out;
    }

    return function (prop) { return prop ? keys(prop, 0) : {}; };
}

function controlIdOf(prop) {
    // spec/FORMAT.md Control.id: <owner>:<property>
    const o = prop.getOwner ? prop.getOwner() : null;
    return (o ? String(o.getName()) : "?") + ":" + String(prop.getName());
}

function resolveProperty(prop) {
    // the property whose value prop shows: an alias's target, and through follow links the followed property (a
    // fitted figure's projected morph follows the figure's morph of the same name)
    if (prop.isAlias && prop.isAlias() && prop.getAliasTarget) {
        prop = prop.getAliasTarget();
    }
    for (let k = 0; k < 8 && followed(prop); k++) {
        prop = followed(prop);
    }
    return prop;
}

// ---------------------------------------------------------------- sliders (spec/FORMAT.md "Sliders")

function sliderGroupOf(path) {
    // the group a control is offered under in Send to Blender: /Pose Controls/Head/<group> for the face,
    // /Pose Controls/<group> for the body, /Actor/<group>/<subgroup> for the shape (plan item 21.1: Genesis 9's
    // /Actor/Head/Face, /Actor/People/Feminine, ...); null elsewhere
    const parts = String(path).split("/");
    if (parts.length < 3) {
        return null;
    }
    if (parts[1] === "Pose Controls") {
        return parts.slice(0, parts[2] === "Head" && parts.length > 3 ? 4 : 3).join("/");
    }
    return parts[1] === "Actor" ? parts.slice(0, Math.min(parts.length, 4)).join("/") : null;
}

function keySet(names) {
    // { name: true }
    const set = {};
    (names || []).forEach(function (n) { set[String(n)] = true; });
    return set;
}

function isShapeKey(key) {
    // a shape group's key (sliderGroupOf): its sliders are shape sliders (spec/FORMAT.md "Sliders", Control.shape)
    return String(key).indexOf("/Actor/") === 0;
}

function sliderCandidates(figure) {
    // the visible numeric properties of a figure node and of its morphs under /Pose Controls and /Actor:
    // [{ prop (resolved), id, label, group (its path), key (sliderGroupOf), shape (a shape group's) }]
    const out = [];
    const seen = {};
    function add(p) {
        if (!p || !p.getPath || (p.isHidden && p.isHidden()) || !p.inherits || !p.inherits("DzNumericProperty")) {
            return;
        }
        const path = String(p.getPath());
        const key = sliderGroupOf(path);
        if (!key) {
            return;
        }
        const r = resolveProperty(p);
        const id = controlIdOf(r);
        if (seen[id]) {
            return;
        }
        seen[id] = true;
        out.push({ prop: r, id: id, label: String(p.getLabel()), group: path, key: key, shape: isShapeKey(key) });
    }
    for (let i = 0; i < figure.getNumProperties(); i++) {
        add(figure.getProperty(i));
    }
    const geo = geometryOf(figure);
    if (geo) {
        morphsOf(geo.obj).forEach(function (m) { add(m.getValueControl()); });
    }
    return out;
}

function dforceMoves(entries) {
    return entries.filter(function (e) {
        return !e.reference && !isStrands(e.node) && !e.node.inherits("DzGeometryShellNode") && dforce.moves(e.node);
    }).map(function (e) { return e.node; });
}

function dforceItems(nodes) {
    // of what would be exported, the nodes a dForce simulation moves (the options dialog asks about them)
    return dforceMoves(collectEntries(gather(nodes && nodes.length ? nodes : Scene.getSelectedNodeList()).nodes, []));
}

function sliderGroups(nodes) {
    // the pose control groups of the figures that would be exported (not fitted to another one): [{ key, count }],
    // sorted; the shape groups are shapeGroups()'s
    const entries = collectEntries(gather(nodes && nodes.length ? nodes : Scene.getSelectedNodeList()).nodes, []);
    const counts = {};
    entries.forEach(function (e) {
        if (e.type === "figure" && !e.conform && !isStrands(e.node)) {
            sliderCandidates(e.node).forEach(function (c) {
                if (!c.shape) {
                    counts[c.key] = (counts[c.key] || 0) + 1;
                }
            });
        }
    });
    return Object.keys(counts).sort().map(function (k) { return { key: k, count: counts[k] }; });
}

const SHAPE_KEY_BYTES = 12; // a Blender shape key holds every vertex: 3 float32 each

function scaleHelperBones(bones, scaled) {
    // the bones Blender gives a scale helper when `scaled` (name -> true) get scale channels: those and the bones that
    // do not inherit scale under one (crates/dbb-format/src/sliders.rs scale_helpers); bones: [{ name, parent, inherits }]
    const by = {};
    bones.forEach(function (b) { by[b.name] = b; });
    const memo = {};
    function dynamic(name, depth) {
        const b = by[name];
        if (!b || depth > 256) {
            return false;
        }
        if (memo[name] === undefined) {
            memo[name] = !!scaled[name] || (b.inherits && !!b.parent && dynamic(b.parent, depth + 1));
        }
        return memo[name];
    }
    const out = {};
    bones.forEach(function (b) {
        if (scaled[b.name] || (!b.inherits && b.parent && dynamic(b.parent, 0))) {
            out[b.name] = true;
        }
    });
    return out;
}

function shapeGroups(nodes) {
    // the shape groups of the figures that would be exported (not fitted to another one), for Send to Blender's
    // dialog (plan item 21.1): [{ key, count, morphs, bytes, helpers }], sorted by key, only groups with a shape
    // control that moves something of the figure itself (the others act on fitted figures only and stay baked, as
    // exportPackage() leaves them). count: those controls; morphs: the shape keys they drive (the figure's and its
    // fitted figures' morphs with deltas); bytes: what those shape keys take in Blender; helpers: the helper bones
    // Blender adds for them (spec/FORMAT.md "Sliders"; the Blender importer's add_slider_helpers). A shape key or bone
    // that several groups drive counts in each. Fitted figures' projected morphs that Daz has not made yet are not
    // counted.
    const entries = collectEntries(gather(nodes && nodes.length ? nodes : Scene.getSelectedNodeList()).nodes, []);
    const byKey = {};
    entries.forEach(function (e) { byKey[nodeKey(e.node)] = e; });
    function rootOf(e) {
        for (let k = 0; e && e.conform && k < 8; k++) {
            e = byKey[nodeKey(e.conform)] || null;
        }
        return e;
    }
    const groups = {};
    function group(key) {
        if (!groups[key]) {
            groups[key] = { key: key, used: {}, morphs: 0, bytes: 0, piv: {}, off: {}, fig: 0 };
        }
        return groups[key];
    }
    entries.forEach(function (e) {
        if (e.type !== "figure" || e.conform || isStrands(e.node)) {
            return;
        }
        const keyOfId = {};
        sliderCandidates(e.node).forEach(function (c) {
            if (c.shape) {
                keyOfId[c.id] = c.key;
            }
        });
        if (!Object.keys(keyOfId).length) {
            return;
        }
        const driversOf = makeDriverKeys(function (p) {
            const id = controlIdOf(resolveProperty(p));
            return keyOfId[id] ? id : null;
        });
        const isPoseDriven = makePoseDrivenTest();
        const used = {};
        function groupsOf(prop, onlyUsed) {
            // the groups of the shape controls prop reads; onlyUsed: of those that move the figure itself, else they
            // are marked as such
            const out = {};
            Object.keys(driversOf(prop)).forEach(function (id) {
                if (onlyUsed && !used[id]) {
                    return;
                }
                if (!onlyUsed) {
                    used[id] = true;
                    group(keyOfId[id]).used[id] = true;
                }
                out[keyOfId[id]] = true;
            });
            return Object.keys(out).map(group);
        }
        function morphsOfEntry(f, onlyUsed) {
            const geo = f.node.inherits("DzGeometryShellNode") || isStrands(f.node) ? null : geometryOf(f.node);
            if (!geo) {
                return;
            }
            const nv = geo.mesh.getNumVertices();
            morphsOf(geo.obj).forEach(function (m) {
                const ctl = m.getValueControl();
                if (Object.keys(driversOf(ctl)).length && hasDeltas(m, nv)) {
                    groupsOf(ctl, onlyUsed).forEach(function (g) { g.morphs++; g.bytes += nv * SHAPE_KEY_BYTES; });
                }
            });
        }
        // the figure itself: its morphs, bone channels, centres, ends and scale; bone names qualified by the figure
        // (two figures of the same kind)
        morphsOfEntry(e, false);
        const fk = nodeKey(e.node) + "|";
        const bones = [];
        const scaled = {};
        let rootBones = 0;
        sortedBones(e.node).forEach(function (b) {
            const bone = fk + String(b.getName());
            const p = b.getNodeParent();
            const parent = p && p.inherits("DzBone") ? fk + String(p.getName()) : null;
            bones.push({ name: bone, parent: parent, inherits: !!b.inheritsScale() });
            rootBones += parent ? 0 : 1;
            CHANNEL_GETTERS.forEach(function (g) {
                const c = b[g[0]]();
                if (!c || !c.getNumControllers()) {
                    return;
                }
                const gs = groupsOf(c, false);
                if (!gs.length || isPoseDriven(c)) {
                    return; // a driven channel: the bone itself, no helper
                }
                gs.forEach(function (gr) {
                    if (g[1] !== "scale") {
                        gr.off[bone] = true;
                    } else if (g[2] === "general") {
                        (scaled[gr.key] = scaled[gr.key] || {})[bone] = true;
                    }
                });
            });
            PIVOT_GETTERS.forEach(function (g) {
                const c = b[g[0]] ? b[g[0]]() : null;
                if (c && c.getNumControllers && c.getNumControllers()) {
                    groupsOf(c, false).forEach(function (gr) { gr.piv[bone] = true; });
                }
            });
            END_GETTERS.forEach(function (g) {
                const c = b[g[0]] ? b[g[0]]() : null;
                if (c && c.getNumControllers && c.getNumControllers()) {
                    groupsOf(c, false); // no helper, but the control moves the figure
                }
            });
        });
        const fs = e.node.getScaleControl ? e.node.getScaleControl() : null;
        if (fs && fs.getNumControllers && fs.getNumControllers() && !isPoseDriven(fs)) {
            groupsOf(fs, false).forEach(function (gr) { gr.fig += rootBones; });
        }
        // the bones a group's scales give a scale helper: those it scales and those that do not inherit scale under one
        Object.keys(scaled).forEach(function (k) {
            Object.keys(scaleHelperBones(bones, scaled[k])).forEach(function (n) { groups[k].off[n] = true; });
        });
        // its fitted figures: the shape keys of the controls that move the figure
        entries.forEach(function (f) {
            if (f.conform && rootOf(f) === e) {
                morphsOfEntry(f, true);
            }
        });
    });
    return Object.keys(groups).sort().filter(function (k) { return Object.keys(groups[k].used).length; })
        .map(function (k) {
            const g = groups[k];
            return { key: k, count: Object.keys(g.used).length, morphs: g.morphs, bytes: g.bytes,
                helpers: 2 * Object.keys(g.piv).length + Object.keys(g.off).length + g.fig };
        });
}

function setRaw(prop, value, saved) {
    // sets a property's own value, unlocked for the moment; saved gets what restorePose() needs
    const raw = rawValue(prop);
    if (raw === value) {
        return;
    }
    const locked = prop.isLocked ? prop.isLocked() : false;
    if (locked) {
        prop.lock(false);
    }
    saved.push([prop, raw, locked]);
    change(prop, value);
}

function zeroPoseSliders(sliders, saved) {
    // the pose sliders' own values at 0, for measuring the rest shape and the skeleton; shape sliders stay at their
    // value (spec/FORMAT.md "Sliders"). sliders: control id -> { prop, shape, ... }; saved is for restorePose()
    Object.keys(sliders || {}).forEach(function (id) {
        if (!sliders[id].shape) {
            setRaw(sliders[id].prop, 0, saved);
        }
    });
}

// ---------------------------------------------------------------- keys the exporter must not leave behind

// setValue(v) keys the scene's current time, and setting the old value back leaves that key (measured in 6.26,
// tests/daz/probe_anim.dsa: 3 keys, then 4; a property without keys gets one too when the time is not 0,
// tests/daz/anim_g9.dsa); a new key changes a TCB curve around it. Every property exportPackage() changes, and what
// fitting clothing sets for a moment (dbb_import.js), goes through change(), which notes its keys first; finishKeys()
// puts them back.
let keyJournal = null;

function propKey(prop) {
    const o = prop.getOwner ? prop.getOwner() : null;
    return (o && o.elementID !== undefined ? String(o.elementID) : "") + ":" + String(prop.getName());
}

function keyList(prop) {
    const out = [];
    const n = prop.getNumKeys ? prop.getNumKeys() : 0;
    for (let i = 0; i < n; i++) {
        out.push([prop.getKeyTime(i), prop.getKeyValue(i)]);
    }
    return out;
}

function change(prop, value) {
    if (keyJournal && prop.getNumKeys) {
        const k = propKey(prop);
        if (!keyJournal.keys[k]) {
            keyJournal.keys[k] = { prop: prop, keys: keyList(prop) };
        }
    }
    prop.setValue(value);
}

function finishKeys(journal) {
    // every noted property's keys as they were: keys at new times deleted, changed key values set back
    let fixed = 0;
    Object.keys(journal.keys).forEach(function (k) {
        const prop = journal.keys[k].prop;
        const before = {};
        journal.keys[k].keys.forEach(function (key) { before[String(key[0])] = key[1]; });
        const locked = prop.isLocked ? prop.isLocked() : false;
        if (locked) {
            prop.lock(false);
        }
        try {
            for (let i = prop.getNumKeys() - 1; i >= 0; i--) {
                const t = prop.getKeyTime(i);
                if (!(String(t) in before)) {
                    prop.deleteKeys(new DzTimeRange(t, t));
                    fixed++;
                } else if (prop.getKeyValue(i) !== before[String(t)]) {
                    prop.setKeyValue(i, before[String(t)]);
                    fixed++;
                }
            }
        } finally {
            if (locked) {
                prop.lock(true);
            }
        }
    });
    return fixed;
}

// fn(), leaving no key behind that change() made.
function keepKeys(fn) {
    const journal = { keys: {} };
    const outer = keyJournal;
    keyJournal = journal;
    try {
        return fn();
    } finally {
        keyJournal = outer;
        finishKeys(journal);
    }
}

// ---------------------------------------------------------------- controls (spec/FORMAT.md "Controls")

const ERC_OPS = { 0: "add", 5: "add", 3: "multiply", 6: "spline" }; // DeltaAdd, Add, Multiply, Keyed
const ERC_INTERPOLATION = { 0: "linear", 1: "constant", 2: "tcb" };
const CHANNEL_GETTERS = [
    ["getXRotControl", "rotation", "x"], ["getYRotControl", "rotation", "y"], ["getZRotControl", "rotation", "z"],
    ["getXPosControl", "translation", "x"], ["getYPosControl", "translation", "y"], ["getZPosControl", "translation", "z"],
    ["getXScaleControl", "scale", "x"], ["getYScaleControl", "scale", "y"], ["getZScaleControl", "scale", "z"],
    ["getScaleControl", "scale", "general"],
];

function boneChannel(prop) {
    // { bone, channel, axis } when prop is a transform channel of a bone, else null
    const o = prop.getOwner ? prop.getOwner() : null;
    if (!o || !o.inherits || !o.inherits("DzBone")) {
        return null;
    }
    const name = String(prop.getName());
    for (let i = 0; i < CHANNEL_GETTERS.length; i++) {
        const c = o[CHANNEL_GETTERS[i][0]]();
        if (c && String(c.getName()) === name) {
            return { bone: String(o.getName()), channel: CHANNEL_GETTERS[i][1], axis: CHANNEL_GETTERS[i][2] };
        }
    }
    return null;
}

function followed(prop) {
    // the property `prop` takes its value from through Daz's follow link (a fitted figure's projected morph follows
    // the morph of the same name on the figure it is fitted to), or null when it has formulas of its own
    if (!prop.getFollowProperty || (prop.getNumControllers && prop.getNumControllers())) {
        return null;
    }
    return prop.getFollowProperty() || null;
}

const PIVOT_GETTERS = [["getOriginXControl", "x"], ["getOriginYControl", "y"], ["getOriginZControl", "z"]];
const END_GETTERS = [["getEndXControl", "x"], ["getEndYControl", "y"], ["getEndZControl", "z"]];
const CONSTANT_PART = 1e-6; // degrees or cm: a constant formula that adds no more than this to a channel adds nothing

function exportControls(figure, morphs, nv, warnings, ctx) {
    // The figure's morphs that the pose or the sliders drive (correctives and expression morphs), the bone channels
    // and joint centres its formulas drive, with every control they read, and the sliders (spec/FORMAT.md "Controls",
    // "Sliders"): { controls: [Control], driven: [DrivenChannel], offsets: [DrivenChannel], pivots: [DrivenPivot],
    // correctives: { morph name: control id }, kinds: { morph name: "corrective" or "expression" } }. Controls that
    // depend neither on the pose nor on a slider become constants at their current value; morphs that are then
    // constant are left out.
    // ctx.sliders: control id -> { prop, label, group } of the sliders (the root figure's; fitted figures read them).
    // ctx.fitted: a figure fitted to another (clothing, a geograft, Genesis 9 Mouth): only its own morphs (G9 Base
    // Shorts' body_cbs_thigh_z24n_l, which Genesis 9 does not have); its morphs that follow the target's of the same
    // name are not its own, unless the target has no such shape key (ctx.targetMorphs: name -> true, the target's
    // exported correctives and expression morphs; without it every following morph is left out). Its bones that the
    // target also has (ctx.targetBones: name -> true) follow the target's: no channels or centres (Genesis 9 Mouth's
    // tongue bones are its own).
    ctx = ctx || {};
    const fitted = !!ctx.fitted;
    const sliders = ctx.sliders || {};
    // a fitted figure's property named like a slider of the figure it is fitted to, with neither a formula nor a
    // follow link, reads as that slider: Daz evaluates the fitted figure's formulas with the slider and ignores the
    // property's own value (Genesis 9 Mouth's facs_ctrl_TongueTwist; tests/daz/probe_tongue.dsa)
    const standIn = {};
    const sliderIds = {};
    Object.keys(sliders).forEach(function (id) {
        sliderIds[id] = true;
        const s = sliders[id].prop;
        const owner = s.getOwner ? s.getOwner() : null;
        if (!fitted || !owner || !owner.inherits || !owner.inherits("DzFigure")) {
            return;
        }
        const p = figure.findProperty(String(s.getName()));
        if (p && controlIdOf(p) !== id && !(p.getNumControllers && p.getNumControllers())
            && !(p.getFollowProperty && p.getFollowProperty())) {
            standIn[controlIdOf(p)] = id;
            sliderIds[controlIdOf(p)] = true;
        }
    });
    const isPoseDriven = makePoseDrivenTest();
    const isSliderDriven = makeSliderDrivenTest(sliderIds);
    const controls = {};
    const label = String(figure.getLabel());
    const idOf = controlIdOf;

    function record(prop, id, value, clamped, inputs) {
        const lo = prop.getMin ? prop.getMin() : 0, hi = prop.getMax ? prop.getMax() : 0;
        const s = sliders[id];
        const out = { id: id, label: s ? s.label : String(prop.getLabel()),
            group: s ? s.group : String(prop.getPath ? prop.getPath() : ""), value: value, min: Math.min(lo, hi),
            max: Math.max(lo, hi), clamped: clamped, slider: !!s, inputs: inputs };
        if (s && s.shape) {
            out.shape = true;
        }
        return out;
    }
    function constant(prop, id) {
        return record(prop, id, prop.getValue(), false, []);
    }
    function visit(prop) {
        // a following property's value is the followed one's (same morph name, so the same control id)
        prop = resolveProperty(prop);
        if (standIn[controlIdOf(prop)]) {
            prop = sliders[standIn[controlIdOf(prop)]].prop;
        }
        const ch = boneChannel(prop);
        if (ch && ch.channel === "rotation") {
            return { bone: ch.bone, channel: "rotation", axis: ch.axis };
        }
        const id = idOf(prop);
        if (!(id in controls)) {
            if (ch) {
                note(warnings, label + ": " + id + " (a bone " + ch.channel + ") drives a formula; its current value is used");
                controls[id] = constant(prop, id);
            } else if (!isPoseDriven(prop) && !isSliderDriven(prop)) {
                controls[id] = constant(prop, id);
            } else {
                controls[id] = null; // cycle guard
                controls[id] = formulaOf(prop, id);
            }
        }
        return { control: id };
    }
    function formulaOf(prop, id) {
        const inputs = [];
        const n = prop.getNumControllers ? prop.getNumControllers() : 0;
        for (let i = 0; i < n; i++) {
            const c = prop.getController(i);
            if (!c || !c.inherits || !c.inherits("DzERCLink")) {
                note(warnings, label + ": " + id + ": controller " + (c ? c.className() : "null") + " not supported; left out");
                continue;
            }
            if (c.active === false) {
                continue;
            }
            const op = ERC_OPS[c.type];
            const src = c.getProperty ? c.getProperty() : null;
            if (!op || !src) {
                note(warnings, label + ": " + id + ": ERC type " + c.type + " not supported; left out");
                continue;
            }
            const inp = { op: op, source: visit(src) };
            if (op === "spline") {
                inp.keys = [];
                let tcb = false;
                for (let k = 0; k < c.getNumKeyValues(); k++) {
                    inp.keys.push([Number(c.getKey(k)), Number(c.getKeyValue(k))]);
                    tcb = tcb || c.getKeyParamT(k) !== 0 || c.getKeyParamC(k) !== 0 || c.getKeyParamB(k) !== 0;
                }
                inp.interpolation = ERC_INTERPOLATION[c.keyInterpolation] || "tcb";
                if (tcb) {
                    note(warnings, label + ": " + id + ": spline tension/continuity/bias other than 0 written as 0");
                }
            } else {
                inp.scalar = Number(c.scalar);
                inp.addend = Number(c.addend);
            }
            inputs.push(inp);
        }
        // a property with ERC links of its own that also follows another (Genesis 9 Mouth's facs_bs_TongueOut
        // follows Genesis 9's): Daz adds the followed property's change from its default (getFollowValue); without
        // links of its own visit() reads the followed property instead
        const fp = prop.getFollowProperty ? prop.getFollowProperty() : null;
        if (fp) {
            inputs.push({ op: "add", source: visit(fp), scalar: 1,
                addend: -Number(fp.getDefaultValue ? fp.getDefaultValue() : 0) });
        }
        if (prop.isLinked && prop.isLinked()) {
            note(warnings, label + ": " + id + " is linked to another property; the link is not exported");
        }
        return record(prop, id, rawValue(prop), !!(prop.isClamped && prop.isClamped()), inputs);
    }
    const constants = {};
    function constOf(id) {
        // the control's value when it is the same in every pose and for every slider value, else null
        // (spec/FORMAT.md "Controls"; a spline is taken to be live)
        if (id in constants) {
            return constants[id];
        }
        constants[id] = null;
        const c = controls[id];
        if (c.slider) {
            return null;
        }
        let base = c.value, factor = 1, live = false;
        c.inputs.forEach(function (inp) {
            const k = inp.source.control !== undefined ? constOf(inp.source.control) : null;
            if (k === null || inp.op === "spline") {
                live = true;
                return;
            }
            const v = inp.scalar * k + inp.addend;
            if (inp.op === "multiply") { factor *= v; } else { base += v; }
        });
        let v = factor === 0 ? 0 : (live ? null : base * factor);
        if (v !== null && c.clamped) {
            v = Math.min(Math.max(v, c.min), c.max);
        }
        constants[id] = v;
        return v;
    }
    const flags = {};
    function flagsOf(id) {
        // { slider, shape, bone }: whether the exported control is a slider or reads one, a shape slider or reads
        // one, and whether it reads a bone, directly or through other controls (spec/FORMAT.md rules 13 and 14 check
        // the same)
        if (flags[id]) {
            return flags[id];
        }
        flags[id] = { slider: false, shape: false, bone: false }; // cycle guard
        const c = controls[id];
        const f = { slider: !!(c && c.slider), shape: !!(c && c.shape), bone: false };
        (c ? c.inputs : []).forEach(function (inp) {
            if (inp.source.control !== undefined) {
                const s = flagsOf(inp.source.control);
                f.slider = f.slider || s.slider;
                f.shape = f.shape || s.shape;
                f.bone = f.bone || s.bone;
            } else {
                f.bone = true;
            }
        });
        flags[id] = f;
        return f;
    }

    const roots = [];
    const correctives = {};
    const kinds = {};
    const bases = {}; // expression morphs that read a shape slider: in the rest shape at their value (Morph.base)
    morphs.forEach(function (m) {
        const ctl = m.getValueControl();
        const name = String(m.getName());
        // a following morph is the target's unless the target has no shape key to follow (Genesis 9 Mouth's
        // facs_bs_TongueNarrow: Genesis 9's morph moves none of its vertices); then it reads the followed control
        if ((!isPoseDriven(ctl) && !isSliderDriven(ctl))
            || (fitted && followed(ctl) && (!ctx.targetMorphs || ctx.targetMorphs[name]))) {
            return;
        }
        const id = visit(ctl).control;
        if (constOf(id) !== null || !hasDeltas(m, nv)) {
            return;
        }
        correctives[name] = id;
        kinds[name] = flagsOf(id).slider ? "expression" : "corrective";
        if (flagsOf(id).shape) {
            bases[name] = true;
        }
        roots.push(id);
    });
    const driven = [];
    const offsets = [];
    const pivots = [];
    const scales = [];
    const targetBones = ctx.targetBones || {};
    function scaleChannel(c, bone, axis) {
        // a scale that a slider gives but not the pose: the general one a scale channel (spec/FORMAT.md "Sliders"),
        // a per-axis one stays at its value in BonePose (Genesis 9's shape controls have none)
        const where = bone === null ? "the figure's" : bone;
        if (!isSliderDriven(c) || isPoseDriven(c)) {
            return;
        }
        if (axis !== "general") {
            note(warnings, label + ": " + where + " scale " + axis + " follows a slider; its current value is used");
            return;
        }
        const id = idOf(c);
        controls[id] = null;
        controls[id] = formulaOf(c, id); // the whole scale: own value kept, unlike an offset channel's
        if (constOf(id) !== null || flagsOf(id).bone) {
            return;
        }
        scales.push({ bone: bone, control: id });
        roots.push(id);
    }
    sortedBones(figure).forEach(function (b) {
        const bone = String(b.getName());
        if (fitted && targetBones[bone]) {
            return;
        }
        CHANNEL_GETTERS.forEach(function (g) {
            const c = b[g[0]]();
            if (!c || !c.getNumControllers()) {
                return;
            }
            if (g[1] === "scale") {
                scaleChannel(c, bone, g[2]);
                return;
            }
            const pose = isPoseDriven(c);
            const live = pose || isSliderDriven(c);
            // a formula neither the pose nor a slider moves adds the same in every pose: left out when that is 0
            // (getValue() is the own value then; checked first, as most such channels add nothing)
            if (!live && Math.abs(c.getValue() - rawValue(c)) <= CONSTANT_PART) {
                return;
            }
            const id = idOf(c);
            controls[id] = null;
            controls[id] = formulaOf(c, id);
            const isDriven = pose || flagsOf(id).bone;
            if (fitted && isDriven) {
                return; // a fitted figure's own bones get the sliders' parts only
            }
            if (!isDriven) {
                // the slider's part, added to the user's own value (spec/FORMAT.md "Sliders")
                controls[id].value = 0;
                controls[id].clamped = false;
            }
            const k = constOf(id);
            if (k !== null) {
                // the same in every pose and for every slider value (Genesis 9's eyes turn by -3 and +3 degrees):
                // an offset channel with a constant control when it adds something, so that importers keep the
                // user's own part apart and a pose preset made from it holds that part only (plan item 17.2)
                if (isDriven || Math.abs(k) <= CONSTANT_PART) {
                    return;
                }
                controls[id] = record(c, id, k, false, []);
            }
            (isDriven ? driven : offsets).push({ bone: bone, channel: g[1], axis: g[2], control: id });
            roots.push(id);
        });
        PIVOT_GETTERS.forEach(function (g) {
            const p = b[g[0]] ? b[g[0]]() : null;
            if (!p || !p.getNumControllers || !p.getNumControllers() || !isSliderDriven(p)) {
                return;
            }
            // the control may read bones as well (Genesis 9 Mouth's tongue centres read body_cbs_head_x25p)
            const id = idOf(p);
            controls[id] = null;
            controls[id] = formulaOf(p, id);
            if (constOf(id) !== null) {
                return;
            }
            pivots.push({ bone: bone, axis: g[1], control: id });
            roots.push(id);
        });
        // ends a shape slider moves: written for plan item 21.2, they move no vertex (spec/FORMAT.md "Sliders")
        END_GETTERS.forEach(function (g) {
            const p = b[g[0]] ? b[g[0]]() : null;
            if (!p || !p.getNumControllers || !p.getNumControllers() || !isSliderDriven(p)) {
                return;
            }
            const id = idOf(p);
            controls[id] = null;
            controls[id] = formulaOf(p, id);
            if (constOf(id) !== null || !flagsOf(id).shape) {
                return;
            }
            pivots.push({ bone: bone, axis: g[1], control: id, point: "end" });
            roots.push(id);
        });
    });
    if (!fitted && figure.getScaleControl) {
        // the figure node's scale (13 of Genesis 9's shape controls), about the node's origin: Blender scales the
        // skeleton about the armature's origin, so a figure whose centre is elsewhere keeps the scale it has
        const fs = figure.getScaleControl();
        const o = figure.getOrigin ? vec3(figure.getOrigin()) : [0, 0, 0];
        const fsLive = fs && fs.getNumControllers && fs.getNumControllers() && isSliderDriven(fs) && !isPoseDriven(fs);
        if (fsLive && Math.abs(o[0]) + Math.abs(o[1]) + Math.abs(o[2]) > CONSTANT_PART) {
            note(warnings, label + ": the figure's scale follows a slider but its centre is not at its origin; "
                + "its current value is used");
        } else if (fs) {
            scaleChannel(fs, null, "general");
        }
        [["getXScaleControl", "x"], ["getYScaleControl", "y"], ["getZScaleControl", "z"]].forEach(function (g) {
            const c = figure[g[0]] ? figure[g[0]]() : null;
            if (c && c.getNumControllers && c.getNumControllers()) {
                scaleChannel(c, null, g[1]);
            }
        });
    }
    // only what the roots read
    const keep = {};
    const out = [];
    function reach(id) {
        if (keep[id] || !controls[id]) {
            return;
        }
        keep[id] = true;
        controls[id].inputs.forEach(function (inp) {
            if (inp.source.control !== undefined) {
                reach(inp.source.control);
            }
        });
        out.push(controls[id]);
    }
    roots.forEach(reach);
    // the sliders: pose sliders always; a shape slider only when something of this figure reads it (directly or
    // through other controls, pose sliders included): shape controls that act on fitted figures only stay baked
    // (Genesis 9's eyelash and toon-eye shapes, history.md "已答复" 29), `unused` for the caller to leave out of the
    // fitted figures' sliders
    const unused = [];
    if (!fitted) {
        const ids = Object.keys(sliders);
        ids.forEach(function (id) {
            if (!sliders[id].shape) {
                reach(visit(sliders[id].prop).control);
            }
        });
        ids.forEach(function (id) {
            if (sliders[id].shape && !keep[id]) {
                unused.push(id);
            }
        });
    }
    return { controls: out, driven: driven, offsets: offsets, pivots: pivots, scales: scales, correctives: correctives,
        kinds: kinds, bases: bases, unused: unused };
}

function readDeltas(morph, nv, cache) {
    const key = nodeKey(morph);
    if (cache[key]) {
        return cache[key];
    }
    const out = [];
    const d = morph.getDeltas();
    if (d) {
        if (d.usesDeferredLoading && d.usesDeferredLoading()) {
            d.loadDeltas();
        }
        const n = d.getNumDeltas();
        const at = {};
        // looked up once: finding the method on the wrapped object at every call took most of the time (plan item
        // 15.4 measured the same for getFloatWeight)
        const indexOf = d.getDeltaIndex, vecOf = d.getDeltaVec;
        for (let k = 0; k < n; k++) {
            const idx = indexOf.call(d, k);
            if (idx < 0 || idx >= nv) {
                continue;
            }
            const v = vecOf.call(d, k);
            if (at[idx] !== undefined) {
                const e = out[at[idx]];
                e[1] += v.x; e[2] += v.y; e[3] += v.z;
            } else {
                at[idx] = out.length;
                out.push([idx, v.x, v.y, v.z]);
            }
        }
    }
    cache[key] = out;
    return out;
}

function hasDeltas(morph, nv) {
    // whether readDeltas() would return any: one delta on a vertex of the mesh is enough
    const d = morph.getDeltas();
    if (!d) {
        return false;
    }
    if (d.usesDeferredLoading && d.usesDeferredLoading()) {
        d.loadDeltas();
    }
    const n = d.getNumDeltas();
    const indexOf = d.getDeltaIndex;
    for (let k = 0; k < n; k++) {
        const idx = indexOf.call(d, k);
        if (idx >= 0 && idx < nv) {
            return true;
        }
    }
    return false;
}

function readValues(family) {
    // every morph value of every object in the family, as evaluated (formulas included)
    return family.map(function (f) {
        return f.morphs.map(function (m) { return m.getValueControl().getValue(); });
    });
}

function rawValue(prop) {
    // the property's own value, without what controllers (ERC) add to it
    return prop.getRawValue ? prop.getRawValue() : prop.getValue();
}

const REST_CHANNELS = [
    ["getXRotControl", 0], ["getYRotControl", 0], ["getZRotControl", 0],
    ["getXPosControl", 0], ["getYPosControl", 0], ["getZPosControl", 0],
    ["getXScaleControl", 1], ["getYScaleControl", 1], ["getZScaleControl", 1], ["getScaleControl", 1],
];

function setRestChannels(node, saved) {
    // Puts one node's transform channels at their rest values (own values only), recording in saved what
    // restorePose() needs.
    REST_CHANNELS.forEach(function (ch) {
        const c = node[ch[0]] ? node[ch[0]]() : null;
        if (!c) {
            return;
        }
        const raw = rawValue(c);
        if (raw === ch[1]) {
            return;
        }
        const locked = c.isLocked ? c.isLocked() : false;
        if (locked) {
            c.lock(false);
        }
        saved.push([c, raw, locked]);
        change(c, ch[1]);
    });
}

function setRestPose(figure, saved) {
    // Puts the figure's bone channels at their rest values (own values only: what other properties drive through
    // ERC stays, e.g. Genesis 9's eye convergence), recording in saved what restorePose() needs. Fitted figures follow.
    if (!figure || !figure.inherits || !figure.inherits("DzFigure")) {
        return;
    }
    figure.getAllBones().forEach(function (b) { setRestChannels(b, saved); });
}

function setRestSliders(figure, saved) {
    // The figure's pose sliders at 0, which turn its bones through ERC; shape sliders stay. For restorePose().
    const sliders = {};
    sliderCandidates(figure).forEach(function (c) { sliders[c.id] = c; });
    zeroPoseSliders(sliders, saved);
}

function settle() {
    // Daz adds auto-follow (projected) morphs to fitted figures from its event loop, not when a value changes
    // (measured in 6.26: after load, Genesis 9's eye-look morphs reach the eyelashes only then)
    if (typeof processEvents === "function") {
        processEvents();
    }
}

function primeValue(prop, saved, seen, depth) {
    // Gives prop a non-zero value for priming: its own value 1 and, while a multiply link keeps it at 0, that link's
    // source too (recursively), unlocked for the moment: Genesis 9's per-bone factors are locked
    // (r_thigh:CTRLMD_N_ZRotate_n90 in body_cbs_thigh_x115n_z90n_r; setValue() leaves a locked one at 0, measured in
    // tests/daz/probe_prime_cbs.dsa). saved is for restorePose().
    const key = propKey(prop);
    if (seen[key] || depth > 4) {
        return;
    }
    seen[key] = true;
    setRaw(prop, 1, saved);
    if (prop.getValue() !== 0) {
        return;
    }
    const n = prop.getNumControllers ? prop.getNumControllers() : 0;
    for (let i = 0; i < n; i++) {
        const c = prop.getController(i);
        const src = c && c.inherits && c.inherits("DzERCLink") && c.active !== false && ERC_OPS[c.type] === "multiply"
            && c.getProperty ? c.getProperty() : null;
        if (src && src.getValue() === 0) {
            primeValue(src, saved, seen, depth + 1);
        }
    }
}

function primeAutoFollow(entries, opts, extra, ownOf) {
    // Lets Daz create the fitted figures' auto-follow morphs for every morph to export (as it does when a user dials
    // one) before the morph lists are read; values are put back. Followers then carry every projected morph.
    // extra: more morph names to prime on root figures (the correctives); ownOf: node key -> { name: true }, a fitted
    // figure's own correctives, primed on it so that a geograft on it gets them (the Toon Base Shorts graft on G9 Base
    // Shorts). Daz projects a morph only once its value is non-zero (measured 2026-12-06: Genesis 9's combined
    // corrective facs_cbs_EBR_NSR reaches the eyelashes only while facs_bs_NoseSneerRight, its factor, is non-zero
    // too), so primeValue() sets the factors as well.
    // All of them are set at once and the event loop runs once (plan item 15.4: a turn of the event loop per morph
    // took 12.6-13.3 s for Genesis 9 with 398 sliders); a morph the others hold at 0 (a subtracting link) gets a turn
    // of its own afterwards, as every morph had before.
    const wanted = {};
    (opts.morphs || []).concat(extra || []).forEach(function (n) { wanted[String(n)] = true; });
    settle();
    const saved = [];
    const seen = {};
    const primed = [];
    entries.forEach(function (e) {
        if (e.type !== "figure" || (e.conform && !(ownOf || {})[nodeKey(e.node)])) {
            return;
        }
        const own = e.conform ? ownOf[nodeKey(e.node)] : null;
        morphsOf(geometryOf(e.node).obj).forEach(function (m) {
            const ctl = m.getValueControl();
            if (own ? !own[String(m.getName())] : (!wanted[String(m.getName())] && !wanted[String(ctl.getLabel())])) {
                return;
            }
            primeValue(ctl, saved, seen, 0);
            primed.push(ctl);
        });
    });
    const alone = primed.filter(function (ctl) { return ctl.getValue() === 0; });
    if (saved.length) {
        settle();
        restorePose(saved);
    }
    alone.forEach(function (ctl) {
        const own = [];
        primeValue(ctl, own, {}, 0);
        if (own.length) {
            settle();
            restorePose(own);
        }
    });
    settle();
    return { primed: primed.length, alone: alone.length };
}

function restorePose(saved) {
    for (let i = saved.length - 1; i >= 0; i--) {
        saved[i][0].setValue(saved[i][1]);
        if (saved[i][2]) {
            saved[i][0].lock(true);
        }
    }
}

function processFamilyMorphs(family, opts, warnings, sliders, restOnly, zero) {
    // family: [{ entry, geo, morphs, rest(Float64Array), records: [], corr }], the root figure first, then its
    // followers; corr: what exportControls() found for that figure, or null; sliders: the root's (control id ->
    // { prop, ... }). Everything is measured with the root figure in its rest pose and the pose sliders at 0, so the
    // rest shape is what Daz shows with every bone channel and pose slider at 0 and the shape as it is (correctives
    // that are not exported at their rest values included) whatever the current pose and expression. Morph values are
    // switched to measure what each exported shape morph does (including morphs it drives through formulas); the pose
    // and the values are restored afterwards. Sets f.rest (rest shape) and f.records (Morph records). restOnly (a
    // pose update): the rest shape alone, the morphs a whole export would carry at 0 as there, and no records. zero
    // (a slider update): the pose controls set to 0 for the measuring instead of the sliders (every one that could be
    // a slider). A sculpt of Blender's that is on is always switched, asked for or not, and f.sculpts gets every one of
    // them with its value (spec/FORMAT.md "Sculpts"). family.asked: the names of the morphs asked for by name that are
    // there.
    sliders = sliders || {};
    zero = zero || sliders;
    const isPoseDriven = makePoseDrivenTest();
    const isSliderDriven = makeSliderDrivenTest(sliders);
    // the root's correctives and expression morphs; on followers also every follower's own (a geograft follows its
    // target's), with their kinds (the root's first); those that read a shape slider stay in the rest shape at their
    // value there, their `base` (spec/FORMAT.md "Sliders")
    const rootSet = {}, anySet = {}, kindOf = {}, basedSet = {};
    family.forEach(function (f, fi) {
        Object.keys(f.corr ? f.corr.correctives : {}).forEach(function (n) {
            anySet[n] = true;
            kindOf[n] = kindOf[n] || f.corr.kinds[n];
            if (f.corr.bases && f.corr.bases[n]) { basedSet[n] = true; }
            if (fi === 0) { rootSet[n] = true; }
        });
    });
    function exportedIn(fi, m) { return !!(fi === 0 ? rootSet : anySet)[String(m.getName())]; }
    function basedIn(fi, m) { return exportedIn(fi, m) && !!basedSet[String(m.getName())]; }
    const wantedNames = {};
    (opts.morphs || []).forEach(function (n) { wantedNames[String(n)] = true; });

    // which controls to switch: one per exported morph name, the root's own when it has one
    const toggles = [];
    const seenNames = {};
    const sculpts = []; // { family, name, ctl }
    family.forEach(function (f, fi) {
        const noted = notedSculpts(f.entry.node);
        f.morphs.forEach(function (m, mi) {
            const ctl = m.getValueControl();
            const name = String(m.getName());
            const sculpt = isSculpt(m, noted) && !isPoseDriven(ctl) && !isSliderDriven(ctl);
            if (sculpt) {
                sculpts.push({ family: fi, name: name, ctl: ctl });
            }
            const asked = !!(wantedNames[name] || wantedNames[String(ctl.getLabel())]);
            const wanted = asked || ((opts.activeMorphs || sculpt) && rawValue(ctl) !== 0);
            if (!wanted || seenNames[name]) {
                return;
            }
            if (isPoseDriven(ctl) || isSliderDriven(ctl)) {
                if (asked && !exportedIn(fi, m)) {
                    warnings.push(f.entry.node.getLabel() + ": morph " + name + " is driven by the pose or a slider "
                        + "but does not change with them here (or has no deltas); not exported");
                }
                return;
            }
            seenNames[name] = true;
            // raw value: a control that other properties also drive keeps their part in the rest shape
            toggles.push({ name: name, family: fi, index: mi, ctl: ctl, saved: rawValue(ctl), asked: asked,
                locked: sculpt && !!ctl.isLocked && ctl.isLocked() });
        });
    });
    family.asked = toggles.filter(function (t) { return t.asked; }).map(function (t) { return t.name; });
    const valueOf = {};
    toggles.forEach(function (t) { valueOf[t.name] = t.saved; });
    family.forEach(function (f, fi) {
        f.sculpts = sculpts.filter(function (s) { return s.family === fi; }).map(function (s) {
            return { name: s.name, value: valueOf[s.name] !== undefined ? valueOf[s.name] : rawValue(s.ctl) };
        });
    });
    const missing = Object.keys(wantedNames).filter(function (n) {
        return !family.some(function (f) {
            return f.morphs.some(function (m) { return String(m.getName()) === n || String(m.getValueControl().getLabel()) === n; });
        });
    });
    if (missing.length && !restOnly) {
        warnings.push("morphs not found: " + missing.join(", ") + " (check their names under Advanced)");
    }

    const deltaCache = {};
    const pose = [];
    try {
        setRestPose(family[0].entry.node, pose);
        zeroPoseSliders(zero, pose);
        toggles.forEach(function (t) {
            if (t.locked) {
                t.ctl.lock(false);
            }
            change(t.ctl, 0);
        });
        const v0 = readValues(family);

        // rest shape: base geometry plus every morph at its rest-pose value with the exported morphs at 0 (exported
        // correctives left out: their shape keys follow the pose; those that read a shape slider are in at their
        // value, their shape keys taking what the shape adds to it)
        family.forEach(function (f, fi) {
            const nv = f.rest.length / 3; // 0 for strands (no mesh)
            v0[fi].forEach(function (value, mi) {
                if (value === 0 || (exportedIn(fi, f.morphs[mi]) && !basedIn(fi, f.morphs[mi]))) {
                    return;
                }
                const deltas = readDeltas(f.morphs[mi], nv, deltaCache);
                for (let k = 0; k < deltas.length; k++) {
                    const d = deltas[k], o = d[0] * 3;
                    f.rest[o] += value * d[1]; f.rest[o + 1] += value * d[2]; f.rest[o + 2] += value * d[3];
                }
            });
        });

        // each exported morph: what changes, per object, when its control goes from 0 to 1
        (restOnly ? [] : toggles).forEach(function (t) {
            const ctl = t.ctl;
            let target = 1;
            if (ctl.getMax() < 1 && ctl.isClamped && ctl.isClamped()) {
                target = ctl.getMax() !== 0 ? ctl.getMax() : ctl.getMin();
            }
            change(ctl, target);
            const v1 = readValues(family);
            change(ctl, 0);
            const step = v1[t.family][t.index] - v0[t.family][t.index];
            if (Math.abs(step) < 1e-9) {
                warnings.push("morph " + t.name + " could not be changed (locked or limited); not exported");
                return;
            }
            family.forEach(function (f, fi) {
                const nv = f.rest.length / 3;
                const sum = {};
                let touched = false;
                v1[fi].forEach(function (value, mi) {
                    const dv = (value - v0[fi][mi]) / step;
                    if (Math.abs(dv) < 1e-12 || exportedIn(fi, f.morphs[mi])) {
                        return;
                    }
                    touched = true;
                    const deltas = readDeltas(f.morphs[mi], nv, deltaCache);
                    for (let k = 0; k < deltas.length; k++) {
                        const d = deltas[k];
                        const s = sum[d[0]] || (sum[d[0]] = [0, 0, 0]);
                        s[0] += dv * d[1]; s[1] += dv * d[2]; s[2] += dv * d[3];
                    }
                });
                const own = f.morphs.filter(function (m) { return String(m.getName()) === t.name; })[0] || null;
                if (!touched && !own) {
                    return;
                }
                const deltas = [];
                Object.keys(sum).map(Number).sort(function (a, b) { return a - b; }).forEach(function (idx) {
                    const s = sum[idx];
                    if (s[0] !== 0 || s[1] !== 0 || s[2] !== 0) {
                        deltas.push([idx, s[0], s[1], s[2]]);
                    }
                });
                const src = own || family[t.family].morphs[t.index];
                const sctl = src.getValueControl();
                f.records.push({
                    name: t.name,
                    label: String(sctl.getLabel()),
                    group: String(sctl.getPath ? sctl.getPath() : "") || "/Morphs",
                    kind: "shape",
                    value: t.saved,
                    min: Math.min(ctl.getMin(), ctl.getMax()),
                    max: Math.max(ctl.getMin(), ctl.getMax()),
                    source_url: assetUrl(src),
                    deltas: deltas,
                    control: null,
                });
            });
        });

        // correctives and expression morphs: their own deltas, driven by the object's own control; a fitted object's
        // morph without one follows the morph of the same name on the figure it is fitted to
        (restOnly ? [] : family).forEach(function (f, fi) {
            const nv = f.rest.length / 3;
            f.morphs.forEach(function (m, mi) {
                const name = String(m.getName());
                if (!exportedIn(fi, m)) {
                    return;
                }
                const deltas = readDeltas(m, nv, deltaCache);
                if (!deltas.length) {
                    return;
                }
                const ctl = m.getValueControl();
                const rec = {
                    name: name,
                    label: String(ctl.getLabel()),
                    group: String(ctl.getPath ? ctl.getPath() : "") || "/Morphs",
                    kind: kindOf[name] || "corrective",
                    value: rawValue(ctl),
                    min: Math.min(ctl.getMin(), ctl.getMax()),
                    max: Math.max(ctl.getMin(), ctl.getMax()),
                    source_url: assetUrl(m),
                    deltas: deltas.map(function (d) { return d.slice(); }),
                    control: f.corr && f.corr.correctives[name] !== undefined ? f.corr.correctives[name] : null,
                };
                if (basedIn(fi, m) && rec.kind === "expression") {
                    rec.base = v0[fi][mi];
                }
                f.records.push(rec);
            });
        });
    } finally {
        toggles.forEach(function (t) {
            t.ctl.setValue(t.saved);
            if (t.locked) {
                t.ctl.lock(true);
            }
        });
        restorePose(pose);
    }
    // the controls whose own values the shape morph records hold (sampleAnimation)
    family[0].shapeControls = restOnly ? [] : toggles.map(function (t) { return { name: t.name, ctl: t.ctl }; });
}

// ---------------------------------------------------------------- one object

function exportMaterials(shape, mesh, warnings, store) {
    const materials = [];
    for (let i = 0; i < shape.getNumMaterials(); i++) {
        const mat = shape.getMaterial(i);
        const props = {};
        for (let k = 0; k < mat.getNumProperties(); k++) {
            const p = mat.getProperty(k);
            let label = String(p.getLabel());
            if (props[label]) {
                label = label + " (" + p.getName() + ")";
            }
            let value = null;
            let image = null;
            try {
                if (p.inherits("DzFloatColorProperty")) {
                    const c = p.getFloatColorValue();
                    value = [c.red, c.green, c.blue];
                } else if (p.inherits("DzColorProperty")) {
                    // 8-bit colour properties: the package holds linear colours (SPEC 0.2, gamma 2.2 since 0.12)
                    const c = p.getColorValue();
                    value = [byteToLinear(c.red), byteToLinear(c.green), byteToLinear(c.blue)];
                } else if (p.inherits("DzBoolProperty")) {
                    value = !!p.getValue();
                } else if (p.inherits("DzEnumProperty")) {
                    value = String(p.getStringValue());
                } else if (p.inherits("DzNumericProperty")) {
                    value = Number(p.getValue());
                } else if (p.inherits("DzImageProperty")) {
                    value = "";
                } else if (p.getValue) {
                    const v = p.getValue();
                    value = typeof v === "number" || typeof v === "boolean" ? v : String(v === undefined || v === null ? "" : v);
                }
                if (typeof value === "number" && !isFinite(value)) {
                    value = 0;
                }
                const map = p.inherits("DzImageProperty") ? p.getValue() : (p.getMapValue ? p.getMapValue() : null);
                if (map && map.getFilename) {
                    image = store.pathOf(map);
                }
            } catch (e) {
                continue;
            }
            if (value === null) {
                continue;
            }
            props[label] = { value: value, image: image };
        }
        materials.push({
            name: String(mat.getName()),
            shader: String(mat.getMaterialName ? mat.getMaterialName() : mat.className()),
            properties: props,
        });
    }
    if (!materials.length) {
        warnings.push("no materials on " + (mesh || shape).getName());
        materials.push({ name: "Default", shader: "", properties: {} });
    }
    // material groups of the mesh -> index in the material list (none without a mesh: Strand-Based Hair)
    const groupToMaterial = [];
    for (let g = 0; mesh && g < mesh.getNumMaterialGroups(); g++) {
        const name = groupName(mesh.getMaterialGroup(g));
        let idx = materials.findIndex(function (m) { return m.name === name; });
        if (idx < 0) {
            idx = g < materials.length ? g : 0;
        }
        groupToMaterial.push(idx);
    }
    return { materials: materials, groupToMaterial: groupToMaterial };
}

function materialUVSets(shape) {
    // the UV set each material reads (its "UV Set" property, getActiveUVSet), or null; plan item 17.1
    const sets = [];
    for (let i = 0; shape && i < shape.getNumMaterials(); i++) {
        let uv = null;
        try {
            const mat = shape.getMaterial(i);
            uv = mat.getActiveUVSet ? mat.getActiveUVSet(shape) : null;
        } catch (e) {
            uv = null;
        }
        sets.push(uv || null);
    }
    return sets;
}

function uvCoords(uv) {
    const n = uv.getNumValues();
    const coords = new Array(n);
    const point = uv.getPnt2Vec;
    for (let i = 0; i < n; i++) {
        const p = point.call(uv, i);
        coords[i] = [p.x, p.y];
    }
    return coords;
}

function uvSetName(uv) {
    return String(uv.getLabel() || uv.getName() || "UV");
}

function exportMesh(geo, rest, groupToMaterial, warnings) {
    const mesh = geo.mesh;
    const nv = mesh.getNumVertices();
    const vertices = new Array(nv);
    for (let i = 0; i < nv; i++) {
        vertices[i] = [rest[i * 3], rest[i * 3 + 1], rest[i * 3 + 2]];
    }
    const faceGroups = [];
    for (let g = 0; g < mesh.getNumFaceGroups(); g++) {
        faceGroups.push(groupName(mesh.getFaceGroup(g)));
    }
    if (!faceGroups.length) {
        faceGroups.push("default");
    }
    const uvs = mesh.getUVs();
    const hasUV = !!uvs && uvs.getNumValues() > 0;
    const nf = mesh.getNumFacets();
    const faces = new Array(nf);
    const fgi = new Array(nf);
    const fmi = new Array(nf);
    const fuv = hasUV ? new Array(nf) : null;
    const facet = mesh.getFacet; // methods looked up once in loops over the mesh (see exportFigureData)
    for (let i = 0; i < nf; i++) {
        const f = facet.call(mesh, i);
        const quad = f.vertIdx4 >= 0 && f.vertIdx4 !== f.vertIdx3;
        faces[i] = quad ? [f.vertIdx1, f.vertIdx2, f.vertIdx3, f.vertIdx4] : [f.vertIdx1, f.vertIdx2, f.vertIdx3];
        fgi[i] = f.faceGroupIndex >= 0 && f.faceGroupIndex < faceGroups.length ? f.faceGroupIndex : 0;
        const mg = f.materialIndex;
        fmi[i] = mg >= 0 && mg < groupToMaterial.length ? groupToMaterial[mg] : 0;
        if (fuv) {
            fuv[i] = quad ? [f.uvwIdx1, f.uvwIdx2, f.uvwIdx3, f.uvwIdx4] : [f.uvwIdx1, f.uvwIdx2, f.uvwIdx3];
        }
    }
    const uvSets = [];
    let activeUV = null;
    if (hasUV) {
        // the geometry's default set first (the facets' uvwIdx index it), then the others the materials read, each
        // corner's value through getMapIndex (measured on Genesis 3 Female: tests/daz/probe_uvsets.dsa)
        uvSets.push({ name: uvSetName(uvs), coords: uvCoords(uvs), face_indices: fuv, set: uvs });
        const byMaterial = materialUVSets(geo.shape).map(function (uv) {
            if (!uv || uv === uvs) {
                return uvSets[0].name;
            }
            const name = uvSetName(uv);
            const known = uvSets.find(function (s) { return s.name === name; });
            if (known) {
                if (known.set !== uv && !known.warned) {
                    known.warned = true;
                    warnings.push(mesh.getName() + ": two UV sets named " + name + "; materials read the first");
                }
                return name;
            }
            const mapIndex = uv.getMapIndex;
            const corners = new Array(nf);
            for (let i = 0; i < nf; i++) {
                corners[i] = faces[i].map(function (v) { return mapIndex.call(uv, v, i); });
            }
            uvSets.push({ name: name, coords: uvCoords(uv), face_indices: corners, set: uv });
            return name;
        });
        // the active set is the one most faces read (the default on a tie): what Blender shows and bakes by default
        const faceCount = {};
        for (let i = 0; i < nf; i++) {
            const name = fmi[i] < byMaterial.length ? byMaterial[fmi[i]] : uvSets[0].name;
            faceCount[name] = (faceCount[name] || 0) + 1;
        }
        activeUV = uvSets[0].name;
        uvSets.forEach(function (s) {
            if ((faceCount[s.name] || 0) > (faceCount[activeUV] || 0)) {
                activeUV = s.name;
            }
        });
        uvSets.forEach(function (s) {
            delete s.set;
            delete s.warned;
        });
    }
    let subdView = 0, subdRender = 0;
    try {
        const lod = geo.shape.getLODControl ? geo.shape.getLODControl() : null;
        const high = lod ? lod.getValue() !== 0 : false;
        const active = geo.shape.isSubDivisionActive ? geo.shape.isSubDivisionActive() : high;
        if (high && active) {
            subdView = geo.shape.getSubDDrawLevel();
            subdRender = geo.shape.getSubDRenderLevel();
        }
    } catch (e) {
        // no SubD on this shape
    }
    return {
        vertex_count: nv,
        vertices: vertices,
        faces: faces,
        face_groups: faceGroups,
        face_group_indices: fgi,
        face_materials: fmi,
        uv_sets: uvSets,
        active_uv_set: activeUV,
        subd_viewport_level: subdView,
        subd_render_level: subdRender,
    };
}

function sortedBones(figure) {
    const bones = figure.getAllBones();
    const byName = {};
    bones.forEach(function (b) { byName[b.getName()] = b; });
    const out = [];
    const done = {};
    function visit(b) {
        const n = b.getName();
        if (done[n]) {
            return;
        }
        const p = b.getNodeParent();
        if (p && p.inherits("DzBone") && byName[p.getName()]) {
            visit(p);
        }
        done[n] = true;
        out.push(b);
    }
    bones.forEach(visit);
    return out;
}

function exportFigureData(node, nv, warnings, sliders, noWeights) {
    // sliders: the root figure's (control id -> { prop, ... }); centres and end points are read with the pose sliders
    // at 0 and the shape sliders as they are, the pose as Daz shows it (spec/FORMAT.md "Sliders"); noWeights (a pose
    // update): the skinning method without weights
    const bones = sortedBones(node);
    const skeleton = [];
    const pose = [];
    const atZero = {};
    const saved = [];
    try {
        zeroPoseSliders(sliders, saved);
        bones.forEach(function (b) { atZero[b.getName()] = [vec3(b.getOrigin()), vec3(b.getEndPoint())]; });
    } finally {
        restorePose(saved);
    }
    bones.forEach(function (b) {
        const p = b.getNodeParent();
        const bone = {
            name: String(b.getName()),
            label: String(b.getLabel()),
            parent: p && p.inherits("DzBone") ? String(p.getName()) : null,
            center: atZero[b.getName()][0],
            end: atZero[b.getName()][1],
            orientation: quatHamilton(b.getOrientation()),
            rotation_order: String(b.getRotationOrder()),
            inherits_scale: !!b.inheritsScale(),
        };
        // the rotation channels limited on this instance ("Limits On" is the scene's, not the asset's; plan item 17.3)
        const limits = {};
        [["x", b.getXRotControl()], ["y", b.getYRotControl()], ["z", b.getZRotControl()]].forEach(function (a) {
            if (a[1].isClamped()) {
                limits[a[0]] = [a[1].getMin(), a[1].getMax()];
            }
        });
        if (Object.keys(limits).length) {
            bone.rotation_limits = limits;
        }
        skeleton.push(bone);
        pose.push({
            bone: String(b.getName()),
            rotation: [b.getXRotControl().getValue(), b.getYRotControl().getValue(), b.getZRotControl().getValue()],
            translation: [b.getXPosControl().getValue(), b.getYPosControl().getValue(), b.getZPosControl().getValue()],
            scale: [b.getXScaleControl().getValue(), b.getYScaleControl().getValue(), b.getZScaleControl().getValue()],
            general_scale: b.getScaleControl().getValue(),
            world_matrix: restWorldMatrix(b),
        });
    });
    const skin = { method: "linear", weights: {} };
    let tw = 0; // time spent reading skin weights (plan item 15.4)
    const binding = node.getSkinBinding ? node.getSkinBinding() : null;
    if (binding) {
        const mode = binding.getBindingMode();
        if (mode === binding.Blended) {
            skin.method = "blended";
        } else {
            skin.method = binding.getGeneralMapMode() === binding.DualQuat ? "dual_quaternion" : "linear";
        }
        if (mode === binding.Local && !noWeights) {
            warnings.push(node.getLabel() + ": local (TriAx) weight maps are not supported");
        }
        const names = {};
        skeleton.forEach(function (b) { names[b.name] = true; });
        tw = Date.now();
        for (let i = 0; i < (noWeights ? 0 : binding.getNumBoneBindings()); i++) {
            const bb = binding.getBoneBinding(i);
            const bone = bb.getBone();
            const map = bb.getWeights();
            if (!bone || !map || !names[bone.getName()]) {
                continue;
            }
            const n = Math.min(map.getNumWeights(), nv);
            const list = [];
            // looked up once: looking the method up on every call took about 3/4 of the time (plan item 15.4,
            // tests/daz/probe_weights.dsa)
            const weightOf = map.getFloatWeight;
            for (let k = 0; k < n; k++) {
                const w = weightOf.call(map, k);
                if (w > 0) {
                    list.push([k, w > 1 ? 1 : w]);
                }
            }
            if (list.length) {
                skin.weights[String(bone.getName())] = list;
            }
        }
        tw = Date.now() - tw;
    } else if (!noWeights) {
        warnings.push(node.getLabel() + ": figure without a skin binding");
    }
    return { skeleton: skeleton, pose: pose, skin: skin, weightsMs: tw };
}

function intList(v) {
    // DzIntArray, QVariantList or JS array -> JS array of numbers
    if (!v) {
        return [];
    }
    if (Array.isArray(v)) {
        return v.map(Number);
    }
    const out = [];
    const n = typeof v.length === "number" ? v.length : v.count();
    for (let i = 0; i < n; i++) {
        out.push(Number(v.at ? v.at(i) : v[i]));
    }
    return out;
}

function exportGraft(node) {
    // SPEC "Geografts": the vertices Daz welds to the target and the target faces it hides, or null
    if (!node.isGraftFollowing || !node.isGraftFollowing()) {
        return null;
    }
    const pairs = [];
    for (let i = 0; i < node.getNumWeldPoints(); i++) {
        pairs.push([node.getFollowerWeldIndex(i), node.getFollowTargetWeldIndex(i)]);
    }
    pairs.sort(function (a, b) { return a[0] - b[0]; });
    const hidden = intList(node.getFollowTargetHiddenFaces());
    hidden.sort(function (a, b) { return a - b; });
    return { vertex_pairs: pairs, hidden_faces: hidden };
}

// ---------------------------------------------------------------- hidden things

function noteHidden(node, record) {
    // What Daz Studio does not show, and why does not matter (spec/FORMAT.md "Hidden things"): isVisible() knows the
    // hidden groups around a node, the other two switches are its own and its groups'.
    const off = !node.isVisible();
    if (off || !node.isVisibleInViewport()) {
        record.hidden_viewport = true;
    }
    if (off || !node.isVisibleInRender()) {
        record.hidden_render = true;
    }
}

function noteHiddenFaces(node, geo, record) {
    // The faces of the base mesh Daz Studio leaves out: those of hidden bones and those hidden in the Geometry Editor.
    // Daz marks them on a copy: on the figure's own mesh the marks would stay.
    const bones = node.getAllBones ? node.getAllBones() : [];
    if (!geo.mesh.hasHiddenFacets() && bones.every(function (b) { return b.isVisible() && b.isVisibleInRender(); })) {
        return;
    }
    function marked(isRender) {
        const copy = geo.mesh.makeCopy();
        geo.shape.setFacetsForNodeVisibility(node, copy, isRender);
        const faces = [];
        for (let i = 0; i < copy.getNumFacets(); i++) {
            if (copy.isFacetHidden(i)) {
                faces.push(i);
            }
        }
        return faces;
    }
    const always = marked(false);
    const known = {};
    always.forEach(function (i) { known[i] = true; });
    const rendered = marked(true).filter(function (i) { return !known[i]; });
    if (always.length) {
        record.hidden_faces = always;
    }
    if (rendered.length) {
        record.hidden_faces_render = rendered;
    }
}

// ---------------------------------------------------------------- shells

function exportShell(node, materials, idOf, warnings) {
    // A geometry shell (FORMAT.md "Shells"): the target's deformed mesh, pushed out along its normals by the shell's own
    // push modifier "Offset", without the target material groups and face groups the shell hides. Null when its target
    // is not exported.
    const target = node.getTarget();
    const tid = target ? idOf[nodeKey(target)] : null;
    if (!tid) {
        warnings.push(node.getLabel() + ": shell exported without its target " + (target ? target.getLabel() : "(none)")
            + "; not drawn");
        return null;
    }
    const obj = node.getObject();
    let offset = 0;
    for (let i = 0; i < obj.getNumModifiers(); i++) {
        const m = obj.getModifier(i);
        if (m.inherits("DzPushModifier")) {
            offset += m.getValueControl().getValue();
        }
    }
    const names = String(node.getTargetPushModifierNames() || "").split(/[,;\n]/).map(function (s) { return s.trim(); })
        .filter(function (s) { return s; });
    const tobj = target.getObject();
    for (let i = 0; i < tobj.getNumModifiers(); i++) {
        const m = tobj.getModifier(i);
        if (m.inherits("DzPushModifier") && names.indexOf(String(m.getName())) >= 0 && m.getValueControl().getValue() !== 0) {
            warnings.push(node.getLabel() + ": target push modifier " + m.getName() + " is not exported (value "
                + m.getValueControl().getValue() + ")");
        }
    }
    const tshape = tobj.getCurrentShape();
    const map = [];
    for (let k = 0; k < tshape.getNumMaterials(); k++) {
        const name = String(tshape.getMaterial(k).getName());
        const vis = node.findMaterialGroupVisibilityControl(name);
        const idx = materials.findIndex(function (m) { return m.name === name; });
        if (idx < 0) {
            warnings.push(node.getLabel() + ": no shell surface for " + target.getLabel() + "'s " + name + "; hidden");
        }
        map.push(idx >= 0 && (!vis || vis.getValue()) ? idx : null);
    }
    // one entry per face group of the target's Mesh.face_groups (exportMesh writes "default" when it has none)
    const tmesh = tshape.getGeometry();
    const groups = [];
    for (let g = 0; g < tmesh.getNumFaceGroups(); g++) {
        const vis = node.findFacetGroupVisibilityControl(groupName(tmesh.getFaceGroup(g)));
        groups.push(!vis || !!vis.getValue());
    }
    return { target: tid, offset: offset, materials: map, face_groups: groups.length ? groups : [true] };
}

// ---------------------------------------------------------------- strands

const STRAND_DIR = "strands";

function renderHairGenerator(node) {
    // dForce hair: the generator that makes the render strands ("dForce Render Hair Generator"), or null
    const obj = node.getObject ? node.getObject() : null;
    if (!obj || !node.inherits("DzFigure")) {
        return null;
    }
    for (let i = 0; i < obj.getNumModifiers(); i++) {
        const m = obj.getModifier(i);
        if (m.inherits("DzDForceHairGenerationModifier") && m.getGeneratesForRender && m.getGeneratesForRender()) {
            const geo = geometryOf(node);
            return geo && geo.mesh.getNumPolylines && geo.mesh.getNumPolylines() > 0 ? m : null;
        }
    }
    return null;
}

function isStrands(node) {
    // hair written as strands: dForce hair with a render generator, or Strand-Based Hair
    return node.inherits("DzStrandHairNode") || !!renderHairGenerator(node);
}

function strandShape(node) {
    // { obj, shape, mesh: null } of Strand-Based Hair (no shape geometry), for its materials
    const obj = node.getObject ? node.getObject() : null;
    const shape = obj ? obj.getCurrentShape() : null;
    return shape ? { obj: obj, shape: shape, mesh: null } : null;
}

function writeBinary(path, buffers) {
    // DzFile.writeBytes takes an ArrayBuffer (a typed array writes nothing; measured in DS 6.26)
    const f = new DzFile(path);
    if (!f.open(DzFile.WriteOnly | DzFile.Truncate)) {
        throw new Error("cannot write " + path);
    }
    try {
        buffers.forEach(function (b) {
            if (f.writeBytes(b) !== b.byteLength) {
                throw new Error("short write to " + path);
            }
        });
    } finally {
        f.close();
    }
}

const SBH_LINE_SIDES = 1; // Strand-Based Hair caches polylines with 0 or 1 render line sides, nothing with 3 (DS 6.26)

function exportStrands(node, root, folder, id, mats, surface, warnings) {
    // Hair as the strands Daz renders (FORMAT.md "Strands"), with the hair's root figure in its rest pose and morphs at
    // their values: dForce hair with its render generator's "Preview PR Hairs" on; Strand-Based Hair with "Preview PR
    // Hairs" on and polylines (SBH_LINE_SIDES). Everything switched is put back afterwards.
    // mats: exportMaterials() of the hair; the strands' material groups are matched to it by name.
    const obj = node.getObject();
    const sbh = node.inherits("DzStrandHairNode");
    const preview = sbh ? null : renderHairGenerator(node).getPreviewRenderHairsControl();
    const was = sbh ? !!node.getPreviewPreRenderHairs() : !!preview.getValue();
    const sides = sbh ? node.getRenderLineTessellationSides() : null;
    const pose = [];
    let n = 0, total = 0;
    try {
        setRestPose(root, pose);
        settle();
        if (sbh) {
            node.setPreviewPreRenderHairs(true);
            node.setRenderLineTessellationSides(SBH_LINE_SIDES);
            settle(); // Strand-Based Hair rebuilds its render lines from the event loop (none read before it runs)
        } else if (!was) {
            change(preview, true);
        }
        obj.forceCacheUpdate(node, false);
        const c = obj.getCachedGeom();
        if (!c || !c.getNumPolylines || c.getNumPolylines() === 0) {
            throw new Error(node.getLabel() + ": Daz gave no strands to read");
        }
        const groupToMaterial = [];
        for (let g = 0; g < c.getNumMaterialGroups(); g++) {
            const name = groupName(c.getMaterialGroup(g));
            const idx = mats.materials.findIndex(function (m) { return m.name === name; });
            groupToMaterial.push(idx >= 0 ? idx : (g < mats.groupToMaterial.length ? mats.groupToMaterial[g] : 0));
        }
        n = c.getNumPolylines();
        const counts = new Uint32Array(n);
        const matIndex = new Uint32Array(n);
        const lists = new Array(n);
        for (let i = 0; i < n; i++) {
            const idx = c.getPolylineVertexIndices(i);
            lists[i] = idx;
            counts[i] = idx.length;
            total += idx.length;
            const g = c.getPolylineMaterialGroupIndex(i);
            matIndex[i] = g >= 0 && g < groupToMaterial.length ? groupToMaterial[g] : 0;
        }
        const pts = new Float32Array(total * 3);
        let o = 0;
        for (let i = 0; i < n; i++) {
            const idx = lists[i];
            for (let j = 0; j < idx.length; j++) {
                const p = c.getVertex(idx[j]);
                pts[o++] = p.x; pts[o++] = p.y; pts[o++] = p.z;
            }
        }
        const dir = new DzDir(folder);
        if (!new DzDir(folder + "/" + STRAND_DIR).exists() && !dir.mkpath(folder + "/" + STRAND_DIR)) {
            throw noFolder(folder + "/" + STRAND_DIR);
        }
        writeBinary(folder + "/" + STRAND_DIR + "/" + id + ".bin", [counts.buffer, matIndex.buffer, pts.buffer]);
    } finally {
        if (sbh) {
            node.setRenderLineTessellationSides(sides);
            node.setPreviewPreRenderHairs(was);
        } else if (!was) {
            preview.setValue(false);
        }
        restorePose(pose);
    }
    if (!surface) {
        warnings.push(node.getLabel() + ": strands exported without the figure they follow; they will not move");
    }
    return { file: STRAND_DIR + "/" + id + ".bin", strand_count: n, point_count: total, surface: surface || null };
}

const HD_DIR = "hd";
const HD_MAX_LEVEL = 4; // FORMAT.md "HD shapes": levels 1 to 4

function hdLevel(obj) {
    // the deepest level that an HD morph which is on (value not 0) has detail at; 0 when none is on
    let level = 0;
    for (let i = 0; i < obj.getNumModifiers(); i++) {
        const m = obj.getModifier(i);
        const d = m.inherits("DzMorph") ? m.getDeltas() : null;
        if (!d || !d.getHDUrl || !String(d.getHDUrl() || "") || m.getValueControl().getValue() === 0) {
            continue;
        }
        level = Math.max(level, d.getMaxFacetVertexLevel ? d.getMaxFacetVertexLevel() : 0);
    }
    return Math.min(level, HD_MAX_LEVEL);
}

function subdVertexCount(faces, nv, level) {
    // vertices of a quad mesh after `level` Catmull-Clark steps (crates/dbb-format/src/subd.rs counts())
    const seen = {};
    let ne = 0;
    faces.forEach(function (f) {
        for (let k = 0; k < 4; k++) {
            const a = f[k], b = f[(k + 1) & 3];
            const key = a < b ? a * nv + b : b * nv + a;
            if (!seen[key]) {
                seen[key] = true;
                ne++;
            }
        }
    });
    let v = nv, n = faces.length, e = ne;
    for (let l = 0; l < level; l++) {
        const v2 = v + n + e;
        e = 4 * n + 2 * e;
        n = 4 * n;
        v = v2;
    }
    return v;
}

function inverseAffine(m) {
    // inverse of a 4x4 row-major affine matrix (column vectors)
    const a = m[0][0], b = m[0][1], c = m[0][2], d = m[1][0], e = m[1][1], f = m[1][2];
    const g = m[2][0], h = m[2][1], k = m[2][2];
    const A = e * k - f * h, B = f * g - d * k, C = d * h - e * g;
    const det = a * A + b * B + c * C;
    const r = [
        [A / det, (c * h - b * k) / det, (b * f - c * e) / det],
        [B / det, (a * k - c * g) / det, (c * d - a * f) / det],
        [C / det, (b * g - a * h) / det, (a * e - b * d) / det],
    ];
    return r.map(function (row) {
        return [row[0], row[1], row[2], -(row[0] * m[0][3] + row[1] * m[1][3] + row[2] * m[2][3])];
    });
}

function isIdentity(m) {
    for (let i = 0; i < 3; i++) {
        for (let j = 0; j < 4; j++) {
            if (Math.abs(m[i][j] - (i === j ? 1 : 0)) > 1e-12) {
                return false;
            }
        }
    }
    return true;
}

function exportHD(node, root, folder, id, mesh, worldMatrix, warnings, sliders) {
    // The subdivided shape Daz shows at High Resolution (FORMAT.md "HD shapes"): the root figure in its rest pose, the
    // sliders (the root's: control id -> { prop, ... }) at 0 like the rest shape, morphs at their values, at the
    // deepest level of an HD morph that is on. Daz subdivides its cached mesh only from the
    // event loop after the level changed (measured in 6.26, tests/daz/probe_hd2.dsa). The cached mesh is in world
    // space; worldMatrix (the record's world_matrix) takes it back to the space of Mesh.vertices. Returns the HD record,
    // or null when no HD morph is on. The shape's resolution and SubD levels and the pose are put back afterwards.
    const geo = geometryOf(node);
    const level = geo ? hdLevel(geo.obj) : 0;
    if (!level) {
        return null;
    }
    if (mesh.faces.some(function (f) { return f.length !== 4; })) {
        warnings.push(node.getLabel() + ": HD shape not exported (only meshes made of quads have one)");
        return null;
    }
    const want = subdVertexCount(mesh.faces, mesh.vertex_count, level);
    const obj = geo.obj;
    const lod = geo.shape.getLODControl();
    const view = geo.shape.getSubDLevelControl();
    // own values: something adds to Genesis 9's SubD levels through ERC (restoring getValue() raised its render
    // level from 3 to 4, measured in 6.26)
    const was = [rawValue(lod), rawValue(view)];
    const pose = [];
    let n = 0;
    try {
        setRestPose(root, pose);
        zeroPoseSliders(sliders, pose);
        change(lod, 1); // "High Resolution"
        change(view, level);
        obj.forceCacheUpdate(node, false);
        settle();
        const c = obj.getCachedGeom();
        n = c ? c.getNumVertices() : 0;
        if (n !== want) {
            warnings.push(node.getLabel() + ": HD shape not exported (Daz gave " + n + " vertices at level " + level
                + ", expected " + want + ")");
            return null;
        }
        const back = isIdentity(worldMatrix) ? null : inverseAffine(worldMatrix);
        const pts = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) {
            const p = c.getVertex(i);
            if (back) {
                pts[i * 3] = back[0][0] * p.x + back[0][1] * p.y + back[0][2] * p.z + back[0][3];
                pts[i * 3 + 1] = back[1][0] * p.x + back[1][1] * p.y + back[1][2] * p.z + back[1][3];
                pts[i * 3 + 2] = back[2][0] * p.x + back[2][1] * p.y + back[2][2] * p.z + back[2][3];
            } else {
                pts[i * 3] = p.x; pts[i * 3 + 1] = p.y; pts[i * 3 + 2] = p.z;
            }
        }
        if (!new DzDir(folder + "/" + HD_DIR).exists() && !new DzDir(folder).mkpath(folder + "/" + HD_DIR)) {
            throw noFolder(folder + "/" + HD_DIR);
        }
        writeBinary(folder + "/" + HD_DIR + "/" + id + ".bin", [pts.buffer]);
    } finally {
        lod.setValue(was[0]);
        view.setValue(was[1]);
        restorePose(pose);
        obj.forceCacheUpdate(node, false);
    }
    return { file: HD_DIR + "/" + id + ".bin", level: level, vertex_count: n };
}

function emptyMesh() {
    return {
        vertex_count: 0, vertices: [], faces: [], face_groups: [], face_group_indices: [], face_materials: [],
        uv_sets: [], active_uv_set: null, subd_viewport_level: 0, subd_render_level: 0,
    };
}

function warnUnsupportedModifiers(node, warnings) {
    // push modifiers (Daz's "Push Modifier" weight maps) are not part of the rest shape yet; a shell's own is its offset
    const obj = node.getObject ? node.getObject() : null;
    if (!obj || node.inherits("DzGeometryShellNode")) {
        return;
    }
    for (let i = 0; i < obj.getNumModifiers(); i++) {
        const m = obj.getModifier(i);
        if (m.inherits("DzPushModifier") && m.getValueControl().getValue() !== 0) {
            warnings.push(node.getLabel() + ": push modifier " + m.getName() + " is not exported (value "
                + m.getValueControl().getValue() + ")");
        }
    }
}

// ---------------------------------------------------------------- mesh smoothing (spec/FORMAT.md "Mesh smoothing")

// Smoothing.type -> the Smoothing Type item (labels are translated: by index)
const SMOOTHING_TYPES = { base_shape_matching: 0, generic: 1 };

function smoother(node) {
    const obj = node.getObject ? node.getObject() : null;
    for (let i = 0; obj && i < obj.getNumModifiers(); i++) {
        if (obj.getModifier(i).inherits("DzMeshSmoothModifier")) {
            return obj.getModifier(i);
        }
    }
    return null;
}

function smoothingState(m) {
    // what a mesh smoothing modifier holds; item: the node it collides with, or null
    const v = function (name) {
        const p = m.findProperty(name);
        return p ? (p.inherits("DzBoolProperty") ? p.getBoolValue() : p.getValue()) : null;
    };
    return {
        enabled: v("Enable Smoothing"), type: Object.keys(SMOOTHING_TYPES)[v("Smoothing Type")] || null,
        iterations: v("Smoothing Iterations"), collision_iterations: v("Collision Iterations"),
        interactive_update: v("Interactive Update"), item: (m.getCollisionItem ? m.getCollisionItem() : null) || null,
    };
}

function smoothingRecord(node, fittedTo, solid, warnings) {
    // the smoothing Daz Studio gives the item when it renders, or null; fittedTo: the figure it is fitted to; solid:
    // node key -> id of what it can collide with in the package
    const m = smoother(node);
    const s = m ? smoothingState(m) : null;
    if (!s || !s.enabled || !s.type || !(s.iterations >= 1)) {
        return null;
    }
    const range = function (n) { return Math.max(0, Math.min(100, Math.round(n || 0))); };
    const collide = !!s.item && s.collision_iterations >= 1;
    const record = { type: s.type, iterations: range(s.iterations), collide: collide,
        collision_iterations: range(s.collision_iterations) };
    if (collide && !(fittedTo && nodeKey(s.item) === nodeKey(fittedTo))) {
        record.collision_item = solid[nodeKey(s.item)] || null;
        if (!record.collision_item) {
            warnings.push(node.getLabel() + ": Daz Studio keeps it out of " + s.item.getLabel()
                + ", which is not exported: Blender cannot");
        }
    }
    return record;
}

// ---------------------------------------------------------------- animation (spec/FORMAT.md "Animation")

const TICKS_PER_SECOND = 4800; // DzTime
const SAME_VALUE = 1e-6;
const SAME_MATRIX = 1e-5;

function timelineOf() {
    // the play range at Daz's frame rate, and the frame of the current time
    const step = Scene.getTimeStep();
    const range = Scene.getPlayRange();
    const first = Math.round(range.start / step);
    const last = Math.round(range.end / step);
    return { step: step, timeline: { fps: TICKS_PER_SECOND / step, start_frame: first,
        frame_count: Math.max(1, last - first + 1), current_frame: Math.round(Scene.getTime() / step) } };
}

function animatedProperties(element, into) {
    // the properties of a node, bone or modifier that have more than one key
    const n = element && element.getNumProperties ? element.getNumProperties() : 0;
    for (let i = 0; i < n; i++) {
        const p = element.getProperty(i);
        if (p && p.getNumKeys && p.getNumKeys() > 1) {
            into.push(p);
        }
    }
}

function animatedOn(node) {
    // those of a node, its bones and its modifiers (morphs and pose controls)
    const found = [];
    animatedProperties(node, found);
    if (node.getAllBones) {
        node.getAllBones().forEach(function (b) { animatedProperties(b, found); });
    }
    const obj = node.getObject ? node.getObject() : null;
    for (let i = 0; obj && i < obj.getNumModifiers(); i++) {
        const m = obj.getModifier(i);
        const c = m.getValueControl ? m.getValueControl() : null;
        if (c && c.getNumKeys && c.getNumKeys() > 1) {
            found.push(c);
        }
    }
    return found;
}

// ---------------------------------------------------------------- vertex caches (spec/FORMAT.md "Vertex caches")

const CACHE_DIR = "cache";
const CACHE_HEADER_BYTES = 32;

function cachePlan(node, frameCount) {
    // reading a node's base mesh at every frame: { key, label, node, obj, lod, n, data, failed }
    const geo = geometryOf(node);
    const n = geo.mesh.getNumVertices();
    return { key: nodeKey(node), label: String(node.getLabel()), node: node, obj: geo.obj,
        lod: geo.shape.getLODControl ? geo.shape.getLODControl() : null, n: n,
        data: new Float32Array(frameCount * n * 3), failed: null };
}

function readCaches(caches, warnings, read) {
    // read() with the objects of caches (cachePlan()) at base resolution (the simulated cage: Mesh.vertices' count), set
    // at the current time; the key Daz may add there goes with finishKeys. Returns node key -> the plans read whole
    caches.forEach(function (c) { c.lodWas = c.lod ? rawValue(c.lod) : null; });
    try {
        caches.forEach(function (c) {
            if (c.lod && c.lodWas !== 0) { change(c.lod, 0); }
        });
        if (caches.length) { settle(); }
        read();
    } finally {
        caches.forEach(function (c) {
            if (c.lod && c.lodWas !== 0 && c.lodWas !== null) { change(c.lod, c.lodWas); }
        });
        if (caches.length) { settle(); }
    }
    const byKey = {};
    caches.forEach(function (c) {
        if (c.failed) {
            warnings.push(c.label + ": simulation results not exported (" + c.failed + ")");
        } else {
            byKey[c.key] = c;
        }
    });
    return byKey;
}

function stillCaches(nodes, warnings) {
    // the shape of the simulated nodes now, as sampleAnimation() gives it: a timeline of the one frame, nothing animated;
    // null when none could be read
    const caches = nodes.map(function (n) { return cachePlan(n, 1); });
    const byKey = readCaches(caches, warnings, function () {
        caches.forEach(function (c) { readCacheFrame(c, 0, restWorldMatrix(c.node)); });
    });
    if (!Object.keys(byKey).length) {
        return null;
    }
    const timeline = timelineOf().timeline;
    timeline.start_frame = timeline.current_frame = Math.max(0, timeline.current_frame);
    timeline.frame_count = 1;
    return { timeline: timeline, byKey: {}, caches: byKey, cameras: {}, still: true };
}

function readCacheFrame(c, i, world) {
    // frame i: the cached (world-space) base mesh through the inverse of the object's world matrix at that frame, in
    // Blender's frame (metres, Z up: Daz (x, y, z) cm is (x, -z, y) / 100)
    c.obj.forceCacheUpdate(c.node, false);
    const g = c.obj.getCachedGeom();
    const n = g ? g.getNumVertices() : 0;
    if (n !== c.n) {
        c.failed = "Daz gave " + n + " vertices at a frame, expected " + c.n;
        return;
    }
    const b = inverseAffine(world);
    const s = 0.01;
    let o = i * c.n * 3;
    for (let k = 0; k < n; k++, o += 3) {
        const p = g.getVertex(k);
        const x = b[0][0] * p.x + b[0][1] * p.y + b[0][2] * p.z + b[0][3];
        const y = b[1][0] * p.x + b[1][1] * p.y + b[1][2] * p.z + b[1][3];
        const z = b[2][0] * p.x + b[2][1] * p.y + b[2][2] * p.z + b[2][3];
        c.data[o] = x * s;
        c.data[o + 1] = -z * s;
        c.data[o + 2] = y * s;
    }
}

function writeCache(folder, id, c, timeline) {
    // cache/<id>.pc2: the PC2 header, then the frames (Float32Array: little-endian on Windows) -> VertexCache record
    const header = new ArrayBuffer(CACHE_HEADER_BYTES);
    const bytes = new Uint8Array(header);
    const magic = "POINTCACHE2";
    for (let k = 0; k < magic.length; k++) {
        bytes[k] = magic.charCodeAt(k);
    }
    const view = new DataView(header);
    view.setInt32(12, 1, true);
    view.setInt32(16, c.n, true);
    view.setFloat32(20, timeline.start_frame, true);
    view.setFloat32(24, 1, true);
    view.setInt32(28, timeline.frame_count, true);
    if (!new DzDir(folder + "/" + CACHE_DIR).exists() && !new DzDir(folder).mkpath(folder + "/" + CACHE_DIR)) {
        throw noFolder(folder + "/" + CACHE_DIR);
    }
    writeBinary(folder + "/" + CACHE_DIR + "/" + id + ".pc2", [header, c.data.buffer]);
    return { file: CACHE_DIR + "/" + id + ".pc2", vertex_count: c.n, frame_count: timeline.frame_count };
}

// ---------------------------------------------------------------- cameras (plan item 19.1, spec/FORMAT.md "Cameras")

// CameraAnimation's focal_length, focal_distance and f_stop, by property name (tests/daz/probe_cameras.dsa: "Depth of
// Field" is labelled Focal Distance, "Aperature" F/Stop; the boolean "DOF" is labelled Depth of Field)
const CAMERA_ANIMATED = ["Focal Length", "Depth of Field", "Aperature"];

function isCamera(node) {
    // a DzLight is a DzCamera too (plan item 19.2's acceptance run exported lights as cameras)
    return !!node && typeof node.inherits === "function" && node.inherits("DzCamera") && !node.inherits("DzLight");
}

function cameraValue(cam, name, fallback) {
    const p = cam.findProperty(name);
    return p ? p.getValue() : fallback;
}

function int2Of(prop) {
    // a DzInt2Property: getInt2Value() reads both values (getValue() reads their mean; camera_compare.dsa)
    const v = prop.getInt2Value();
    return v && v.x !== undefined ? [v.x, v.y] : [v[0], v[1]];
}

function cameraMatrix(node) {
    // a camera's view as Iray renders it: getWSTransform() as it is, looking down -Z with +Y up (camera_compare.dsa)
    const m = node.getWSTransform();
    return [[m.m11, m.m12, m.m13, m.m14], [m.m21, m.m22, m.m23, m.m24], [m.m31, m.m32, m.m33, m.m34], [0, 0, 0, 1]];
}

function cameraFrame(cam) {
    // what CameraAnimation samples at the current time
    return { world: cameraMatrix(cam), values: CAMERA_ANIMATED.map(function (n) { return cameraValue(cam, n, 0); }) };
}

function sceneCameras() {
    // every camera in the scene; the viewports' own views (Perspective, Top, ...) are not scene nodes
    // (probe_cameras.dsa)
    const out = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        const n = Scene.getNode(i);
        if (isCamera(n)) {
            out.push(n);
        }
    }
    return out;
}

function viewportCamera() {
    try {
        return MainWindow.getViewportMgr().getActiveViewport().get3DViewport().getCamera();
    } catch (e) {
        return null;
    }
}

// the camera record of the viewport's own view (root plan item 122): the same name each time, so that Blender knows it
const VIEW_NAME = "Daz View";

function ownView() {
    // What the user sees when no camera of the scene shows it: the viewport's perspective view, which is no node of the
    // scene. Also when a light's view or one from the side is shown, which are no pictures. Null: a camera of the scene
    // shows it, or there is no viewport.
    const shown = viewportCamera();
    if (!shown || (isCamera(shown) && !shown.isViewCamera())) {
        return null;
    }
    return MainWindow.getViewportMgr().getViewCamera(DzCamera.PerspectiveCamera) || null;
}

function packageBone(node, parent, bone, warnings) {
    // parent_bone of what hangs from `bone` of `parent`. Hair written as strands has no bones in the package: what
    // hangs from one hangs from the hair itself
    if (bone && isStrands(parent)) {
        note(warnings, node.getLabel() + ": hangs from " + parent.getLabel() + " itself in Blender, not from its bone "
            + bone + " (the hair goes there as strands, without bones)");
        return null;
    }
    return bone;
}

function boneHolding(node, figure) {
    // the bone of `figure` the node hangs from, also through nodes that are not exported (a group in the hand), or null
    if (!figure.inherits("DzFigure")) {
        return null;
    }
    for (let n = node.getNodeParent(); n; n = n.getNodeParent()) {
        if (n.inherits("DzBone")) {
            const skeleton = n.getSkeleton ? n.getSkeleton() : null;
            return skeleton && nodeKey(skeleton) === nodeKey(figure) ? String(n.getName()) : null;
        }
        if (nodeKey(n) === nodeKey(figure)) {
            return null;
        }
    }
    return null;
}

function parentOf(node, parentIdOf, warnings) {
    // { id, bone } of a camera's or light's parent: parentIdOf(node) gives the id of an exported object, else null (the
    // node then keeps its place in the world on its own); bone is the figure bone it hangs from, else null. A group is no
    // parent (see "Groups and instances"): what holds the group is.
    let parent = node.getNodeParent();
    while (parent && isGroup(parent)) {
        parent = parent.getNodeParent();
    }
    let bone = null;
    if (parent && parent.inherits("DzBone")) {
        bone = String(parent.getName());
        parent = parent.getSkeleton ? parent.getSkeleton() : null;
    }
    const id = parent ? parentIdOf(parent) : null;
    return { id: id, bone: id ? packageBone(node, parent, bone, warnings) : null };
}

function cameraRecord(cam, id, parentIdOf, warnings) {
    // A Camera record at the current time, or null (warned) when Blender could not render as it does. parentIdOf: as
    // parentOf's.
    const parent = parentOf(cam, parentIdOf, warnings);
    const pid = parent.id;
    const bone = parent.bone;
    // a camera with Local Dimensions renders at its own Pixel Size, any other at the render settings'
    let size;
    const own = cam.findProperty("Pixel Size");
    if (cameraValue(cam, "Local Dimensions", false) && own) {
        size = int2Of(own);
    } else {
        const s = App.getRenderMgr().getRenderOptions().imageSize;
        size = [s.width, s.height];
    }
    const view = viewportCamera();
    const rec = {
        id: id,
        name: String(cam.getName()),
        label: String(cam.getLabel()),
        parent: pid,
        world_matrix: cameraMatrix(cam),
        perspective: !!cameraValue(cam, "Perspective", true),
        focal_length: cameraValue(cam, "Focal Length", 65),
        frame_width: cameraValue(cam, "Frame Width", 36),
        lens_shift: [cameraValue(cam, "Lens Shift X", 0), cameraValue(cam, "Lens Shift Y", 0)],
        depth_of_field: !!cameraValue(cam, "DOF", false),
        focal_distance: cameraValue(cam, "Depth of Field", 100),
        f_stop: cameraValue(cam, "Aperature", 22),
        aperture_blades: Math.max(0, Math.round(cameraValue(cam, "Aperture Blades", 0))),
        aperture_rotation: cameraValue(cam, "Aperture Blade Rotation", 0),
        render_size: [Math.max(1, Math.round(size[0])), Math.max(1, Math.round(size[1]))],
        active: !!view && nodeKey(view) === nodeKey(cam),
    };
    if (pid && bone) {
        rec.parent_bone = bone;
    }
    const bad = ["focal_length", "frame_width", "focal_distance", "f_stop"].filter(function (k) {
        return !(rec[k] > 0);
    });
    if (bad.length) {
        warnings.push(rec.label + ": camera not exported (" + bad.join(", ") + " not positive)");
        return null;
    }
    return rec;
}

// ---------------------------------------------------------------- lights and environment (plan item 19.2)

// Light.kind by class (a spot light is checked first: DzSpotLight and DzPointLight may inherit DzDistantLight)
const LIGHT_CLASSES = [["DzSpotLight", "spot"], ["DzPointLight", "point"], ["DzDistantLight", "distant"]];
// enum items by index (labels and items are translated in a localized Daz): Illumination, Light Geometry,
// Environment Mode (tests/daz/light_compare.dsa)
const ILLUMINATION = ["off", "diffuse", "specular", "on"];
const LIGHT_SHAPES = ["point", "rectangle", "disc", "sphere", "cylinder"];
const ENVIRONMENT_MODES = ["dome_and_scene", "dome_only", "sun_sky_only", "scene_only"];

function lightKind(node) {
    if (!node || typeof node.inherits !== "function" || !node.inherits("DzLight")) {
        return null;
    }
    for (let i = 0; i < LIGHT_CLASSES.length; i++) {
        if (node.inherits(LIGHT_CLASSES[i][0])) {
            return LIGHT_CLASSES[i][1];
        }
    }
    return null;
}

function isLight(node) {
    return !!node && typeof node.inherits === "function" && node.inherits("DzLight");
}

function sceneLights() {
    // every point, spot and distant light in the scene
    const out = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        const n = Scene.getNode(i);
        if (lightKind(n)) {
            out.push(n);
        }
    }
    return out;
}

function propValue(prop, fallback) {
    // a property's value as the package holds it: enum index, bool, linear colour, node, file name, number
    if (!prop) {
        return fallback;
    }
    if (prop.inherits("DzFloatColorProperty")) {
        const c = prop.getFloatColorValue();
        return [c.red, c.green, c.blue];
    }
    if (prop.inherits("DzColorProperty")) {
        const c = prop.getColorValue();
        return [byteToLinear(c.red), byteToLinear(c.green), byteToLinear(c.blue)];
    }
    if (prop.inherits("DzBoolProperty")) {
        return !!prop.getBoolValue();
    }
    if (prop.inherits("DzNodeProperty")) {
        return prop.getValue() || null;
    }
    if (prop.inherits("DzStringProperty")) {
        return String(prop.getValue());
    }
    return prop.getValue();
}

function lightRecord(node, kind, id, parentIdOf, missing, warnings) {
    // A Light record at the current time; `ies` holds the file as Daz has it (resolved when the package is written).
    // missing collects the property names a light did not have (reported once).
    function value(name, fallback) {
        const p = node.findProperty(name);
        if (!p) {
            missing[name] = true;
        }
        return propValue(p, fallback);
    }
    const parent = parentOf(node, parentIdOf, warnings);
    const pid = parent.id;
    const bone = parent.bone;
    const shape = kind === "distant" ? 0 : Math.round(value("Light Geometry", 0));
    const rec = {
        id: id,
        name: String(node.getName()),
        label: String(node.getLabel()),
        parent: pid,
        world_matrix: cameraMatrix(node), // shines down its -Z, as a camera looks
        kind: kind,
        illumination: ILLUMINATION[Math.round(value("Illumination", 3))] || "on",
        color: value("Color", [1, 1, 1]),
        intensity: Math.max(0, value("Intensity", 1)),
        intensity_scale: Math.max(0, value("Intensity Scale", 1)),
        photometric: !!value("Photometric Mode", false),
        flux: Math.max(0, value("Flux", 1500)),
        temperature: Math.max(1, value("Temperature", 6500)),
        shape: LIGHT_SHAPES[shape] || "point",
        width: kind === "distant" ? 0 : Math.max(0, value("Width", 0)),
        height: kind === "distant" ? 0 : Math.max(0, value("Height", 0)),
        two_sided: kind === "distant" ? false : !!value("Two Sided", false),
        render_emitter: kind === "distant" ? false : !!value("Render Emitter", false),
        portal: kind === "distant" ? false : !!value("Light Portal", false),
    };
    if (kind === "spot") {
        rec.spread_angle = Math.min(180, Math.max(0, value("Spread Angle", 60)));
        rec.beam_exponent = Math.max(0, value("Beam Exponent", 1));
    }
    if (kind === "point") {
        const p = node.findProperty("Light Profile");
        const file = p ? cleanPath(String(p.getValue() || "")) : "";
        rec.ies = file || null;
    }
    if (pid && bone) {
        rec.parent_bone = bone;
    }
    noteHidden(node, rec);
    return rec;
}

function renderHolders() {
    // where Iray's environment and tone mapper settings live: the render elements (the scene's Environment and
    // Tonemapper nodes), then the active renderer's own settings
    const rm = App.getRenderMgr();
    const list = [];
    const els = rm.getRenderElementObjects ? rm.getRenderElementObjects() : [];
    for (let i = 0; i < els.length; i++) {
        list.push(els[i]);
    }
    const r = rm.getActiveRenderer();
    if (r && r.getPropertyHolder) {
        const h = r.getPropertyHolder();
        if (h) {
            list.push(h);
        }
    }
    return list;
}

function renderProp(holders, name) {
    for (let i = 0; i < holders.length; i++) {
        const p = holders[i] && holders[i].findProperty ? holders[i].findProperty(name) : null;
        if (p) {
            return p;
        }
    }
    return null;
}

function environmentRecords(warnings) {
    // { environment, mapTexture, tone_mapping } of Iray's render settings, each null when Daz has none: no
    // Environment or Tonemapper node in the scene yet (a scene not rendered yet, found by the AI side), another
    // renderer, a Daz without Iray; environment.map is filled in when the package is written
    const hs = renderHolders();
    const missing = [];
    function value(name, fallback) {
        const p = renderProp(hs, name);
        if (!p) {
            missing.push(name);
        }
        return propValue(p, fallback);
    }
    const out = { environment: null, mapTexture: null, tone_mapping: null };
    const modeProp = renderProp(hs, "Environment Mode");
    if (modeProp) {
        const mapProp = renderProp(hs, "Environment Map");
        out.mapTexture = mapProp && mapProp.getMapValue ? mapProp.getMapValue() : null;
        const sunNode = value("SS Sun Direction", null);
        out.environment = {
            mode: ENVIRONMENT_MODES[Math.round(modeProp.getValue())] || "dome_and_scene",
            intensity: Math.max(0, value("Environment Intensity", 1)),
            tint: value("Environment Tint", [1, 1, 1]).map(function (c) { return Math.max(0, c); }),
            map: null,
            rotation: value("Dome Rotation", 0),
            orientation: [value("Dome Orientation X", 0), value("Dome Orientation Y", 0), value("Dome Orientation Z", 0)],
            draw_dome: !!value("Draw Dome", true),
            sun_sky: {
                latitude: Math.min(90, Math.max(-90, value("SS Latitude", 40.764))),
                longitude: Math.min(180, Math.max(-180, value("SS Longitude", -111.897))),
                day: Math.max(0, Math.round(value("SS Day", 2457092))),
                time: Math.min(86399, Math.max(0, value("SS Time", 43200))),
                utc_offset: value("SS UTC Offset", 0),
                sun_node: sunNode && sunNode.getWSTransform ? cameraMatrix(sunNode) : null,
                multiplier: Math.max(0, value("SS Multiplier", 0.10132)),
                haze: Math.max(0, value("SS Haze", 0)),
                sun_disk_intensity: Math.max(0, value("SS Sun Disk Intensity", 1)),
            },
        };
    }
    if (renderProp(hs, "Tone Mapping Enable")) {
        const tm = {
            enabled: !!value("Tone Mapping Enable", true),
            film_iso: value("Film ISO", 100),
            shutter_speed: value("Shutter Speed", 128),
            f_stop: value("Aperture", 8),
            cm2_factor: value("cm2 Factor", 1),
            // fallbacks: DS 6.26's defaults (a new Tonemapper Options node; measured by the AI side)
            burn_highlights: value("Burn Highlights", 1),
            crush_blacks: value("Crush Blacks", 0),
            saturation: value("Saturation", 1),
            vignetting: value("Vignetting", 0),
            gamma: value("Gamma", 2.2),
            burn_per_component: !!value("Burn Highlights Per Component", true),
        };
        const white = value("White Point", null), scale = value("White Point Scale", 1);
        if (Array.isArray(white)) {
            tm.white_point = white.map(function (c) { return c * scale; });
        }
        if (tm.shutter_speed > 0 && tm.f_stop > 0 && tm.cm2_factor > 0 && tm.gamma > 0 && tm.film_iso >= 0) {
            out.tone_mapping = tm;
        } else {
            warnings.push("tone mapping not exported (shutter speed, f/stop, cm2 factor or gamma not positive)");
        }
    }
    if (missing.length) {
        note(warnings, "render settings without " + missing.join(", ") + "; their defaults exported");
    }
    return out;
}

// a sampled value (a number, or a 3x4 world matrix's rows) differs from another by more than eps
function differs(a, b, eps) {
    if (typeof a === "number") {
        return Math.abs(a - b) > eps;
    }
    for (let r = 0; r < 3; r++) {
        for (let c = 0; c < 4; c++) {
            if (Math.abs(a[r][c] - b[r][c]) > eps) { return true; }
        }
    }
    return false;
}

// per-frame values as a package writes them: null when every frame has the package's value `fixed`; one entry when
// every frame has the same other value
function series(list, fixed, eps) {
    if (!list.some(function (v) { return differs(v, fixed, eps); })) {
        return null;
    }
    return list.some(function (v) { return differs(v, list[0], eps); }) ? list : [list[0]];
}

function cameraAnimation(frames, still) {
    // CameraAnimation from per-frame cameraFrame()s, or null when every frame has the record's values
    const worlds = series(frames.map(function (f) { return f.world; }), still.world, SAME_MATRIX) || [still.world];
    const values = CAMERA_ANIMATED.map(function (n, j) {
        return series(frames.map(function (f) { return f.values[j]; }), still.values[j], SAME_VALUE)
            || [still.values[j]];
    });
    const moves = worlds.length > 1 || differs(worlds[0], still.world, SAME_MATRIX)
        || values.some(function (v, j) { return v.length > 1 || differs(v[0], still.values[j], SAME_VALUE); });
    return moves ? { world_matrices: worlds, focal_length: values[0], focal_distance: values[1], f_stop: values[2] }
        : null;
}

function sampleAnimation(families, slidersOf, rootKeyOf, warnings, cacheKeys, cameras, atFrame) {
    // Reads every frame of the play range (Scene.setTime: reading at a time without it gave other values for formula
    // results, probe_anim.dsa) and returns { timeline, byKey: node key -> Animation record (objects with something
    // that changes), caches: node key -> cachePlan() }. Sampled: each object's world matrix; a root figure's bone
    // channels as evaluated, a fitted figure's only for the bones its figure lacks; the exported sliders' and shape
    // morphs' own values; the base mesh of the objects cacheKeys names; the cameras' (cameras: [{ node, id }]) views,
    // in cameras: id -> CameraAnimation when one changes. Animated properties nothing here carries are reported in
    // warnings. atFrame(i, count) is told every tenth frame and may throw.
    cameras = cameras || [];
    const timing = timelineOf();
    const tl = timing.timeline;
    const plans = [];
    const carried = {};
    families.forEach(function (fam) {
        const rootEntry = fam[0].entry;
        const rootBones = {};
        if (rootEntry.type === "figure" && rootEntry.node.getAllBones) {
            rootEntry.node.getAllBones().forEach(function (b) { rootBones[String(b.getName())] = true; });
        }
        const sliders = slidersOf[rootKeyOf(rootEntry)] || {};
        const shapes = fam[0].shapeControls || [];
        fam.forEach(function (f, fi) {
            const node = f.entry.node;
            const plan = { key: nodeKey(node), node: node, label: String(node.getLabel()), props: [] };
            REST_CHANNELS.forEach(function (ch) {
                const c = node[ch[0]] ? node[ch[0]]() : null;
                if (c) { carried[propKey(c)] = true; } // the node's own channels: in its world matrix
            });
            if (f.entry.type === "figure" && node.getAllBones) {
                sortedBones(node).forEach(function (b) {
                    if (fi > 0 && rootBones[String(b.getName())]) {
                        return;
                    }
                    CHANNEL_GETTERS.forEach(function (g) {
                        const p = b[g[0]]();
                        const ch = g[2] === "general" ? { bone: String(b.getName()), channel: "general_scale" }
                            : { bone: String(b.getName()), channel: g[1], axis: g[2] };
                        plan.props.push({ ch: ch, prop: p, raw: false });
                        carried[propKey(p)] = true;
                    });
                });
            }
            if (fi === 0 && f.entry.type === "figure") {
                Object.keys(sliders).forEach(function (id) {
                    plan.props.push({ ch: { control: id }, prop: sliders[id].prop, raw: true });
                    carried[propKey(sliders[id].prop)] = true;
                });
            }
            shapes.forEach(function (s) {
                if (f.records.some(function (r) { return r.kind === "shape" && r.name === s.name; })) {
                    plan.props.push({ ch: { morph: s.name }, prop: s.ctl, raw: true });
                    carried[propKey(s.ctl)] = true;
                }
            });
            plans.push(plan);
        });
    });

    function read(plan) {
        return { world: restWorldMatrix(plan.node),
            values: plan.props.map(function (p) { return p.raw ? rawValue(p.prop) : p.prop.getValue(); }) };
    }
    const now = Scene.getTime();
    const statics = plans.map(read); // what the rest of the package holds
    const frames = plans.map(function () { return []; });
    const cameraStill = cameras.map(function (c) { return cameraFrame(c.node); });
    const cameraFrames = cameras.map(function () { return []; });
    const caches = [];
    plans.forEach(function (plan, k) {
        if (cacheKeys && cacheKeys[plan.key]) {
            const c = cachePlan(plan.node, tl.frame_count);
            c.k = k;
            caches.push(c);
        }
    });
    const cacheByKey = readCaches(caches, warnings, function () {
        try {
            for (let i = 0; i < tl.frame_count; i++) {
                if (atFrame && i % 10 === 0) { atFrame(i, tl.frame_count); }
                Scene.setTime((tl.start_frame + i) * timing.step);
                plans.forEach(function (plan, k) { frames[k].push(read(plan)); });
                cameras.forEach(function (c, k) { cameraFrames[k].push(cameraFrame(c.node)); });
                caches.forEach(function (c) {
                    if (!c.failed) { readCacheFrame(c, i, frames[c.k][i].world); }
                });
            }
        } finally {
            Scene.setTime(now); // before the resolution goes back: a value set at another time makes a key there
        }
    });

    const byKey = {};
    plans.forEach(function (plan, k) {
        const worlds = series(frames[k].map(function (fr) { return fr.world; }), statics[k].world, SAME_MATRIX);
        const channels = [];
        plan.props.forEach(function (p, j) {
            const values = series(frames[k].map(function (fr) { return fr.values[j]; }), statics[k].values[j],
                SAME_VALUE);
            if (values) {
                const rec = {};
                Object.keys(p.ch).forEach(function (key) { rec[key] = p.ch[key]; });
                rec.values = values;
                channels.push(rec);
            }
        });
        if (worlds || channels.length) {
            byKey[plan.key] = { world_matrices: worlds || [statics[k].world], channels: channels };
        }
    });

    const cameraAnims = {};
    cameras.forEach(function (c, k) {
        const a = cameraAnimation(cameraFrames[k], cameraStill[k]);
        if (a) {
            cameraAnims[c.id] = a;
        }
        REST_CHANNELS.forEach(function (ch) {
            const p = c.node[ch[0]] ? c.node[ch[0]]() : null;
            if (p) { carried[propKey(p)] = true; }
        });
        CAMERA_ANIMATED.forEach(function (n) {
            const p = c.node.findProperty(n);
            if (p) { carried[propKey(p)] = true; }
        });
    });

    // what moves that the package cannot carry
    plans.concat(cameras.map(function (c) { return { node: c.node, label: String(c.node.getLabel()) }; }))
        .forEach(function (plan) {
        const found = animatedOn(plan.node);
        // a figure's pose control is a node property aliasing its morph's value control, both keyed (Genesis 9's
        // body_ctrl_WaistBend, tests/daz/anim_g9.dsa): one property, carried when its target is
        const lost = [];
        const seen = {};
        found.forEach(function (p) {
            const k = propKey(resolveProperty(p));
            if (!carried[k] && !carried[propKey(p)] && !seen[k]) {
                seen[k] = true;
                lost.push(String(p.getLabel ? p.getLabel() : p.getName()));
            }
        });
        if (lost.length) {
            warnings.push(plan.label + ": " + lost.length + " animated properties are not exported (morphs or pose "
                + "controls not exported, other properties): " + lost.slice(0, 6).join(", ")
                + (lost.length > 6 ? ", ..." : ""));
        }
    });
    return { timeline: tl, byKey: byKey, caches: cacheByKey, cameras: cameraAnims };
}

function changesInRange(prop, range) {
    // whether a property's keys give it more than one value in the play range
    const n = prop && prop.getNumKeys ? prop.getNumKeys() : 0;
    if (n < 2) {
        return false;
    }
    const times = [range.start, range.end];
    for (let i = 0; i < n; i++) {
        const t = prop.getKeyTime(i);
        if (t > range.start && t < range.end) {
            times.push(t);
        }
    }
    const at = function (t) {
        if (prop.inherits("DzColorProperty")) {
            const c = prop.inherits("DzFloatColorProperty") ? prop.getFloatColorValue(t) : prop.getColorValue(t);
            return [c.red, c.green, c.blue].join(" ");
        }
        return String(prop.getValue(t));
    };
    const first = at(times[0]);
    return times.some(function (t) { return at(t) !== first; });
}

function warnStill(entries, lights, exportedId, warnings) {
    // Root plan item 116: what is animated in the play range and goes only as it is at the current frame: lights (their
    // settings, and their moves, those of what holds them and is not exported included), materials, Iray's environment
    // and tone mapping. In Daz Studio 6 the first can be keyed by hand; materials and render settings only by a script,
    // until the scene is opened again (tests/daz/still_warnings.dsa).
    const range = Scene.getPlayRange();
    function changing(element, into) {
        const found = [];
        animatedProperties(element, found);
        found.forEach(function (p) {
            const label = String(p.getLabel ? p.getLabel() : p.getName());
            if (into.indexOf(label) < 0 && changesInRange(p, range)) {
                into.push(label);
            }
        });
    }
    function moves(node, into) {
        changing({ getNumProperties: function () { return MOVE_CONTROLS.length; }, getProperty: function (i) {
            const get = "get" + MOVE_CONTROLS[i] + "Control";
            return node[get] ? node[get]() : null;
        } }, into);
    }
    function warn(what, names) {
        if (names.length) {
            warnings.push(what + " is animated, but only sent as at the current frame: " + names.slice(0, 6).join(", ")
                + (names.length > 6 ? ", ..." : ""));
        }
    }
    lights.forEach(function (l) {
        const names = [];
        changing(l.node, names);
        for (let n = l.node.getNodeParent(); n && !exportedId(n); n = n.getNodeParent()) {
            if (n.inherits("DzBone") && n.getSkeleton && exportedId(n.getSkeleton())) {
                break; // goes with that bone in Blender
            }
            moves(n, names);
        }
        warn("the light " + l.node.getLabel(), names);
    });
    entries.forEach(function (e) {
        const geo = e.reference ? null : geometryOf(e.node);
        const names = [];
        for (let i = 0; geo && i < geo.shape.getNumMaterials(); i++) {
            changing(geo.shape.getMaterial(i), names);
        }
        warn("a material of " + e.node.getLabel(), names);
    });
    const names = [];
    const holders = renderHolders();
    holders.forEach(function (h) { changing(h, names); });
    const sun = propValue(renderProp(holders, "SS Sun Direction"), null);
    if (sun && sun.getNodeParent && !lights.some(function (l) { return nodeKey(l.node) === nodeKey(sun); })) {
        moves(sun, names); // a light among those above is named already
    }
    warn("Iray's environment or tone mapping", names);
}

// Daz Studio's content directories in its Content Directory Manager's order, absolute with "/" (spec/FORMAT.md
// Manifest.content_dirs, plan item 12.2): "Blender to Daz" saves into the first that exists when the user set none.
// `given` (exportPackage's opts.contentDirs) replaces them: tests list folders of their own, never the user's.
function contentDirs(given) {
    const out = [];
    function add(d) {
        let p = String(d || "").replace(/\\/g, "/").replace(/\/+$/, "");
        if (/^[A-Za-z]:$/.test(p)) { p += "/"; }
        if (p && (/^[A-Za-z]:\//.test(p) || p.charAt(0) === "/") && out.indexOf(p) < 0) { out.push(p); }
    }
    if (given) {
        given.forEach(add);
    } else {
        const cm = App.getContentMgr();
        for (let i = 0; i < cm.getNumContentDirectories(); i++) { add(cm.getContentDirectoryPath(i)); }
    }
    return out;
}

// a pose update's figures (plan item 14.2): each selected node's figure (a bone's own), up through what it is fitted to,
// so a selected shirt sends the pose of the figure it is on
function poseRoots(nodes, warnings, what) {
    const out = [];
    const seen = {};
    const skipped = [];
    for (let i = 0; i < nodes.length; i++) {
        let n = nodes[i];
        while (n && n.inherits("DzBone")) {
            n = n.getSkeleton ? n.getSkeleton() : n.getNodeParent();
        }
        for (let k = 0; n && k < 8; k++) {
            const t = (n.inherits("DzFigure") && n.getFollowTarget && n.getFollowTarget())
                || (n.inherits("DzStrandHairNode") && n.getTargetNode && n.getTargetNode()) || null;
            if (!t) {
                break;
            }
            n = t;
        }
        if (!n) {
            continue;
        }
        if (!n.inherits("DzFigure")) {
            skipped.push(String(n.getLabel()));
        } else if (!seen[nodeKey(n)]) {
            seen[nodeKey(n)] = true;
            out.push(n);
        }
    }
    if (skipped.length) {
        note(warnings, what + ": " + skipped.join(", ") + " left out (not a figure or fitted to one)");
    }
    return out;
}

function lastSent(nodes) {
    // what the figures an update of these nodes goes to (none given: the selection) were last sent with, taken together:
    // { sliders, morphs, activeMorphs }; null when that is not known of every one of them
    const figures = poseRoots(nodes && nodes.length ? nodes : Scene.getSelectedNodeList(), [], "");
    const notes = figures.map(sent.of);
    if (!notes.length || notes.some(function (n) { return !n || n.unreadable; })) {
        return null;
    }
    function all(what) {
        return Object.keys(keySet([].concat.apply([], notes.map(function (n) { return n[what]; }))));
    }
    return { sliders: all("sliders"), morphs: all("morphs"), activeMorphs: notes.some(function (n) { return n.activeMorphs; }) };
}

// opts.progress(text, part), when given, is told each stage and how much is done (0 to 1); false from it before the
// package's files are touched ends the export: { ok: false, cancelled: true, simulation }, the scene and the folder as
// they were, but for a dForce simulation made for it (`simulation`, as in a finished export; else null), which stays.
// From the first file on the package is always finished.
const CANCELLED = new Error("cancelled");
const SIMULATION_STAYS = "The dForce simulation stays in the scene; Clear Simulation Data removes it";

function exportPackage(opts) {
    const made = { simulation: null };
    try {
        return keepKeys(function () { return exportPackageNow(opts, made); });
    } catch (e) {
        if (e !== CANCELLED) {
            throw made.simulation ? new Error((e && e.message ? e.message : e) + "\n" + SIMULATION_STAYS) : e;
        }
        return { ok: false, cancelled: true, folder: String(opts.folder), objects: [], warnings: [], timings: {},
            simulation: made.simulation };
    }
}

function exportPackageNow(opts, made) {
    const t0 = Date.now();
    const warnings = [];
    const timings = {};
    if (!opts || !opts.folder) {
        throw new Error("exportPackage: folder is required");
    }
    const folder = String(opts.folder).replace(/\\/g, "/").replace(/\/+$/, "");
    let writing = false;
    function stage(text, part) {
        if (opts.progress && opts.progress(text, part) === false && !writing) {
            throw CANCELLED;
        }
    }
    function refused(reason) { // first, before what else there is to say: the AI tools' answer is cut at its end
        return { ok: false, folder: folder, objects: [], warnings: [reason].concat(warnings), timings: timings };
    }
    const poseOnly = !!opts.poseOnly;
    // plan item 14.3 (spec/FORMAT.md "Slider updates"): only the slider groups opts.sliders names, added to figures
    // already in Blender
    const slidersOnly = !!opts.slidersOnly && !poseOnly;
    const update = poseOnly ? "pose" : (slidersOnly ? "sliders" : null);
    const what = poseOnly ? "pose only" : "sliders only";
    // the morphs a slider update measures: no shape keys of its own
    const morphOpts = slidersOnly ? { morphs: [], activeMorphs: false } : opts;
    const chosen = gather(opts.nodes && opts.nodes.length ? opts.nodes : Scene.getSelectedNodeList());
    let roots = chosen.nodes;
    // cameras (plan item 19.1) and lights (19.2): the ones given or selected, and with opts.allCameras and
    // opts.allLights every one in the scene, in the manifest; a package with updates holds none (the all* options are
    // not for updates: no warning)
    const cameraNodes = [];
    const lightNodes = [];
    const others = [];
    let otherLights = 0;
    for (let i = 0; i < roots.length; i++) {
        if (isCamera(roots[i])) {
            cameraNodes.push(roots[i]);
        } else if (lightKind(roots[i])) {
            lightNodes.push(roots[i]);
        } else if (isLight(roots[i])) {
            otherLights++; // a light Iray does not render as a point, spot or distant light
        } else {
            others.push(roots[i]);
        }
    }
    roots = others;
    if (otherLights) {
        warnings.push(otherLights + " lights of other kinds not exported (only point, spot and distant lights)");
    }
    if (update && cameraNodes.length) {
        note(warnings, what + ": cameras are not part of an update (" + cameraNodes.length + " left out)");
        cameraNodes.length = 0;
    }
    if (update && lightNodes.length) {
        note(warnings, what + ": lights are not part of an update (" + lightNodes.length + " left out)");
        lightNodes.length = 0;
    }
    if (opts.allLights && !update) {
        const had = {};
        lightNodes.forEach(function (n) { had[nodeKey(n)] = true; });
        sceneLights().forEach(function (n) {
            if (!had[nodeKey(n)]) {
                had[nodeKey(n)] = true;
                lightNodes.push(n);
            }
        });
    }
    if (opts.allCameras && !update) {
        const had = {};
        cameraNodes.forEach(function (n) { had[nodeKey(n)] = true; });
        sceneCameras().forEach(function (n) {
            if (!had[nodeKey(n)]) {
                had[nodeKey(n)] = true;
                cameraNodes.push(n);
            }
        });
    }
    const view = opts.view && !update ? ownView() : null;
    if (opts.view && !update && !view) { // a camera of the scene shows the picture: that one
        sceneCameras().forEach(function (n) {
            const now = viewportCamera();
            if (now && nodeKey(n) === nodeKey(now) && !cameraNodes.some(function (c) { return nodeKey(c) === nodeKey(n); })) {
                cameraNodes.push(n);
            }
        });
    }
    const cameraEntries = cameraNodes.concat(view ? [view] : []).map(function (n) { return { node: n, camera: true }; });
    const lightEntries = lightNodes.map(function (n) { return { node: n, light: true }; });
    if (update) {
        roots = poseRoots(roots, warnings, what);
    }
    if (update) {
        chosen.groups = [];
        chosen.instances = [];
    }
    const drawn = update ? { entries: collectEntries(roots, warnings), instances: [] }
        : withInstances(chosen, roots, warnings);
    let entries = drawn.entries;
    if (update) {
        // figures and the figures fitted to them; what else hangs on them keeps its place in Blender
        const left = [];
        const kept = {};
        entries = entries.filter(function (e) {
            const ok = e.type === "figure" && !isStrands(e.node) && !e.node.inherits("DzGeometryShellNode")
                && !exportGraft(e.node) && (!e.conform || kept[nodeKey(e.conform)]);
            if (ok) {
                kept[nodeKey(e.node)] = true;
            } else {
                left.push(String(e.node.getLabel()));
            }
            return ok;
        });
        if (left.length) {
            note(warnings, what + ": " + left.length + " objects are left as they are in Blender: "
                + left.slice(0, 6).join(", ") + (left.length > 6 ? ", ..." : ""));
        }
    }
    if (!entries.length && !cameraEntries.length && !lightEntries.length) {
        return refused(update ? "nothing to export: select a figure"
            : "nothing to export: select a figure, a prop, a group, a camera or a light");
    }
    // the objects a simulation moves (an update has no vertices to move), which dForce is run for when asked to
    const movable = update ? [] : dforceMoves(entries);
    let simulated = null;
    if (opts.simulate && !update) {
        stage("Simulating dForce", 0);
        const ran = dforce.run(movable, { animation: !!opts.animation, limitCm: opts.simulateLimitCm, settle: settle });
        timings.simulation = Math.round(ran.seconds * 1000);
        if (ran.state === "failed") {
            return refused(ran.message);
        }
        if (ran.state === "none") {
            warnings.push(ran.message);
        } else {
            simulated = ran;
            made.simulation = { ran: true, seconds: ran.seconds, objects: ran.objects };
        }
    }
    // objects first: their ids do not change with cameras and lights, nor these with groups and instances
    assignIds(entries.concat(cameraEntries, lightEntries, chosen.groups, drawn.instances));
    // a camera's or light's parent: the id of an exported object (not a reference to one), else null
    function exportedId(node) {
        const e = entries.filter(function (x) { return nodeKey(x.node) === nodeKey(node); })[0];
        return e && !e.reference ? e.id : null;
    }
    // read before anything below changes the scene: as the user sees it, at the current time
    const range = Scene.getPlayRange(), asked = Date.now();
    // root plan item 147: what goes moves in the play range, and only this frame of it was asked for
    const still = !opts.animation && !slidersOnly && entries.concat(cameraEntries).some(function (e) {
        return !e.reference && animatedOn(e.node).some(function (p) { return changesInRange(p, range); });
    });
    timings.still = Date.now() - asked;
    const cameraRecords = [];
    cameraEntries.forEach(function (c) {
        const rec = cameraRecord(c.node, c.id, exportedId, warnings);
        if (rec && c.node === view) {
            rec.name = rec.label = VIEW_NAME;
            rec.active = true;
        }
        if (rec) {
            cameraRecords.push(rec);
            c.record = rec;
        }
    });
    const missingLightProps = {};
    const lightRecords = lightEntries.map(function (l) {
        return lightRecord(l.node, lightKind(l.node), l.id, exportedId, missingLightProps, warnings);
    });
    if (Object.keys(missingLightProps).length) {
        note(warnings, "lights without " + Object.keys(missingLightProps).join(", ") + "; their defaults exported");
    }
    const targetIds = {};
    entries.concat(chosen.groups).forEach(function (e) {
        if (!e.reference) {
            targetIds[nodeKey(e.node)] = e.id;
        }
    });
    const instanceRecords = [];
    drawn.instances.forEach(function (n) {
        n.record = instanceRecord(n, n.id, targetIds[nodeKey(n.target)], exportedId, warnings);
        if (n.record) {
            instanceRecords.push(n.record);
            if (opts.animation && hasMoves(n.node)) {
                warnings.push(n.record.label + ": an instance is sent as it is now, without its own animation");
            }
        }
    });
    // a group's members by id; a group with nothing in it to send is left out, in its own group too
    const inPackage = {};
    entries.forEach(function (e) { inPackage[nodeKey(e.node)] = e.reference ? null : e.id; });
    cameraEntries.concat(lightEntries, drawn.instances).forEach(function (e) {
        inPackage[nodeKey(e.node)] = e.light || e.record ? e.id : null;
    });
    const groupOf = {};
    chosen.groups.forEach(function (g) { groupOf[nodeKey(g.node)] = g; });
    function membersOf(g) {
        const ids = [];
        for (let i = 0; i < g.members.length; i++) {
            const key = nodeKey(g.members[i]);
            const inner = groupOf[key];
            if (inner ? membersOf(inner).length : inPackage[key]) {
                ids.push(inner ? inner.id : inPackage[key]);
            }
        }
        return ids;
    }
    const groupRecords = [];
    chosen.groups.forEach(function (g) {
        const members = membersOf(g);
        if (!members.length) {
            warnings.push(g.node.getLabel() + ": a group with nothing in it to send");
            return;
        }
        const rec = { id: g.id, name: String(g.node.getName()), label: String(g.node.getLabel()),
            world_matrix: restWorldMatrix(g.node), members: members };
        if (g.only) {
            rec.instanced_only = true;
        }
        groupRecords.push(rec);
    });
    // Iray's environment and tone mapper (plan item 19.2): in every package but one of updates
    const scene = update ? { environment: null, mapTexture: null, tone_mapping: null } : environmentRecords(warnings);
    const idOf = {};
    const solid = {}; // the ids of the written objects that have vertices: what clothing can collide with
    entries.forEach(function (e) {
        idOf[nodeKey(e.node)] = e.id;
        if (!e.reference && !isStrands(e.node) && !e.node.inherits("DzGeometryShellNode")) {
            solid[nodeKey(e.node)] = e.id;
        }
        // dForce hair and Strand-Based Hair: written as render strands on a prop (dForce hair: not as a figure of
        // guides; FORMAT.md "Strands")
        if (isStrands(e.node)) {
            e.strands = true;
            e.type = "prop";
        }
    });

    // the root figure an entry is fitted to, through clothing (its own key when it is not fitted to anything)
    function rootKeyOf(e) {
        let rootKey = nodeKey(e.node);
        let c = e.conform;
        while (c) {
            rootKey = nodeKey(c);
            const ce = entries.filter(function (x) { return nodeKey(x.node) === rootKey; })[0];
            c = ce ? ce.conform : null;
        }
        return rootKey;
    }

    // sliders: every root figure's visible pose controls in the groups opts.sliders names, and its shape controls in
    // the shape groups it names (spec/FORMAT.md "Sliders"; none without opts.sliders)
    const sliderKeys = keySet(opts.sliders);
    if (slidersOnly && Object.keys(sliderKeys).some(isShapeKey)) {
        return refused("sliders only: shape groups cannot be added to a figure already in Blender; send the whole figure "
            + "with them ticked");
    }
    // what each figure was last sent with (asSent), by its key
    const lastOf = {};
    entries.forEach(function (e) {
        const last = opts.asSent && !slidersOnly && e.type === "figure" && !e.conform ? sent.of(e.node) : null;
        if (last && last.unreadable) {
            warnings.push(e.node.getLabel() + ": what it was last sent with was noted by another version of Ropeway and "
                + "cannot be read: it goes with the morphs and controls chosen in Send to Blender");
        } else if (last) {
            lastOf[nodeKey(e.node)] = last;
        }
    });
    const slidersOf = {};
    const groupsOf = {}; // the groups they are in: { key: true }
    const candidatesOf = {}; // a slider update measures the rest shape with every one of them at 0
    const none = [];
    entries.forEach(function (e) {
        if (e.type !== "figure" || e.conform) {
            return;
        }
        const chosen = {};
        const all = {};
        const last = lastOf[nodeKey(e.node)];
        const keys = last ? keySet(last.sliders) : sliderKeys;
        const groups = groupsOf[nodeKey(e.node)] = {};
        sliderCandidates(e.node).forEach(function (c) {
            all[c.id] = { prop: c.prop, label: c.label, group: c.group, shape: c.shape };
            if (keys[c.key]) {
                chosen[c.id] = all[c.id];
                groups[c.key] = true;
            }
        });
        slidersOf[nodeKey(e.node)] = chosen;
        candidatesOf[nodeKey(e.node)] = all;
        if (!Object.keys(chosen).length) {
            none.push(String(e.node.getLabel()));
        }
    });
    if (slidersOnly && none.length) {
        return refused("sliders only: tick the pose control groups to add to " + none.join(", "));
    }

    // pose-driven correctives, expression morphs, driven channels, slider offsets and joint centres of every root
    // figure, and fitted figures' own
    let t = Date.now();
    const corrOf = {};
    const correctiveNames = [];
    const ownOf = {};
    function controlsOf(e, warn, targetMorphs) {
        const geo = geometryOf(e.node);
        const targetBones = {};
        if (e.conform && e.conform.inherits("DzFigure")) {
            e.conform.getAllBones().forEach(function (b) { targetBones[String(b.getName())] = true; });
        }
        return exportControls(e.node, morphsOf(geo.obj), geo.mesh.getNumVertices(), warn,
            { fitted: !!e.conform, sliders: slidersOf[rootKeyOf(e)] || {}, targetBones: targetBones,
                targetMorphs: targetMorphs });
    }
    function keyNames(node) {
        // the morph names that become shape keys of an exported figure: its correctives and expression morphs, and
        // for a fitted one also those of the figures it follows
        const out = {};
        for (let k = 0, n = node; n && k < 8; k++) {
            const corr = corrOf[nodeKey(n)];
            Object.keys(corr ? corr.correctives : {}).forEach(function (name) { out[name] = true; });
            const ne = entries.filter(function (x) { return nodeKey(x.node) === nodeKey(n); })[0];
            n = ne ? ne.conform : null;
        }
        return out;
    }
    const figures = entries.filter(function (e) { return e.type === "figure"; });
    // the root figures first: their shape sliders that move nothing of the figure itself are left out before the
    // fitted figures read the sliders (they stay baked, spec/FORMAT.md "Sliders")
    figures.filter(function (e) { return !e.conform; }).concat(figures.filter(function (e) { return !!e.conform; }))
        .forEach(function (e, i) {
        stage("Reading the controls of " + e.node.getLabel(), 0.02 + 0.2 * i / figures.length);
        // fitted figures are read again below; this pass only finds their own correctives to prime
        const corr = controlsOf(e, e.conform || e.reference ? [] : warnings);
        corrOf[nodeKey(e.node)] = corr;
        if (!e.conform && corr.unused.length) {
            const chosen = slidersOf[nodeKey(e.node)] || {};
            const labels = corr.unused.map(function (id) { return chosen[id] ? chosen[id].label : id; });
            corr.unused.forEach(function (id) { delete chosen[id]; });
            if (!e.reference) {
                note(warnings, e.node.getLabel() + ": " + labels.length + " shape control(s) move nothing of the "
                    + "figure itself and stay baked: " + labels.slice(0, 8).join(", ")
                    + (labels.length > 8 ? ", ..." : ""));
            }
        }
        if (!e.conform) {
            Array.prototype.push.apply(correctiveNames, Object.keys(corr.correctives));
        } else if (Object.keys(corr.correctives).length) {
            ownOf[nodeKey(e.node)] = {};
            Object.keys(corr.correctives).forEach(function (n) { ownOf[nodeKey(e.node)][n] = true; });
        }
    });
    timings.controls = Date.now() - t;
    t = Date.now();
    stage("Preparing the fitted items' morphs", 0.22);
    if (!poseOnly) { // no morphs to project: a pose update carries none
        const wanted = (morphOpts.morphs || []).concat.apply([], Object.keys(lastOf).map(function (k) { return lastOf[k].morphs; }));
        const primed = primeAutoFollow(entries, { morphs: wanted.concat(morphOpts.morphs || []) }, correctiveNames, ownOf);
        timings.primed = primed.primed; // counts, not times: the morphs primed and those primed one at a time
        timings.primed_alone = primed.alone;
    }
    timings.prime = Date.now() - t;
    // the projected morphs Daz has just created bring formulas of their own onto fitted figures' bones (Genesis 9
    // Mouth's tongue centres read facs_bs_MouthLowerDownLeft, facs_bs_JawOpen and more only from now on)
    t = Date.now();
    stage("Reading the fitted items' controls", 0.3);
    figures.forEach(function (e) {
        if (e.conform) {
            corrOf[nodeKey(e.node)] = controlsOf(e, warnings, keyNames(e.conform));
        }
    });
    timings.controls += Date.now() - t;

    // families: each root (no conform target in the list) with the objects fitted to it
    const families = [];
    const familyOf = {};
    entries.forEach(function (e) {
        const geo = geometryOf(e.node) || strandShape(e.node);
        const nv = e.strands ? 0 : geo.mesh.getNumVertices();
        const rest = new Float64Array(nv * 3);
        for (let i = 0; i < nv; i++) {
            const v = geo.mesh.getVertex(i);
            rest[i * 3] = v.x; rest[i * 3 + 1] = v.y; rest[i * 3 + 2] = v.z;
        }
        const item = { entry: e, geo: geo, morphs: e.strands ? [] : morphsOf(geo.obj), rest: rest, records: [],
            corr: corrOf[nodeKey(e.node)] || null };
        const rootKey = rootKeyOf(e);
        if (!familyOf[rootKey]) {
            familyOf[rootKey] = [];
            families.push(familyOf[rootKey]);
        }
        if (rootKey === nodeKey(e.node)) {
            familyOf[rootKey].unshift(item);
        } else {
            familyOf[rootKey].push(item);
        }
    });
    timings.geometry = Date.now() - t0;

    t = Date.now();
    families.forEach(function (fam, i) {
        const rootKey = rootKeyOf(fam[0].entry);
        stage("Measuring the morphs of " + fam[0].entry.node.getLabel(), 0.4 + 0.1 * i / families.length);
        processFamilyMorphs(fam, lastOf[rootKey] || morphOpts, warnings, slidersOf[rootKey] || {}, poseOnly,
            slidersOnly ? candidatesOf[rootKey] : null);
    });
    timings.morphs = Date.now() - t;

    // the play range, frame by frame (opts.animation; spec/FORMAT.md "Animation"), with the scene's own keys: the
    // values changed above were set back at the current time, and Daz keys a property changed at a time other than
    // 0 even when it had no keys (4 keys left on a keyed control, 377 controls of Genesis 9 keyed at frame 7 in
    // tests/daz/anim_g9.dsa), so the keys are put back first
    // with opts.simulation or opts.simulate, the shape of every object a simulation moves too (spec/FORMAT.md "Vertex
    // caches"), one that is frozen and keeps its drape included: at every frame, or without the animation as it is now
    const cached = opts.simulation || opts.simulate ? movable : [];
    if (opts.simulation && !opts.simulate && !opts.animation && !update && !movable.length) {
        warnings.push("nothing goes as it is draped: no dForce clothing in it");
    }
    const cacheKeys = {};
    cached.forEach(function (n) { cacheKeys[nodeKey(n)] = true; });
    let anim = null;
    if (opts.animation && slidersOnly) {
        note(warnings, "sliders only: the animation is not exported");
    } else if (opts.animation) {
        t = Date.now();
        if (keyJournal) {
            finishKeys(keyJournal);
            keyJournal.keys = {};
        }
        anim = sampleAnimation(families, slidersOf, rootKeyOf, warnings, cacheKeys,
            cameraEntries.filter(function (c) { return !!c.record; }), function (i, count) {
                stage("Reading frame " + (i + 1) + " of " + count, 0.5 + 0.15 * i / count);
            });
        cameraRecords.forEach(function (rec) {
            if (anim.cameras[rec.id]) {
                rec.animation = anim.cameras[rec.id];
            }
        });
        if (!update) {
            warnStill(entries, lightEntries, exportedId, warnings);
        }
        timings.animation = Date.now() - t;
    } else if (cached.length) {
        anim = stillCaches(cached, warnings);
    }

    stage("Writing the package", 0.65);
    writing = true;
    prepareFolder(folder, !!update);
    const store = new TextureStore(folder, warnings);
    lightRecords.forEach(function (rec) {
        if (rec.ies) {
            rec.ies = store.pathOfFile(rec.ies);
        }
    });
    if (scene.environment && scene.mapTexture) {
        scene.environment.map = store.pathOf(scene.mapTexture);
    }
    const written = [];
    const objectRecords = []; // manifest entries
    t = Date.now();
    timings.strands = 0;
    // where the write phase goes (plan item 15): reading materials (and writing the textures Daz composites), the
    // mesh, the skeleton and pose (figure), the skin weights, then encoding and writing the object and array files
    const parts = timings.write_parts = { materials: 0, mesh: 0, figure: 0, weights: 0, encode: 0, files: 0 };
    families.forEach(function (fam) {
        fam.forEach(function (f) {
            const e = f.entry;
            if (e.reference) {
                return; // measured with the figures fitted to it, not written (they name it in fitted_to)
            }
            const node = e.node;
            const nv = f.rest.length / 3;
            stage("Writing " + node.getLabel(), 0.65 + 0.33 * written.length / entries.length);
            let tp = Date.now();
            const mats = update ? { materials: [], groupToMaterial: {} }
                : exportMaterials(f.geo.shape, f.geo.mesh, warnings, store);
            parts.materials += Date.now() - tp;
            tp = Date.now();
            const mesh = e.strands || update ? emptyMesh() : exportMesh(f.geo, f.rest, mats.groupToMaterial, warnings);
            parts.mesh += Date.now() - tp;
            const toRef = e.conform && fam[0].entry.reference && nodeKey(e.conform) === nodeKey(fam[0].entry.node);
            // a slider update carries the expression morphs of the sliders it adds (and the clothing's that follow
            // them), for the mesh of nv vertices in Blender
            const morphs = slidersOnly ? f.records.filter(function (m) { return m.kind === "expression"; })
                : f.records;
            const record = {
                id: e.id,
                type: e.type,
                name: String(node.getName()),
                label: String(node.getLabel()),
                parent: e.parent && !update ? idOf[nodeKey(e.parent)] : null,
                // what is fitted or grown on the figure goes with it, not with one bone
                parent_bone: e.parent && !update && !e.conform && !e.strands
                    ? packageBone(node, e.parent, boneHolding(node, e.parent), warnings) : null,
                conform_target: e.conform && e.conform.inherits("DzFigure") && !e.strands && !toRef
                    ? idOf[nodeKey(e.conform)] : null,
                source: { asset_url: assetUrl(node), geometry_url: assetUrl(f.geo.mesh), vertex_count: poseOnly ? 0 : nv },
                world_matrix: restWorldMatrix(node),
                // the frame of the node's own channels, for the way back (spec/FORMAT.md "Animation", plan item 10.2)
                node: { center: vec3(node.getOrigin()), orientation: quatHamilton(node.getOrientation()),
                    rotation_order: String(node.getRotationOrder()) },
                mesh: mesh,
                materials: mats.materials,
                morphs: morphs,
            };
            if (f.sculpts.length) {
                record.sculpts = f.sculpts;
            }
            if (poseOnly) { // spec/FORMAT.md "Pose updates": the figure in Blender it updates, by its rest shape
                record.update = "pose";
                record.update_of = record.conform_target ? null : fittedToOf(f, slidersOf[rootKeyOf(e)] || {});
            } else if (slidersOnly) { // spec/FORMAT.md "Slider updates": the rest shape with every candidate at 0
                const moved = {};
                morphs.forEach(function (m) { m.deltas.forEach(function (d) { moved[d[0]] = true; }); });
                record.update = "sliders";
                record.update_of = record.conform_target ? null
                    : fittedToOf(f, candidatesOf[rootKeyOf(e)] || {}, Object.keys(moved).map(Number));
            }
            if (e.strands) {
                const ts = Date.now();
                record.strands = exportStrands(node, fam[0].entry.node, folder, e.id, mats,
                    e.conform ? idOf[nodeKey(e.conform)] : null, warnings);
                timings.strands += Date.now() - ts;
            }
            if (opts.hd && !update && !e.strands && !node.inherits("DzGeometryShellNode")) {
                const th = Date.now();
                record.hd = exportHD(node, fam[0].entry.node, folder, e.id, record.mesh, record.world_matrix, warnings,
                    slidersOf[rootKeyOf(e)] || {});
                timings.hd = (timings.hd || 0) + Date.now() - th;
            }
            if (e.only) {
                record.instanced_only = true;
            }
            if (!update) {
                warnUnsupportedModifiers(node, warnings);
                noteHidden(node, record);
                if (!e.strands && !node.inherits("DzGeometryShellNode")) {
                    noteHiddenFaces(node, f.geo, record);
                }
            }
            if (node.inherits("DzGeometryShellNode")) {
                record.shell = exportShell(node, record.materials, idOf, warnings);
                record.mesh = emptyMesh();
                record.source.vertex_count = 0;
            }
            const cache = anim ? anim.caches[nodeKey(node)] : null;
            const graft = update || e.type !== "figure" ? null : exportGraft(node);
            const welded = graft && record.conform_target; // drawn as part of its figure
            if (!update && !e.strands && !node.inherits("DzGeometryShellNode")) {
                // Blender smooths no vertex cache: nothing to warn about then
                record.smoothing = welded ? null : smoothingRecord(node, record.conform_target || toRef ? e.conform : null,
                    solid, cache ? [] : warnings);
            }
            if (e.type === "figure") {
                tp = Date.now();
                const fd = exportFigureData(node, nv, warnings, slidersOf[rootKeyOf(e)] || {}, !!update);
                parts.figure += Date.now() - tp - fd.weightsMs;
                parts.weights += fd.weightsMs;
                const corr = corrOf[nodeKey(node)];
                record.graft = welded ? graft : null;
                if (graft && !welded) {
                    warnings.push(node.getLabel() + ": geograft exported without its target figure; not welded");
                }
                if (toRef) {
                    record.fitted_to = fittedToOf(fam[0], slidersOf[rootKeyOf(e)] || {});
                }
                record.skeleton = fd.skeleton;
                record.skin = fd.skin;
                record.pose = fd.pose;
                record.controls = corr ? corr.controls : [];
                record.driven_channels = corr ? corr.driven : [];
                record.offset_channels = corr ? corr.offsets : [];
                record.driven_pivots = corr ? corr.pivots : [];
                if (corr && corr.scales.length && slidersOnly) { // spec/FORMAT.md rule 26
                    note(warnings, record.label + ": sliders only: the scales the added sliders give are not added; "
                        + "their current values are used");
                } else if (corr && corr.scales.length) {
                    record.scale_channels = corr.scales;
                }
            }
            if (anim && anim.byKey[nodeKey(node)]) {
                record.animation = anim.byKey[nodeKey(node)];
            }
            if (cache) {
                const tc = Date.now();
                record.cache = writeCache(folder, e.id, cache, anim.timeline);
                timings.caches = (timings.caches || 0) + Date.now() - tc;
            }
            objectRecords.push({ id: record.id, type: record.type, label: record.label });
            tp = Date.now();
            const encoded = encodeArrays(record);
            const text = asciiJson(encoded.record, false) + "\n";
            parts.encode += Date.now() - tp;
            tp = Date.now();
            writeBinary(folder + "/objects/" + e.id + ARRAY_SUFFIX, encoded.buffers);
            writeText(folder + "/objects/" + e.id + ".json", text);
            parts.files += Date.now() - tp;
            const done = { id: e.id, type: e.type, label: record.label, vertices: update ? 0 : nv,
                morphs: morphs.length, hd: record.hd ? record.hd.level : 0 };
            if (update) {
                done.update = update;
            }
            written.push(done);
        });
    });
    timings.write = Date.now() - t;

    // manifest last: a reader that finds it can trust the object files are complete
    const order = {};
    entries.forEach(function (e, i) { order[e.id] = i; });
    objectRecords.sort(function (a, b) { return order[a.id] - order[b.id]; });
    const manifest = {
        format: FORMAT,
        format_version: FORMAT_VERSION,
        direction: "daz_to_blender",
        created: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
        generator: { app: "DAZ Studio", app_version: String(App.longVersionString), plugin_version: PLUGIN_VERSION },
        units: "cm",
        up_axis: "Y",
        objects: objectRecords.map(function (r) {
            return { id: r.id, type: r.type, file: "objects/" + r.id + ".json", label: r.label };
        }),
        assets: [],
        content_dirs: contentDirs(opts.contentDirs),
    };
    if (anim) {
        manifest.timeline = anim.timeline;
    }
    if (cameraRecords.length) {
        manifest.cameras = cameraRecords;
    }
    if (lightRecords.length) {
        manifest.lights = lightRecords;
    }
    if (groupRecords.length) {
        manifest.groups = groupRecords;
    }
    if (instanceRecords.length) {
        manifest.instances = instanceRecords;
    }
    if (scene.environment) {
        manifest.environment = scene.environment;
    }
    if (scene.tone_mapping) {
        manifest.tone_mapping = scene.tone_mapping;
    }
    writeText(folder + "/manifest.json", asciiJson(manifest, true) + "\n");
    timings.total = Date.now() - t0;
    const asSimulated = anim ? Object.keys(anim.caches).map(function (k) { return anim.caches[k].label; }) : [];
    return { ok: true, folder: folder, objects: written, warnings: warnings.slice(), notes: warnings.notes || [], timings: timings,
        cameras: cameraRecords.map(function (r) { return { id: r.id, label: r.label, animated: !!r.animation }; }),
        lights: lightRecords.map(function (r) { return { id: r.id, label: r.label }; }),
        groups: groupRecords.map(function (r) { return { id: r.id, label: r.label }; }),
        figures: families.filter(function (fam) { return !fam[0].entry.reference && !!groupsOf[nodeKey(fam[0].entry.node)]; })
            .map(function (fam) {
                const key = nodeKey(fam[0].entry.node);
                return { key: key, label: String(fam[0].entry.node.getLabel()), sliders: Object.keys(groupsOf[key]).sort(),
                    morphs: fam.asked, activeMorphs: !!(lastOf[key] || opts).activeMorphs };
            }),
        instances: drawn.instances.filter(function (n) { return !!n.record; }).map(function (n) {
            return { id: n.id, label: n.record.label, of: String(n.target.getLabel()),
                count: n.record.items ? n.record.items.length : 1 };
        }),
        animation: anim && !anim.still ? { fps: anim.timeline.fps, frames: anim.timeline.frame_count,
            objects: Object.keys(anim.byKey).length, caches: Object.keys(anim.caches).length } : null,
        still: still,
        simulation: simulated || asSimulated.length ? { ran: !!simulated, seconds: simulated ? simulated.seconds : 0,
            objects: asSimulated } : null };
}

module.exports = {
    PLUGIN_VERSION: PLUGIN_VERSION,
    FORMAT_VERSION: FORMAT_VERSION,
    exportPackage: exportPackage,
    sliderGroups: sliderGroups,
    dforceItems: dforceItems,
    shapeGroups: shapeGroups,
    lastSent: lastSent,
    sceneCameras: sceneCameras,
    cameraRecord: cameraRecord, // dbb_import.js reads back the cameras it loads
    sceneLights: sceneLights,
    contentDirs: contentDirs,
    noteSculpt: noteSculpt, // dbb_import.js notes the morphs it loads
    restWorldMatrix: restWorldMatrix,
    asciiJson: asciiJson,
    writeText: writeText,
    readText: readText,
    smoother: smoother, // dbb_import.js sets and reads it on the clothing it loads
    smoothingState: smoothingState,
    SMOOTHING_TYPES: SMOOTHING_TYPES,
    folderOf: folderOf,
    settle: settle,
    setRestChannels: setRestChannels,
    setRestPose: setRestPose,
    setRestSliders: setRestSliders,
    restorePose: restorePose,
    keepKeys: keepKeys,
};
