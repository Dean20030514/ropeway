// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Props made in Blender as Daz Studio shows them, against what Blender said of them (tests/blender/make_props.py,
// expected.json); for props.dsa and props_again.dsa.
"use strict";

const LIMIT_CM = 0.001;

// What a node shows, compared with what Blender said of it.
function look(node, want, materials, iray) {
    const o = node.getObject();
    o.forceCacheUpdate(node, false);
    const cached = o.getCachedGeom(), shape = o.getCurrentShape(), mesh = shape.getGeometry();
    const r = { label: String(node.getLabel()), name: String(node.getName()), vertices: mesh.getNumVertices(),
        faces: mesh.getNumFacets(), problems: [] };
    const bad = function (what) { if (r.problems.length < 6) { r.problems.push(what); } };
    if (r.vertices !== want.vertices.length || r.faces !== want.faces.length) {
        bad("other numbers of vertices or faces");
        return r;
    }
    r.cm = 0;
    for (let i = 0; i < r.vertices; i++) {
        const v = cached.getVertex(i), w = want.vertices[i];
        r.cm = Math.max(r.cm, Math.abs(v.x - w[0]), Math.abs(v.y - w[1]), Math.abs(v.z - w[2]));
    }
    const at = node.getWSPos(); // of its origin, the point it turns about
    r.origin_cm = Math.max(Math.abs(at.x - want.origin[0]), Math.abs(at.y - want.origin[1]), Math.abs(at.z - want.origin[2]));
    const scale = node.getWSScale();
    r.scale = [scale.m11, scale.m22, scale.m33].map(function (x) { return Math.round(x * 1e6) / 1e6; });
    const parent = node.getNodeParent();
    r.parent = parent ? String(parent.getLabel()) : null;
    const uvs = mesh.getUVs();
    r.uv = 0;
    for (let i = 0; i < r.faces; i++) {
        const f = mesh.getFacet(i), w = want.faces[i];
        const quad = f.vertIdx4 >= 0 && f.vertIdx4 !== f.vertIdx3;
        let corners = [[f.vertIdx1, f.uvwIdx1], [f.vertIdx2, f.uvwIdx2], [f.vertIdx3, f.uvwIdx3]]
            .concat(quad ? [[f.vertIdx4, f.uvwIdx4]] : []);
        let first = 0;
        corners.forEach(function (c, k) { if (c[0] < corners[first][0]) { first = k; } });
        corners = corners.slice(first).concat(corners.slice(0, first));
        if (corners.map(function (c) { return c[0]; }).join() !== w.map(function (c) { return c[0]; }).join()) {
            bad("face " + i + " goes " + corners.join(" ") + " instead of " + w.join(" "));
            continue;
        }
        corners.forEach(function (c, k) {
            const p = uvs.getPnt2Vec(c[1]);
            r.uv = Math.max(r.uv, Math.abs(p.x - w[k][1]), Math.abs(p.y - w[k][2]));
        });
        const surface = String(shape.getMaterial(f.materialIndex).getName());
        if (surface !== want.materials[i]) { bad("face " + i + " is " + surface + " instead of " + want.materials[i]); }
    }
    r.surfaces = {};
    for (let i = 0; i < shape.getNumMaterials(); i++) {
        const m = shape.getMaterial(i), is = {}, should = materials[String(m.getName())];
        iray.propsOf(m).forEach(function (p) {
            const key = String(p.getName());
            if (!should || (should[key] === undefined && !(should.picture && should.picture[0] === key))) { return; }
            const c = p.inherits("DzColorProperty") ? p.getColorValue() : null;
            is[key] = c ? [c.red, c.green, c.blue] : p.getValue();
            const map = p.getMapValue ? p.getMapValue() : null;
            const file = map ? String(map.getFilename()).replace(/\\/g, "/") : "";
            if (file) { is[key + " picture"] = file; }
            if (should[key] !== undefined && [].concat(should[key]).some(function (x, j) {
                return Math.abs(x - [].concat(is[key])[j]) > (c ? 1.01 : 1e-5);
            })) { bad(m.getName() + " " + key + " is " + is[key] + " instead of " + should[key]); }
            if (should.picture && should.picture[0] === key
                && !(file.indexOf(should.picture[1]) >= 0 && new DzFileInfo(file).exists())) {
                bad(m.getName() + " " + key + " shows " + (file || "no picture"));
            }
        });
        Object.keys(should || {}).forEach(function (key) {
            if (is[key === "picture" ? should.picture[0] : key] === undefined) { bad(m.getName() + " has no " + key); }
        });
        r.surfaces[String(m.getName())] = { values: is, shader: String(m.className()) };
    }
    if (r.cm > LIMIT_CM) { bad("a vertex is " + r.cm + " cm off"); }
    if (r.origin_cm > LIMIT_CM) { bad("its origin is " + r.origin_cm + " cm off"); }
    if (r.uv > 1e-5) { bad("a UV is " + r.uv + " off"); }
    if (r.parent !== want.parent) { bad("it is in " + r.parent + " instead of " + want.parent); }
    return r;
}
// Daz calls a second one of a label "<label> (2)".
// Of the props among `list` (iray: iray_lib.js): { ok, cm (the worst), props: [look()] }.
function compare(list, exp, iray) {
    const r = { ok: true, cm: 0, uv: 0, props: [] };
    Object.keys(exp.props).forEach(function (label) {
        const n = list.filter(function (x) { return x.getObject() && String(x.getLabel()).replace(/ \(\d+\)$/, "") === label; })[0];
        const one = n ? look(n, exp.props[label], exp.materials, iray) : { label: label, problems: ["missing"] };
        r.props.push(one);
        r.ok = r.ok && !one.problems.length;
        r.cm = Math.max(r.cm, one.cm || 0, one.origin_cm || 0);
        r.uv = Math.max(r.uv, one.uv || 0);
    });
    return r;
}

module.exports = { compare: compare };
