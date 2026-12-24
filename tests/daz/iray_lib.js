// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Iray rendering for the tests/daz jobs of plan item 19 and later (taken from render_compare.dsa, which keeps its own
// copy): render settings by property name, Iray with a uniform dome, image size, rendering one camera to a file, and
// importing a generated OBJ. A job loads it with require(job.repoRoot + "/tests/daz/iray_lib.js").
"use strict";

function propsOf(holder) {
    const r = [];
    if (holder && holder.getNumProperties) {
        for (let i = 0; i < holder.getNumProperties(); i++) { r.push(holder.getProperty(i)); }
    }
    return r;
}

function renderHolders() {
    const rm = App.getRenderMgr();
    const list = [];
    const els = rm.getRenderElementObjects ? rm.getRenderElementObjects() : [];
    for (let i = 0; i < els.length; i++) { list.push(els[i]); }
    const r = rm.getActiveRenderer();
    if (r && r.getPropertyHolder) {
        const h = r.getPropertyHolder();
        if (h) { list.push(h); }
    }
    return list;
}

function findIn(holders, label) {
    for (const h of holders) {
        for (const p of propsOf(h)) {
            if (String(p.getLabel()) === label || String(p.getName()) === label) { return p; }
        }
    }
    return null;
}

function shown(p) {
    if (p.inherits("DzEnumProperty")) { return String(p.getItem(p.getValue())); }
    if (p.inherits("DzColorProperty")) { const c = p.getColorValue(); return [c.red, c.green, c.blue].join(","); }
    return String(p.getValue());
}

// Labels and enum items are translated in a localized Daz (the user's is Chinese): match property names, and give
// enum values as item indices.
function setProp(holders, label, value, log) {
    const p = findIn(holders, label);
    if (!p) { log[label] = "missing"; return false; }
    try {
        if (p.inherits("DzEnumProperty")) {
            if (typeof value !== "number" || value < 0 || value >= p.getNumItems()) { log[label] = "bad index " + value; return false; }
            p.setValue(value);
        } else if (p.inherits("DzBoolProperty")) {
            p.setBoolValue(!!value);
        } else {
            p.setValue(value);
        }
    } catch (e) {
        log[label] = "error: " + String(e);
        return false;
    }
    log[label] = shown(p);
    return true;
}

// Iray under a uniform dome from `opts.hdr` (Dome Only), tone mapping as plan item 5's comparison. opts: hdr,
// environment (dome intensity), cm2Factor, maxSamples, maxTimeSec, drawDome. Returns the tone mapper node.
function configureIray(opts, log) {
    const rm = App.getRenderMgr();
    const iray = rm.findRenderer("DzIrayRenderer");
    if (!iray) { throw new Error("no DzIrayRenderer"); }
    rm.setActiveRenderer(iray);
    const env = new DzEnvironmentNode();
    Scene.addNode(env);
    const tm = new DzTonemapperNode();
    Scene.addNode(tm);
    const hs = renderHolders().concat([env, tm]);
    const want = [
        ["Auto Headlamp", 0], // Never
        ["Rendering Quality Enable", false], ["Max Samples", opts.maxSamples], ["Max Time", opts.maxTimeSec],
        ["Post Denoiser Enable", false], ["Bloom Filter Enable", false],
        ["Tone Mapping Enable", true], ["Film ISO", 0], ["cm2 Factor", opts.cm2Factor || 1], ["Burn Highlights", 1],
        ["Crush Blacks", 0], ["Saturation", 1], ["Vignetting", 0], ["Gamma", 2.2],
        ["Environment Mode", 1], // Dome Only (items: Dome and Scene, Dome Only, Sun-Skies Only, Scene Only)
        ["Environment Intensity", opts.environment], ["Draw Dome", !!opts.drawDome], ["Draw Ground", false],
    ];
    want.forEach(function (w) { setProp(hs, w[0], w[1], log); });
    const map = findIn(hs, "Environment Map");
    if (!map) { throw new Error("no Environment Map property"); }
    map.setMap(App.getImageMgr().getImage(opts.hdr));
    const t = map.getMapValue ? map.getMapValue() : null;
    log["Environment Map"] = t ? String(t.getFilename()) : "no map";
    if (log["Film ISO"] !== "0" || log["Environment Map"] === "no map") {
        throw new Error("tone mapping or environment not set: ISO " + log["Film ISO"] + ", map " + log["Environment Map"]);
    }
    return tm;
}

// The render options' imageSize is what the render uses, General Render's Pixel Size follows it (2026-12-10,
// tests/daz/probe_camera_load.dsa step render_size_2; plan item 5 thought otherwise). The setters before it change
// nothing in DS 6.26 and stay because plan item 5's and 19's runs were made with them.
function setImageSize(opts, w, h, log) {
    const general = renderHolders();
    setProp(general, "Constrain Proportions", false, log);
    const size = findIn(general, "Pixel Size");
    const aspect = findIn(general, "Aspect Ratio");
    const tries = [
        function () { size.setValue(new Point(w, h)); },
        function () { size.setValue(0, w); size.setValue(1, h); },
    ];
    for (let i = 0; i < tries.length && size; i++) {
        try { tries[i](); } catch (e) { log["pixelSize " + i] = String(e); }
        const v = size.getValue();
        log.pixelSize = String(v && v.x !== undefined ? [v.x, v.y] : v);
        if (v && v.x === w && v.y === h) { break; }
    }
    if (aspect) {
        try { aspect.setValue(0, w); aspect.setValue(1, h); } catch (e) {
            try { aspect.setValue(new Point(w, h)); } catch (e2) { log.aspectRatio = String(e2); }
        }
    }
    try { opts.isAspectConstrained = false; } catch (e) { log.aspectConstrained = String(e); }
    try { opts.aspectWidth = w; opts.aspectHeight = h; } catch (e) { log.aspectWH = String(e); }
    try { opts.imageSize = new Size(w, h); } catch (e) { log.imageSize = String(e); }
    log.optsImageSize = String(opts.imageSize);
}

// Renders the current frame through `cam` into `file` (PNG). size: [w, h], or null to keep the render settings' size
// (a camera with its own dimensions brings them).
function render(cam, file, log, size) {
    const rm = App.getRenderMgr();
    const opts = rm.getRenderOptions();
    opts.renderImgToId = DzRenderOptions.DirectToFile;
    opts.renderImgFilename = file;
    try { opts.renderViewport = false; } catch (e) { log.renderViewport = String(e); }
    if (size) { setImageSize(opts, size[0], size[1], log); }
    // the options' camera alone was ignored (renders came from the viewport's camera): switch the view too
    try { MainWindow.getViewportMgr().getActiveViewport().get3DViewport().setCamera(cam); } catch (e) { log.viewCamera = String(e); }
    opts.camera = cam;
    log.camera = opts.camera ? String(opts.camera.getName()) : "null";
    try { opts.isCurrentFrameRender = true; } catch (e) { log.currentFrame = String(e); }
    const t = Date.now();
    const ok = rm.doRender(opts);
    log.seconds = (Date.now() - t) / 1000;
    log.doRender = String(ok);
    log.written = new DzFileInfo(file).exists();
    if (!log.written) { throw new Error("no image written: " + file); }
}

function selectOnly(node) {
    Scene.selectAllNodes(false);
    if (node) { node.select(true); Scene.setPrimarySelection(node); }
}

function sceneKeys() {
    const known = {};
    for (let i = 0; i < Scene.getNumNodes(); i++) { known[String(Scene.getNode(i).elementID)] = true; }
    return known;
}

// One OBJ file as one node, every importer option explicit (Daz keeps the importer's last preset), 1 unit = 1 cm,
// Y up.
function importObj(path) {
    const imp = App.getImportMgr().findImporterByClassName("DzObjImporter");
    const s = new DzFileIOSettings();
    imp.getDefaultOptions(s);
    s.setFloatValue("Scale", 1.0);
    s.setStringValue("LatAxis", "X");
    s.setStringValue("VertAxis", "Y");
    s.setStringValue("DepthAxis", "Z");
    s.setBoolValue("InvertLat", false);
    s.setBoolValue("InvertVert", false);
    s.setBoolValue("InvertDepth", false);
    s.setBoolValue("IncludeVT", true);
    s.setBoolValue("IncludeF", true);
    s.setBoolValue("IncludeL", true);
    s.setBoolValue("IncludeG", true);
    s.setBoolValue("IncludeO", false);
    s.setBoolValue("IncludeUsemtl", true);
    s.setBoolValue("IncludeMtllib", false);
    s.setBoolValue("AutoAdapt", false);
    s.setIntValue("RunSilent", 1);
    const known = sceneKeys();
    selectOnly(null);
    const err = imp.readFile(path, s);
    processEvents();
    const code = err && err.valueOf ? err.valueOf() : err;
    const added = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        const n = Scene.getNode(i);
        if (!known[String(n.elementID)] && n.getObject()) { added.push(n); }
    }
    if (code || added.length !== 1) { throw new Error("OBJ import of " + path + ": error " + code + ", " + added.length + " nodes"); }
    return added[0];
}

function matrixOf(node) {
    const m = node.getWSTransform();
    return [[m.m11, m.m12, m.m13, m.m14], [m.m21, m.m22, m.m23, m.m24], [m.m31, m.m32, m.m33, m.m34], [0, 0, 0, 1]];
}

module.exports = {
    propsOf: propsOf, renderHolders: renderHolders, findIn: findIn, setProp: setProp, configureIray: configureIray,
    setImageSize: setImageSize, render: render, selectOnly: selectOnly, importObj: importObj, matrixOf: matrixOf,
};
