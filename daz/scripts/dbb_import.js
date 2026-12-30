// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// "Blender to Daz" loader: brings the morphs, shape presets, pose presets, displacement maps, clothing, props and
// cameras of a blender_to_daz package (spec/FORMAT.md, format 0.12) into the current scene.
// CommonJS module (Daz Studio 6.26 supports require()): const dbbIn = require("./dbb_import.js");
//   dbbIn.loadPackage({ manifest: "C:/.../manifest.json", morphs: true, shape: true, pose: true, maps: true,
//                       clothing: true, cameras: true, camera: true })
// returns { ok, manifest, morphs: [{ name, label, group, figure, value, updated, mapped }],
//           shapes: [{ name, figure, channels, sliders, changed, unlocked }],
//           poses: [{ name, figure, channels, sliders, changed, unlocked }],
//           maps: [{ name, figure, material, file, gamma, strength, min, max, subd_level, render_level, replaced }],
//           clothing: [{ name, label, figure, vertices, bones, template, fit_error, saved, smoothing, content_type,
//                        replaced }],
//           props: [{ name, label, vertices, surfaces, parent, saved }],
//           cameras: [{ id, name, label, created, animated, frames, problems }],
//           timeline, scene: { camera, render_size } (camera: the viewport's now, unless camera: false),
//           warnings: [...], timings: {...} }.
// Cameras (plan item 19.3) go onto the scene's camera of the same name (one that came from Daz), else a new one; the
// active one (else the first) becomes the viewport's camera and the render settings get its size. Undo removes a
// camera it made; the viewport camera and render size are not part of the undo step.
// A package with a timeline (plan item 10.2) keys its pose presets at every frame: Daz takes the frame rate and range
// (timeline: { fps, start_frame, frame_count, current_frame } as set, else null) and each pose also has frames, keys
// and blocked: [{ channel, frame, frames, value, target, limited }], the channels that did not reach the preset's
// value (limited: held by their limits) from their first such frame on.
// Undo: wrapped in one hold (UndoStack.beginHold() / accept(), as loadOrPutBack does) the load is one undo step
// (checked with pose presets, animated ones and their timeline included: undo gives the frame rate, ranges and time
// back, tests/daz/undo_timeline.dsa); without a hold Daz records only its own file loads, one entry each. Clothing that
// is not saved in the content library stays after undo (loadClothing); so does a morph, at 0.
//   dbbIn.loadOrPutBack({...}) is the same as one undo step, and puts the scene back when not all of it loads.
//
// Measured in Daz Studio 6.26 (tests/daz/probe_load.dsa, docs/ai/agents/platform-facts.md):
// - a morph asset merged with openFile() needs its scene instance to name a parent: a small loader .duf (written
//   into the package folder) attaches the morph file to the selected figure; this works from folders that are not
//   content directories too;
// - merging the same morph file again keeps Daz's cached deltas, so a morph that is already on the figure gets its
//   deltas replaced in place (DzMorphDeltas);
// - a pose preset sets raw channel values: what ERC adds (Genesis 9's eye convergence) comes on top, and locked
//   channels do not change. The preset's channel values are what Blender showed, so every channel is then set so that
//   Daz shows that value (locked channels are unlocked for it and locked again), its raw value from before the preset
//   kept when that shows it (channels the pose drives). Its modifier values (the sliders, spec/FORMAT.md "Sliders")
//   are own values, as in Daz's own expression presets, and are set first.
"use strict";

const dbb = require("./dbb_export.js");

const FORMAT = "dazblender-exchange";
const FORMAT_VERSION = "0.12";
const TOLERANCE = 1e-4; // degrees, cm or scale units: channels closer than this count as reached
// degrees or cm: a value at most this far outside the limits of a channel is Blender's single precision, not a pose
// (Genesis 9's face rigs move 0 to 0; 7e-4 cm there after a shape applied in Blender, plan item 21.2): the channel
// stays at its limit, as a double click leaves it, without a warning
const LIMIT_SLACK = 0.01;
const CHANNELS = {
    rotation: { x: "getXRotControl", y: "getYRotControl", z: "getZRotControl" },
    translation: { x: "getXPosControl", y: "getYPosControl", z: "getZPosControl" },
    scale: { x: "getXScaleControl", y: "getYScaleControl", z: "getZScaleControl", general: "getScaleControl" },
};

// ---------------------------------------------------------------- files

function readJson(path) {
    const text = dbb.readText(path);
    if (text === null) {
        throw new Error("cannot read " + path);
    }
    if (text.charCodeAt(0) === 0x1f) {
        throw new Error(path + " is compressed; this loader reads the uncompressed files the Blender add-on writes");
    }
    return JSON.parse(text);
}

function fileUrl(path) {
    // a file outside the content directories, as Daz writes it: /C%3A/Users/.../x.dsf
    return "/" + String(path).replace(/\\/g, "/").split("/").map(encodeURIComponent).join("/");
}

function readManifest(path) {
    const m = readJson(path);
    if (!m || m.format !== FORMAT) {
        throw new Error(path + " is not a Ropeway exchange package");
    }
    if (m.format_version !== FORMAT_VERSION) {
        throw new Error(path + " has format " + m.format_version + "; this script reads " + FORMAT_VERSION
            + " (close both programs, run ropeway.exe of the newer package and choose 1)");
    }
    if (m.direction !== "blender_to_daz") {
        throw new Error(path + " was written for Blender (direction " + m.direction + "), not for Daz");
    }
    return m;
}

// ---------------------------------------------------------------- scene

function rootFigure(node) {
    let n = node;
    while (n && n.inherits && n.inherits("DzBone")) { // a selected bone stands for its figure
        n = n.getSkeleton ? n.getSkeleton() : n.getNodeParent();
    }
    while (n && n.getFollowTarget && n.getFollowTarget()) {
        n = n.getFollowTarget();
    }
    return n && n.inherits && n.inherits("DzFigure") ? n : null;
}

function figures(followersToo) {
    const out = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        const n = Scene.getNode(i);
        if (n.inherits("DzFigure") && (followersToo || !n.getFollowTarget())) {
            out.push(n);
        }
    }
    return out;
}

function geometryUri(node) {
    try {
        return String(node.getObject().getCurrentShape().getGeometry().assetUri);
    } catch (e) {
        return "";
    }
}

function findTarget(asset, preferred, auto) {
    // the figure a morph or pose belongs to: same geometry asset (morphs; fitted figures such as geografts too), then
    // the selected figure or the one fitted to it, the same label, or the only candidate. `auto`: the user did not ask
    // for this one now, and what is selected may have to do with another: the label comes first
    const byGeometry = !!asset.target_geometry_url;
    const cands = figures(byGeometry).filter(function (n) {
        return !byGeometry || geometryUri(n) === asset.target_geometry_url;
    });
    const mine = preferred ? cands.filter(function (n) { return n === preferred || rootFigure(n) === preferred; }) : [];
    const byLabel = cands.filter(function (n) { return String(n.getLabel()) === asset.target_label; });
    const one = (auto ? [byLabel, mine, cands] : [mine, byLabel, cands]).filter(function (l) { return l.length === 1; })[0];
    if (one) {
        return one[0];
    }
    const e = new Error(cands.length === 0
        ? "no figure in the scene matches " + asset.target_label + " (load it first)"
        : "several figures match " + asset.target_label + ": select the one to use");
    e.noFigure = true; // the user can put that right and load the package then
    throw e;
}

function saveSelection() {
    const nodes = [];
    for (let i = 0; i < Scene.getNumSelectedNodes(); i++) {
        nodes.push(Scene.getSelectedNode(i));
    }
    return { nodes: nodes, primary: Scene.getPrimarySelection() };
}

function restoreSelection(saved) {
    const there = {}; // an older garment is not (loadClothing)
    sceneNodes().forEach(function (n) { there[elementKey(n)] = true; });
    Scene.selectAllNodes(false);
    saved.nodes.filter(function (n) { return there[elementKey(n)]; }).forEach(function (n) { n.select(true); });
    if (saved.primary && there[elementKey(saved.primary)]) {
        Scene.setPrimarySelection(saved.primary);
    }
}

function selectOnly(node) {
    Scene.selectAllNodes(false);
    node.select(true);
    Scene.setPrimarySelection(node);
}

// ---------------------------------------------------------------- morphs

function ferryMorph(m, data, path) {
    // whether m, a morph named like the one in the morph file `data` (at `path`), is one Ropeway loaded before (plan item
    // 39). Loaded from a morph file: that file, or one at the same place under any content directory (the asset id
    // "/data/.../Morphs/DazBlenderBridge/<name>.dsf", or a file URL ending in it). Otherwise Daz names it "#<name>" (its
    // deltas were replaced in this scene) or "<scene>.duf#<name>" (a scene saved with it): then it is in that file's
    // group. A user's own morph of that name is neither (platform-facts.md "Daz: loading what Blender wrote").
    const uri = slashed(decodeURIComponent(String(m.assetUri || "").split("#")[0])).toLowerCase();
    if (/\.dsf$/.test(uri)) {
        const id = decodeURIComponent(String(data.asset_info.id)).toLowerCase();
        return uri === ("/" + slashed(path)).toLowerCase()
            || (uri.length >= id.length && uri.slice(uri.length - id.length) === id);
    }
    return String(m.getValueControl().getPath()) === String(data.modifier_library[0].group);
}

// The file Daz Studio loads instead of `asset`'s: the same place in a content directory that comes before (root plan item
// 133, platform-facts.md "Daz: loading what Blender wrote"), or null
function fileBefore(asset) {
    const path = slashed(asset.path), dir = slashed(asset.content_dir).replace(/\/+$/, "");
    const first = App.getContentMgr().getAbsolutePaths(DzContentMgr.NativeDirs, path.slice(dir.length))[0];
    return first && slashed(first).toLowerCase() !== path.toLowerCase() ? slashed(first) : null;
}

function slashed(path) {
    return String(path).replace(/\\/g, "/");
}

function putDeltas(m, lib) {
    const d = m.getDeltas();
    if (d.usesDeferredLoading()) {
        d.loadDeltas();
    }
    d.removeAllDeltas();
    lib.morph.deltas.values.forEach(function (v) { d.addDelta(v[0], new DzVec3(v[1], v[2], v[3])); });
    m.getValueControl().setMinMax(lib.channel.min, lib.channel.max);
}

function loadMorph(fig, asset, packageDir, warnings, replaced) {
    const data = readJson(asset.path);
    const lib = data.modifier_library && data.modifier_library[0];
    if (!lib || !lib.morph) {
        throw new Error(asset.path + " holds no morph");
    }
    const name = String(lib.id);
    const obj = fig.getObject();
    const nv = obj.getCurrentShape().getGeometry().getNumVertices();
    if (lib.morph.vertex_count !== nv) {
        throw new Error("made for " + lib.morph.vertex_count + " vertices, " + fig.getLabel() + " has " + nv
                + ": select the figure it came from; if its mesh has changed, send it to Blender again");
    }
    const cm = App.getContentMgr();
    const mapped = !!cm.contentDirectoryIsMapped(asset.content_dir);
    const before = mapped ? fileBefore(asset) : null;
    let m = obj.findModifier(name);
    const updated = !!m;
    if (m) {
        // loaded before (an earlier export of the same shape key): Daz keeps the old deltas cached, replace them
        if (!ferryMorph(m, data, asset.path)) {
            const uri = decodeURIComponent(String(m.assetUri || "").split("#")[0]);
            throw new Error("already a morph of " + fig.getLabel() + " (" + uri + "); rename the shape key in Blender");
        }
        const d = m.getDeltas();
        if (d.usesDeferredLoading()) {
            d.loadDeltas();
        }
        const slider = m.getValueControl();
        if (replaced) {
            replaced.push({ morph: m, deltas: d.copyDeltas(), slider: slider, min: slider.getMin(), max: slider.getMax() });
        }
        putDeltas(m, lib);
    } else {
        const url = (mapped ? String(data.asset_info.id) : fileUrl(asset.path)) + "#" + encodeURIComponent(name);
        // one loader per figure: a geograft and its target get morphs of the same name
        const owner = String(fig.getName()).replace(/[^A-Za-z0-9_.-]/g, "_");
        const loader = packageDir + "/loaders/" + name + "-" + owner + ".duf";
        new DzDir(packageDir).mkpath(packageDir + "/loaders");
        dbb.writeText(loader, dbb.asciiJson({
            file_version: "0.6.0.0",
            asset_info: { id: fileUrl(loader), type: "scene_subset", contributor: { author: "DazBlenderBridge" } },
            scene: { modifiers: [{ id: name + "-1", url: url, parent: "name://@selection:" }] },
        }, true));
        selectOnly(fig);
        cm.openFile(loader, true);
        dbb.settle();
        m = obj.findModifier(name);
        if (!m) {
            throw new Error("Daz did not load " + asset.path + " (see Help > Troubleshooting > View Log File)");
        }
        if (!mapped) {
            warnings.push(name + ": " + asset.content_dir + " is not a Daz content directory, so Daz will not load "
                + "this morph with the figure next time; add it in Edit > Preferences > Content > Content Directory Manager");
        }
        if (before) {
            putDeltas(m, lib);
        }
    }
    if (before) {
        warnings.push(name + ": Daz Studio finds an older file of it first, " + before + ", and will load that one with the "
            + "figure next time; delete it if you do not need it");
    }
    dbb.noteSculpt(fig, name, String(lib.group));
    // the value is set once every morph of the package is loaded (loadPackage): dialling a figure's morph first would
    // let Daz project it onto a geograft that is about to get its own morph of that name
    const ctl = m.getValueControl();
    return {
        ctl: ctl,
        info: { name: name, label: String(ctl.getLabel()), group: String(ctl.getPath()), figure: String(fig.getLabel()),
            value: ctl.getValue(), updated: updated, mapped: mapped },
    };
}

function withLimitsOff(p, fn) {
    // fn()'s result, run with p's limits off for the moment. Daz clamps a property's own value plus what drives it (ERC,
    // a property it follows) to the limits, so at a limit what Daz shows minus the own value is not what the drivers
    // add (tests/daz/probe_pose_load.dsa: a lower eyelid left at its limit by an earlier pose kept twice the value; a
    // geograft's morph at 1 following its target's at 1 shows 1 with the own value 1 or 0)
    const clamped = p.isClamped();
    if (clamped) {
        p.setIsClamped(false);
    }
    try {
        return fn();
    } finally {
        if (clamped) {
            p.setIsClamped(true);
        }
    }
}

function showValue(ctl, value) {
    // sets the own value of `ctl` at which it shows `value`
    withLimitsOff(ctl, function () {
        const off = value - ctl.getValue();
        if (Math.abs(off) > TOLERANCE) {
            setStill(ctl, ctl.getRawValue() + off);
        }
    });
}

function presetTargets(fig, duf, make) {
    // { targets, missing }: make(animation, presetTarget(...)) for each channel of the preset `duf` found on fig; the
    // urls of those not found
    const targets = [];
    const missing = [];
    (duf.scene && duf.scene.animations || []).forEach(function (a) {
        const c = presetTarget(fig, a.url);
        if (c) {
            targets.push(make(a, c));
        } else {
            missing.push(a.url);
        }
    });
    return { targets: targets, missing: missing };
}

// a preset channel's value `v` (own or shown) is not `want`, and no limit holds it near
function misses(t, v, want) {
    return Math.abs(v - want) > TOLERANCE && (t.own || !heldNear(t.prop, want));
}

function outsideLimits(prop, want) {
    return prop.isClamped() && (want < prop.getMin() || want > prop.getMax());
}

function limitsNote(prop) {
    return " (outside its limits " + prop.getMin() + " to " + prop.getMax() + "; turn limits off to reach it)";
}

function warnMissing(asset, fig, missing, warnings) {
    if (missing.length) {
        warnings.push(asset.name + ": " + missing.length + " channels not found on " + fig.getLabel() + ", e.g. "
            + missing[0]);
    }
}

// ---------------------------------------------------------------- poses

// name://@selection[/<bone>]:?<channel>/<axis>/value (a node's channel) or name://@selection#<modifier>:?value/value
const URL_PATTERN = /^name:\/\/@selection(?:\/([^:#?]+))?(?:#([^:?]+))?:\?([a-z]+)(?:\/([a-z]+))?\/value$/;

function channelOf(fig, url) {
    // the property a preset URL sets, or null
    const t = presetTarget(fig, url);
    return t ? t.prop : null;
}

function presetTarget(fig, url) {
    // { prop, own } a preset URL sets, or null: own for a modifier's value (a slider or morph), checked against its own
    // value; not own for a bone's or the figure's channel, checked against what Daz shows (see applyPose). The preset
    // holds own values of both, as Daz's own presets do.
    const p = URL_PATTERN.exec(url);
    if (!p) {
        return null;
    }
    if (p[2]) {
        if (p[3] !== "value" || p[4]) {
            return null;
        }
        // Genesis 9's pose controls: a modifier of that name, or else a property of the figure node
        const name = decodeURIComponent(p[2]);
        const mod = fig.getObject() ? fig.getObject().findModifier(name) : null;
        const prop = mod && mod.getValueControl ? mod.getValueControl() : fig.findProperty(name);
        return prop ? { prop: prop, own: true } : null;
    }
    const node = p[1] ? fig.findBone(decodeURIComponent(p[1])) : fig;
    const getter = p[4] && CHANNELS[p[3]] && CHANNELS[p[3]][p[4]];
    return node && getter && node[getter] ? { prop: node[getter](), own: false } : null;
}

function heldNear(prop, want) {
    // true when the limits of `prop` keep it at most LIMIT_SLACK from `want` and it shows that limit
    if (!prop.isClamped()) {
        return false;
    }
    const edge = want < prop.getMin() ? prop.getMin() : want > prop.getMax() ? prop.getMax() : null;
    return edge !== null && Math.abs(want - edge) <= LIMIT_SLACK && Math.abs(prop.getValue() - edge) <= TOLERANCE;
}

// The preset moves the figure node to its place in the world (AssetEntry.in_world), and here something holds it.
function warnHeld(fig, asset, warnings) {
    const holder = asset.in_world && fig.getNodeParent();
    if (holder && !unmoved(holder)) {
        warnings.push(asset.name + ": " + fig.getLabel() + " is in " + holder.getLabel() + ", which Blender does not have: "
            + "its own movement is off by where that stands (send both to Blender, then it fits)");
    }
}

function applyPose(fig, asset, warnings) {
    // Daz loads the preset as a double click does: its values become the own values, and Daz adds what formulas give.
    // Then every channel must show what Blender showed (spec/FORMAT.md "DSON assets written by Blender to Daz"):
    // `asset.shown` where formulas add to the own value, else the preset's value. Only a channel that shows something
    // else (a formula Blender evaluates otherwise, a figure changed since it was sent, a limit) gets another own value.
    const duf = readJson(asset.path);
    const shown = asset.shown || {};
    const found = presetTargets(fig, duf, function (a, c) {
        const value = a.keys[0][1];
        return { url: a.url, prop: c.prop, own: c.own, value: value, shown: shown[a.url] ? shown[a.url][0] : value };
    });
    const targets = found.targets;
    warnHeld(fig, asset, warnings);
    selectOnly(fig);
    App.getContentMgr().openFile(asset.path, true);
    dbb.settle();
    const changed = {}, unlocked = {};
    function setRaw(t, raw) {
        if (withUnlocked(t.prop, function () { t.prop.setValue(raw); })) {
            unlocked[t.url] = true;
        }
        changed[t.url] = true;
    }
    // Every own value as the preset has it: Daz's own loading leaves locked channels as they were. Not where the
    // limits keep the channel within LIMIT_SLACK (Genesis 9's face rigs are locked too: set unlocked, the noise moved
    // the face 0.001 cm from what a double click gives)
    targets.forEach(function (t) {
        if (misses(t, t.prop.getRawValue(), t.value)) {
            setRaw(t, t.value);
        }
    });
    // Then the channels that do not show what Blender showed get the raw value at which they do. Several passes,
    // because a channel can drive others.
    for (let pass = 0; pass < 4; pass++) {
        let off = 0;
        targets.forEach(function (t) {
            if (!t.own && misses(t, t.prop.getValue(), t.shown)) {
                off++;
                withLimitsOff(t.prop, function () { setRaw(t, t.prop.getRawValue() + t.shown - t.prop.getValue()); });
            }
        });
        if (off === 0) {
            break;
        }
    }
    dbb.settle();
    targets.forEach(function (t) {
        const v = t.own ? t.prop.getRawValue() : t.prop.getValue();
        const want = t.own ? t.value : t.shown;
        if (misses(t, v, want)) {
            warnings.push(asset.name + ": " + t.url.replace("name://@selection", "") + " is " + v.toFixed(4)
                + " instead of " + want.toFixed(4) + (outsideLimits(t.prop, want) ? limitsNote(t.prop) : ""));
        }
    });
    warnMissing(asset, fig, found.missing, warnings);
    return {
        name: asset.name, figure: String(fig.getLabel()), channels: targets.length,
        sliders: targets.filter(function (t) { return t.own; }).length,
        changed: Object.keys(changed).length, unlocked: Object.keys(unlocked).length,
    };
}

function applyShape(fig, asset, warnings) {
    // A shape preset (plan item 21.2c): every shape slider's own value, loaded and checked as a pose preset's sliders
    // (applyPose), at frame 0: Daz keys the current time when it is not 0 (platform-facts.md "Daz: animation"), and a
    // shape is the same at every frame. A slider with keys of its own gets frame 0's value only (a warning).
    const duf = readJson(asset.path);
    const keyed = [];
    (duf.scene && duf.scene.animations || []).forEach(function (a) {
        const t = presetTarget(fig, a.url);
        if (t && t.prop.getNumKeys && t.prop.getNumKeys() > 1) {
            keyed.push(a.url.replace("name://@selection", ""));
        }
    });
    const time = Scene.getTime();
    Scene.setTime(0);
    try {
        const r = applyPose(fig, asset, warnings);
        if (keyed.length) {
            warnings.push(asset.name + ": " + keyed.length + " shape sliders of " + fig.getLabel()
                + " are animated; only frame 0 was set, e.g. " + keyed[0]);
        }
        return r;
    } finally {
        Scene.setTime(time);
    }
}

// ---------------------------------------------------------------- animated poses (plan item 10.2)

const TICKS_PER_SECOND = 4800;

function setTimeline(timeline, warnings) {
    // Daz Studio's frame rate, animation range and play range from the package's timeline (spec/FORMAT.md
    // "Animation"). Daz keeps the play range within the animation range, also while undoing, which replays these
    // changes backwards: the animation range first takes in both the old and the new ranges, then the play range is
    // set, then the animation range, so the old play range comes back inside the old animation range (setting the
    // animation range first left the undone play range cut to the new one; reported by the AI side 2026-12-07)
    const exact = TICKS_PER_SECOND / timeline.fps;
    const step = Math.max(1, Math.round(exact));
    if (Math.abs(exact - step) > 1e-6) {
        warnings.push("Daz Studio's frame rate is 4800 over a whole number: " + timeline.fps + " fps became "
            + (TICKS_PER_SECOND / step).toFixed(3) + " fps");
    }
    Scene.setTimeStep(step);
    const start = timeline.start_frame * step;
    const end = (timeline.start_frame + timeline.frame_count - 1) * step;
    const was = Scene.getAnimRange();
    Scene.setAnimRange(new DzTimeRange(Math.min(was.start, start), Math.max(was.end, end)));
    Scene.setPlayRange(new DzTimeRange(start, end));
    Scene.setAnimRange(new DzTimeRange(start, end));
    return { step: step, start: start, end: end, frames: timeline.frame_count, first: timeline.start_frame };
}

function frameValues(keys, timeline, url) {
    // the preset's value at every frame of the timeline: one key [seconds, value] per frame, or one for all
    const out = [];
    if (keys.length === 1) {
        for (let i = 0; i < timeline.frame_count; i++) {
            out.push(keys[0][1]);
        }
        return out;
    }
    const byFrame = {};
    keys.forEach(function (k) { byFrame[Math.round(k[0] * timeline.fps)] = k[1]; });
    for (let i = 0; i < timeline.frame_count; i++) {
        const v = byFrame[timeline.start_frame + i];
        if (v === undefined) {
            throw new Error(url + " has no key at frame " + (timeline.start_frame + i));
        }
        out.push(v);
    }
    return out;
}

function hasKeysIn(prop, start, end) {
    for (let i = 0; i < prop.getNumKeys(); i++) {
        const t = prop.getKeyTime(i);
        if (t >= start && t <= end) {
            return true;
        }
    }
    return false;
}

// Whether what hangs on `node` is where its own channels put it in the world.
function unmoved(node) {
    return dbb.restWorldMatrix(node).every(function (row, i) {
        return row.every(function (v, j) { return Math.abs(v - (i === j ? 1 : 0)) < 1e-4; });
    });
}

function applyAnimatedPose(fig, asset, timeline, range, warnings) {
    // Every frame of the range as applyPose sets one pose: the preset's own values, then each channel that does not
    // show what Blender showed (`asset.shown`, else the preset's value) gets the own value at which it does. A
    // property is left as it is while it has the preset's own value and Daz shows what it should with it; from the
    // first frame where it does not, it is keyed at every frame, the frames before with the raw values they had, so no
    // key changes a frame already set. Keys are linear.
    const duf = readJson(asset.path);
    const shown = asset.shown || {};
    const found = presetTargets(fig, duf, function (a, c) {
        const values = frameValues(a.keys, timeline, a.url);
        const s = shown[a.url];
        return { url: a.url, prop: c.prop, own: c.own, values: values,
            shown: !s ? values : values.map(function (_v, i) { return s.length === 1 ? s[0] : s[i]; }),
            keyed: false, setAt: -1, raws: [], off: null };
    });
    const targets = found.targets;
    warnHeld(fig, asset, warnings);
    const n = range.frames;
    const unlocked = {};
    function unlocking(t, fn) {
        if (withUnlocked(t.prop, fn)) {
            unlocked[t.url] = true;
        }
    }
    function timeOf(i) {
        return range.start + i * range.step;
    }
    function key(t, i, raw) {
        unlocking(t, function () {
            if (!t.keyed) {
                t.keyed = true;
                for (let j = 0; j < i; j++) {
                    t.prop.setValue(timeOf(j), t.raws[j]);
                }
            }
            t.prop.setValue(timeOf(i), raw);
        });
        t.setAt = i;
    }
    function keyShown(t, i) {
        // keys the raw value at which Daz shows `t.shown[i]`; false when that is the raw value it has (a limit keeps
        // the channel from the value)
        return withLimitsOff(t.prop, function () {
            const raw = t.prop.getRawValue();
            const want = raw + t.shown[i] - t.prop.getValue();
            if (Math.abs(want - raw) <= TOLERANCE * 1e-3) {
                return false;
            }
            key(t, i, want);
            return true;
        });
    }
    // the keys the preset's properties have inside the range go
    targets.forEach(function (t) {
        if (hasKeysIn(t.prop, range.start, range.end)) {
            unlocking(t, function () { t.prop.deleteKeys(new DzTimeRange(range.start, range.end)); });
        }
    });
    for (let i = 0; i < n; i++) {
        Scene.setTime(timeOf(i));
        targets.forEach(function (t) {
            if (t.keyed || misses(t, t.prop.getRawValue(), t.values[i])) {
                key(t, i, t.values[i]);
            }
        });
        for (let pass = 0; pass < 4; pass++) {
            let off = 0;
            targets.forEach(function (t) {
                if (!t.own && misses(t, t.prop.getValue(), t.shown[i]) && keyShown(t, i)) {
                    off++;
                }
            });
            if (off === 0) {
                break;
            }
        }
        targets.forEach(function (t) {
            if (t.keyed && t.setAt !== i) {
                key(t, i, t.prop.getRawValue()); // the frame as it is, so the next key cannot change it
            }
            t.raws.push(t.prop.getRawValue());
            const v = t.own ? t.prop.getRawValue() : t.prop.getValue();
            const want = t.own ? t.values[i] : t.shown[i];
            if (misses(t, v, want)) {
                if (!t.off) {
                    t.off = { frame: range.first + i, value: v, target: want, count: 0 };
                }
                t.off.count++;
            }
        });
    }
    let keys = 0;
    targets.forEach(function (t) {
        if (!t.keyed) {
            return;
        }
        keys += n;
        unlocking(t, function () {
            for (let k = 0; k < t.prop.getNumKeys(); k++) {
                const time = t.prop.getKeyTime(k);
                if (time >= range.start && time <= range.end) {
                    t.prop.setKeyInterpolationType(k, t.prop.InterpLinear);
                }
            }
        });
    });
    const blocked = [];
    targets.forEach(function (t) {
        if (!t.off) {
            return;
        }
        const limited = outsideLimits(t.prop, t.off.target);
        const channel = t.url.replace("name://@selection", "");
        blocked.push({ channel: channel, frame: t.off.frame, frames: t.off.count, value: t.off.value,
            target: t.off.target, limited: limited });
        warnings.push(asset.name + ": " + channel + " is " + t.off.value.toFixed(4) + " instead of "
            + t.off.target.toFixed(4) + " at frame " + t.off.frame + (t.off.count > 1 ? " (and " + (t.off.count - 1)
            + " more frames)" : "") + (limited ? limitsNote(t.prop) : ""));
    });
    warnMissing(asset, fig, found.missing, warnings);
    return {
        name: asset.name, figure: String(fig.getLabel()), channels: targets.length,
        sliders: targets.filter(function (t) { return t.own; }).length,
        changed: targets.filter(function (t) { return t.keyed; }).length, unlocked: Object.keys(unlocked).length,
        frames: n, keys: keys, blocked: blocked,
    };
}

// ---------------------------------------------------------------- displacement maps

const DISPLACEMENT = ["Displacement Strength", "Minimum Displacement", "Maximum Displacement",
    "SubD Displacement Level"];
const MAX_SUBD_DISPLACEMENT = 12;

function loadDisplacement(fig, asset, warnings) {
    // spec/FORMAT.md "Displacement maps": the map goes on the material's Iray Uber displacement (gamma 1, strength 1),
    // with its range and enough SubD Displacement Level for the render to reach the level it was baked at
    const shape = fig.getObject().getCurrentShape();
    let mat = null;
    for (let i = 0; i < shape.getNumMaterials() && !mat; i++) {
        if (String(shape.getMaterial(i).getName()) === asset.material) {
            mat = shape.getMaterial(i);
        }
    }
    if (!mat) {
        throw new Error(fig.getLabel() + " has no material " + asset.material + ": send the figure to Blender again");
    }
    const props = {};
    DISPLACEMENT.forEach(function (label) {
        const p = mat.findProperty(label) || mat.findPropertyByLabel(label);
        if (!p) {
            throw new Error(asset.material + " (" + mat.className() + ") has no " + label
                + " property: displacement maps need an Iray Uber material, so give it one");
        }
        props[label] = p;
    });
    if (!new DzFileInfo(asset.path).exists()) {
        throw new Error("the map " + asset.path + " is missing: send it from Blender again");
    }
    const strength = props["Displacement Strength"];
    const old = strength.getMapValue();
    const oldFile = old && old.getFilename ? String(old.getFilename()) : "";
    if (oldFile && oldFile !== asset.path) {
        warnings.push(fig.getLabel() + " / " + asset.material + ": displacement map " + oldFile + " replaced");
    }
    const tex = App.getImageMgr().getImage(asset.path);
    if (!tex) {
        throw new Error("Daz could not load " + asset.path + ": look at the picture, then send it from Blender again");
    }
    tex.setGamma(1.0); // the image manager's gamma 0 (automatic) would read the grey values as sRGB
    strength.setMap(tex);
    setStill(strength, 1);
    setStill(props["Minimum Displacement"], asset.displacement_min);
    setStill(props["Maximum Displacement"], asset.displacement_max);
    const render = shape.getSubDRenderLevel ? shape.getSubDRenderLevel() : 0;
    setStill(props["SubD Displacement Level"], Math.max(0, Math.min(MAX_SUBD_DISPLACEMENT, asset.detail_level - render)));
    return {
        name: asset.name, figure: String(fig.getLabel()), material: asset.material, file: String(tex.getFilename()),
        gamma: tex.getGamma(), strength: strength.getValue(), min: props["Minimum Displacement"].getValue(),
        max: props["Maximum Displacement"].getValue(), subd_level: props["SubD Displacement Level"].getValue(),
        render_level: render, replaced: oldFile || null,
    };
}

// ---------------------------------------------------------------- clothing

// AssetEntry.projection -> the end of a projection template folder's name (spec/FORMAT.md "Clothing")
const TEMPLATE_KINDS = {
    bodysuit_loose: "Bodysuit Loose", bodysuit_tight: "Bodysuit Tight", dress_loose: "Dress Loose",
    dress_tight: "Dress Tight", footwear: "Footwear", long_gloves: "Long Gloves",
};
const FIT_TOLERANCE = 0.1; // cm: a fitted item further than this from where it was modelled gets a warning

function projectionTemplate(fig, kind) {
    // the .dsf in <folder of the figure's .dsf>/Tools/Projection Templates/<prefix> <Kind>/, as the content path the
    // Transfer Utility takes (/data/DAZ 3D/Genesis 9/Base/Tools/Projection Templates/G9 Dress Loose/...dsf)
    const words = TEMPLATE_KINDS[kind];
    const uri = decodeURIComponent(String(fig.assetUri || "").split("#")[0]);
    if (!words || uri.indexOf("/data/") !== 0) {
        return null;
    }
    const base = uri.replace(/\/[^\/]*$/, "") + "/Tools/Projection Templates";
    const cm = App.getContentMgr();
    for (let i = 0; i < cm.getNumContentDirectories(); i++) {
        const root = String(cm.getContentDirectoryPath(i)).replace(/\\/g, "/");
        const dir = new DzDir(root + base);
        if (!dir.exists()) {
            continue;
        }
        const subs = dir.entryList(["*"], DzDir.Dirs | DzDir.NoDotAndDotDot).map(String).filter(function (n) {
            return n === words || n.slice(-words.length - 1) === " " + words;
        });
        for (let k = 0; k < subs.length; k++) {
            const files = new DzDir(root + base + "/" + subs[k]).entryList(["*.dsf"], DzDir.Files);
            if (files.length) {
                return base + "/" + subs[k] + "/" + files[0];
            }
        }
    }
    return null;
}

function sceneNodes() {
    const out = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        out.push(Scene.getNode(i));
    }
    return out;
}

function elementKey(node) {
    return node.elementID !== undefined ? String(node.elementID) : String(node.getName());
}

function worldPoints(node) {
    // the shape Daz draws (pose, morphs and node transform included)
    dbb.settle();
    const obj = node.getObject();
    obj.forceCacheUpdate(node, false);
    const g = obj.getCachedGeom();
    const pts = new Float64Array(g.getNumVertices() * 3);
    for (let i = 0; i < g.getNumVertices(); i++) {
        const p = g.getVertex(i);
        pts[3 * i] = p.x;
        pts[3 * i + 1] = p.y;
        pts[3 * i + 2] = p.z;
    }
    return pts;
}

function maxDistance(a, b) {
    let m = 0;
    for (let i = 0; i + 2 < Math.min(a.length, b.length); i += 3) {
        m = Math.max(m, Math.hypot(a[i] - b[i], a[i + 1] - b[i + 1], a[i + 2] - b[i + 2]));
    }
    return m;
}

function transfer(fig, prop, template, keepFaceGroups, smooth) {
    // Daz's Transfer Utility from the figure to the prop, every setting explicit: the script object's defaults differ
    // from the dialog's (DS 6.26: no binding, no fitting, no face groups)
    const tu = new DzTransferUtility();
    tu.setSilentImporters(true);
    tu.setSource(fig);
    tu.setSourceBaseCurrent();
    tu.setTarget(prop);
    if (template) {
        tu.setProjectionTemplatePath(template);
    }
    tu.setTransferTemplateMorphs(false);
    tu.setTransferBinding(true);
    tu.setTransferFaceGroups(!keepFaceGroups);
    tu.setAddSmoothModifier(!!smooth); // its channels are set after the fit (smoothClothing)
    tu.setTransferRegionGroups(true);
    tu.setTransferSelectionMap(true);
    tu.setTransferMorphs(false);
    tu.setFitToFigure(true);
    tu.setParentToFigure(true);
    tu.setAdjustTargetBase(true); // "Reverse Source Shape From Target": morphs on now come back through auto-follow
    if (!tu.doTransfer()) {
        return null;
    }
    dbb.settle();
    let out = null;
    try {
        out = tu.getTargetOutputFigure();
    } catch (e) {
        out = null;
    }
    return out;
}

function smoothingOf(node) {
    // what the item's smoothing modifier holds, as a Smoothing record plus the channels Ropeway leaves alone
    const m = dbb.smoother(node);
    if (!m) {
        return null;
    }
    const s = dbb.smoothingState(m);
    return {
        enabled: s.enabled, type: s.type, iterations: s.iterations,
        collision_item: s.item ? String(s.item.getLabel()) : null, collision_iterations: s.collision_iterations,
        interactive_update: s.interactive_update,
    };
}

function smoothClothing(item, fig, s, warnings) {
    // spec/FORMAT.md "Clothing": the mesh smoothing modifier as Daz's own clothing has it, Interactive Update off
    // (Iray renders the smoothing anyway; tests/daz/probe_smoothing.dsa)
    let m = dbb.smoother(item);
    if (!m) {
        m = new DzMeshSmoothModifier();
        item.getObject().addModifier(m);
    }
    const set = function (name, value) {
        const p = m.findProperty(name);
        if (!p) {
            throw new Error("the mesh smoothing modifier has no " + name);
        }
        setPropValue(p, value);
    };
    set("Enable Smoothing", true);
    set("Smoothing Type", dbb.SMOOTHING_TYPES[s.type]);
    set("Smoothing Iterations", s.iterations);
    set("Collision Iterations", s.collision_iterations);
    set("Interactive Update", false);
    m.setCollisionItem(s.collide ? fig : null);
    const got = smoothingOf(item);
    if (!got || !got.enabled || got.type !== s.type || got.iterations !== s.iterations
        || got.collision_iterations !== s.collision_iterations
        || got.collision_item !== (s.collide ? String(fig.getLabel()) : null)) {
        warnings.push(String(item.getLabel()) + ": Daz did not take the smoothing settings ("
            + JSON.stringify(got) + ")");
    }
}

function setContentType(item, type, warnings) {
    // spec/FORMAT.md "Clothing": the node's presentation type, which a saved wearable keeps
    let pres = item.getPresentation();
    if (!pres) {
        pres = new DzPresentation();
        item.setPresentation(pres);
    }
    pres.type = type;
    const got = item.getPresentation() ? String(item.getPresentation().type) : null;
    if (got !== type) {
        warnings.push(String(item.getLabel()) + ": Daz kept the content type " + got + ", not " + type);
    }
}

// Where in `clothing` the mesh of the garment `name` is saved: `name`, when it was saved before the first of `name`/2,
// `name`/3 and so on that is not there. Daz Studio goes on showing the mesh it read from a file, whatever is in it by now
// (measured, tests/daz/sent_twice.dsa), and a scene saved with the older garment keeps that one.
function freeMeshFolder(clothing, name) {
    const dir = new DzDir(clothing + name);
    if (!dir.exists() || !dir.entryList(["*.dsf"], DzDir.Files).length) {
        return name;
    }
    let n = 2;
    while (new DzDir(clothing + name + "/" + n).exists()) { n++; }
    return name + "/" + n;
}

function saveClothing(item, asset, author, warnings) {
    // as File > Save As > Support Asset > Figure/Prop Assets: data/<author>/Clothing/<name>/ and the wearable .duf at
    // saved_path, which fits the item to the selected figure when loaded; <name> is the .duf's (Blender chose one that no
    // other figure's clothing has)
    const cm = App.getContentMgr();
    const itemName = String(asset.saved_path).replace(/^.*\//, "").replace(/\.duf$/i, "");
    const clothing = asset.content_dir + "/data/" + author + "/Clothing/";
    const folder = freeMeshFolder(clothing, itemName);
    if (!cm.contentDirectoryIsMapped(asset.content_dir)) {
        warnings.push(asset.name + ": " + asset.content_dir + " is not a Daz content directory, so Daz will not find "
            + "the saved clothing's files; add it in Edit > Preferences > Content > Content Directory Manager");
    }
    new DzDir(dbb.folderOf(asset.saved_path)).mkpath(dbb.folderOf(asset.saved_path));
    const places = [asset.saved_path, clothing + folder];
    const stamp = function (path) {
        const f = new DzFileInfo(path);
        return f.exists() ? String(f.lastModified()) : "";
    };
    const before = places.map(stamp);
    const filter = new DzNodeSupportAssetFilter();
    filter.setNode(item);
    const s = new DzFileIOSettings();
    filter.getDefaultOptions(s);
    s.setStringValue("RunSilent", "yes");
    s.setStringValue("BaseDataPath", asset.content_dir);
    s.setStringValue("VendorName", author);
    s.setStringValue("ProductName", "Clothing");
    s.setStringValue("ItemName", folder);
    const err = filter.doSave(s, asset.saved_path, "");
    const code = err && err.valueOf ? err.valueOf() : err;
    if (code || !new DzFileInfo(asset.saved_path).exists()) {
        const e = new Error("Daz could not save " + asset.saved_path + " (error " + code + ")");
        e.saved = places.filter(function (path, i) { return stamp(path) !== before[i]; }); // what it wrote all the same
        throw e;
    }
    return asset.saved_path;
}

// Merge the file `path` as if Daz had never seen it. It keeps the mesh of a file it loaded, in another scene too, and
// loading that file again adds the UV set to it once more: the garment saved from it then has two of one name, one file
// for both, and comes from the library without its mesh (measured, tests/daz/waiting_packages.dsa "label").
function mergeFresh(path) {
    const copy = path.replace(/(\.[^.\/]*)?$/, "-" + new Date().getTime() + "$1");
    const copied = new DzFile(path).copy(copy);
    try {
        App.getContentMgr().openFile(copied ? copy : path, true);
        dbb.settle();
    } finally {
        if (copied) {
            new DzFile(copy).remove();
        }
    }
}

const CLOTHING_NOTE = "RopewayClothing"; // a data item on a garment that is not one of the content library's

// What Ropeway fitted to `fig` before under the name of the garment `asset`: that one takes its place.
function olderGarments(fig, asset, author) {
    const folder = ("/data/" + author + "/Clothing/").toLowerCase();
    return figures(true).filter(function (n) {
        const target = n.getFollowTarget();
        return target && elementKey(target) === elementKey(fig) && String(n.getName()) === asset.name
            && (decodeURIComponent(geometryUri(n)).toLowerCase().indexOf(folder) === 0 || !!n.findDataItem(CLOTHING_NOTE));
    });
}

// Returns { item, older: what it takes the place of, info: its row of the report }.
function fitClothing(fig, asset, warnings) {
    // spec/FORMAT.md "Clothing": open the prop, fit it to the figure at rest with the Transfer Utility, put the pose
    // back, and save it when asked
    if (!new DzFileInfo(asset.path).exists()) {
        throw new Error("the clothing file " + asset.path + " is missing: send it from Blender again");
    }
    const author = (function () {
        try {
            return String(readJson(asset.path).asset_info.contributor.author || "DazBlenderBridge");
        } catch (e) {
            return "DazBlenderBridge";
        }
    })();
    let template = null;
    if (asset.projection !== "figure") {
        template = projectionTemplate(fig, asset.projection);
        if (!template) {
            warnings.push(asset.name + ": " + fig.getLabel() + " has no " + TEMPLATE_KINDS[asset.projection]
                + " projection template; weights come from the figure itself");
        }
    }
    if (template && asset.face_groups === "blender") {
        // measured with Dress Loose: 1.09 cm in a big pose, nothing at rest (platform-facts.md "Daz: mesh smoothing")
        warnings.push(asset.name + ": with Blender's face groups kept, the projection template makes Daz deform it "
            + "differently (about 1 cm in big poses)");
    }
    if (fig.getNodeParent && fig.getNodeParent()) {
        warnings.push(asset.name + ": " + fig.getLabel() + " is parented to " + fig.getNodeParent().getLabel()
            + "; the clothing was placed for the figure at the origin");
    }
    const older = olderGarments(fig, asset, author);
    const known = {};
    sceneNodes().forEach(function (n) { known[elementKey(n)] = true; });
    Scene.selectAllNodes(false);
    mergeFresh(asset.path);
    const added = sceneNodes().filter(function (n) { return !known[elementKey(n)] && !n.inherits("DzBone"); });
    const prop = added.filter(function (n) { return n.getObject() && String(n.getName()) === asset.name; })[0]
        || added.filter(function (n) { return n.getObject(); })[0];
    if (!prop) {
        throw new Error("Daz did not load " + asset.path + " (see Help > Troubleshooting > View Log File)");
    }
    const cameAs = String(prop.getLabel());
    const label = older.length ? String(older[0].getLabel()) : cameAs; // Daz numbers the second one of a name
    const saved = [];
    let item = null;
    let fitError = null;
    try {
        dbb.setRestChannels(fig, saved); // the clothing is in the figure's rest space, at the origin
        dbb.setRestSliders(fig, saved);
        dbb.setRestPose(fig, saved);
        dbb.settle();
        const modelled = worldPoints(prop);
        item = transfer(fig, prop, template, asset.face_groups === "blender", asset.smoothing);
        if (!item) {
            // the result is a new figure fitted to this one, labelled with the prop's name (DS 6.26)
            item = sceneNodes().filter(function (n) {
                const target = n.inherits("DzFigure") && n.getFollowTarget ? n.getFollowTarget() : null;
                const l = String(n.getLabel());
                return target && elementKey(target) === elementKey(fig) && (l === cameAs || l === asset.name)
                    && !known[elementKey(n)];
            })[0] || null;
        }
        if (!item) {
            throw new Error("the Transfer Utility did not fit " + label + " to " + fig.getLabel()
            + ": send it as a prop, then fit it with Edit > Object > Transfer Utility");
        }
        if (String(item.getName()) !== asset.name) {
            item.setName(asset.name); // the Transfer Utility appends the vertex count (DS 6.26)
        }
        if (String(item.getLabel()) !== label) {
            item.setLabel(label); // and labels it with the prop's name: back to the Blender object's (or the older one's)
        }
        // read while the smoothing modifier's Interactive Update is off: the shape without smoothing, as fitted
        fitError = maxDistance(worldPoints(item), modelled);
        if (asset.smoothing) {
            smoothClothing(item, fig, asset.smoothing, warnings);
        }
        if (asset.content_type) {
            setContentType(item, asset.content_type, warnings);
        }
    } finally {
        dbb.restorePose(saved);
        dbb.settle();
    }
    if (fitError > FIT_TOLERANCE) {
        warnings.push(label + ": up to " + fitError.toFixed(2) + " cm from where it was modelled; the Transfer "
            + "Utility carries the figure's morphs that are on through its projection, which is not exact");
    }
    const info = {
        name: asset.name, label: label, figure: String(fig.getLabel()), vertices: item.getObject().getCurrentShape()
            .getGeometry().getNumVertices(), bones: item.getAllBones ? item.getAllBones().length : 0, template: template,
        fit_error: fitError, saved: null, smoothing: smoothingOf(item),
        content_type: item.getPresentation() ? String(item.getPresentation().type) : null, replaced: older.length > 0,
    };
    if (asset.saved_path) {
        info.saved = saveClothing(item, asset, author, warnings);
    }
    return { item: item, older: older, info: info };
}

function unrecorded(fn) {
    // fn()'s result, run with the undo stack locked; lock() counts, so a caller's lock stays
    UndoStack.lock();
    try {
        return fn();
    } finally {
        UndoStack.unlock();
    }
}

const HUNG_TOLERANCE = 0.001; // cm: what hung on an older garment stands where it stood

// What the user hung on `old`, a garment that goes, and what points at it: onto `item`, which takes its place, each where
// it stands in the world (root plan item 143, spec/FORMAT.md "Clothing"). Removing a node takes along what hangs on it.
function moveOver(old, item, warnings) {
    const own = {}, theirs = {};
    const bones = old.getAllBones();
    const label = String(old.getLabel());
    bones.concat([old]).forEach(function (n) { own[elementKey(n)] = n; });
    item.getAllBones().concat([item]).forEach(function (n) { theirs[elementKey(n)] = true; });
    const spot = function (n) { return (n.inherits("DzBone") ? item.findBone(String(n.getName())) : null) || item; };
    const stands = function (n) { // at the current time: at another one Daz Studio is wrong where formulas take part
        const m = n.getWSTransform();
        return [[m.m11, m.m12, m.m13], [m.m21, m.m22, m.m23], [m.m31, m.m32, m.m33], [m.m14, m.m24, m.m34]];
    };
    const moved = function (n, was) { // cm, of a point 10 cm from its centre too
        return Math.max.apply(null, stands(n).map(function (r, i) {
            return Math.hypot(r[0] - was[i][0], r[1] - was[i][1], r[2] - was[i][2]) * (i < 3 ? 10 : 1);
        }));
    };
    const hung = [];
    bones.concat([old]).forEach(function (parent) {
        parent.getNodeChildren(false).forEach(function (n) {
            if (!own[elementKey(n)]) {
                hung.push([parent, n]);
            }
        });
    });
    hung.forEach(function (h) {
        const from = h[0], n = h[1], to = spot(from);
        const was = stands(n);
        const change = function (a, b, inPlace) { // never straight from one to the other (platform-facts.md "Daz: parenting")
            a.removeNodeChild(n, inPlace);
            b.addNodeChild(n, inPlace);
        };
        // with its own channels as they are, keys, locks and limits too: the new bone stands where the old one does
        change(from, to, false);
        if (moved(n, was) > HUNG_TOLERANCE) {
            change(to, from, false);
            change(from, to, true);
        }
        const far = moved(n, was);
        if (from !== old && to === item) {
            warnings.push(n.getLabel() + " hung on " + from.getName() + " of the older " + label + ", which the new one does "
                + "not have: it hangs on the garment itself now");
        }
        if (far > HUNG_TOLERANCE) {
            warnings.push(n.getLabel() + ", which hung on the older " + label + ", is " + far.toFixed(2)
                + " cm from where it was (locked or limited channels?)");
        }
    });
    pointAt(own, theirs, spot);
}

// What points at one of `own` (elementKey -> node), which go, points at spot(it): what is fitted to it, instances of it,
// what keeps off it, a node property each. Not that of the nodes themselves, nor of `theirs`, which take their places.
function pointAt(own, theirs, spot) {
    const turn = function (element) {
        for (let i = 0; i < element.getNumProperties(); i++) {
            const p = element.getProperty(i);
            if (!p.inherits("DzNodeProperty")) {
                continue;
            }
            const keys = p.getNumKeys();
            for (let k = 0; k < keys; k++) {
                const at = p.getKeyValue(k);
                if (at && own[elementKey(at)]) {
                    p.setKeyValue(k, spot(at));
                }
            }
            const at = keys ? null : p.getValue();
            if (at && own[elementKey(at)]) {
                p.setValue(spot(at));
            }
        }
    };
    sceneNodes().forEach(function (n) {
        if (!own[elementKey(n)] && !theirs[elementKey(n)]) {
            turn(n);
            modifiersOf(n).forEach(turn);
        }
    });
}

function loadClothing(fig, asset, warnings) {
    // The fit is not recorded (spec/FORMAT.md "Clothing"). Daz Studio 6.26's Transfer Utility drops every undo item the
    // enclosing hold recorded before it, so a recorded load undid into the unfitted prop back at the scene root and the
    // figure in its rest pose, and left what was recorded earlier in the same hold (the package's morphs and pose, the
    // caller's own changes) in place; its redo loses the fitted figure's bones. With the stack locked the rest of the
    // hold undoes and redoes as recorded (docs/ai/agents/platform-facts.md "Daz: undo", tests/daz/undo_clothing.dsa).
    // What is recorded: the saved wearable merged, which takes the place of what the fit made (the same within 0.0001
    // cm), and the older garment removed. One undo step swaps them back (tests/daz/waiting_packages.dsa). Clothing that is
    // not saved, or in a folder where Daz does not find its files, stays after undo.
    const fitted = unrecorded(function () {
        return dbb.keepKeys(function () { return fitClothing(fig, asset, warnings); });
    });
    const label = fitted.info.label;
    let item = fitted.item;
    let merged = null;
    if (fitted.info.saved && App.getContentMgr().contentDirectoryIsMapped(asset.content_dir)) {
        const known = {};
        sceneNodes().forEach(function (n) { known[elementKey(n)] = true; });
        // what a wearable is fitted to; recorded, undo would select what the fit made again, which is gone: Daz crashes
        unrecorded(function () { selectOnly(fig); });
        App.getContentMgr().openFile(fitted.info.saved, true);
        dbb.settle();
        merged = figures(true).filter(function (n) {
            return !known[elementKey(n)] && n.getFollowTarget() && elementKey(n.getFollowTarget()) === elementKey(fig);
        })[0];
    }
    unrecorded(function () {
        if (merged) {
            Scene.removeNode(item);
            item = merged;
        } else {
            item.addDataItem(new DzSimpleElementData(CLOTHING_NOTE, true));
        }
    });
    fitted.older.forEach(function (n) {
        moveOver(n, item, warnings);
        Scene.removeNode(n);
    });
    if (String(item.getLabel()) !== label) {
        item.setLabel(label);
    }
    return fitted.info;
}

// ---------------------------------------------------------------- props (plan items 101 and 149, spec/FORMAT.md "Props")

// A data item on a prop, saved with the scene: `owner`, which of Blender's objects it is; `sent` and `label`, its name there
// and the label it got; `parent`, the owner of what it hung on ("" for nothing, "other" for something of the user's);
// `place` and `world`, JSON, its channels and its place in the world when Blender put it there the last time.
const PROP_NOTE = "RopewayProp";
const MOVED = 0.001; // cm, degrees, or one of the numbers of a scale or a matrix

function propNote(node) {
    const note = node ? node.findDataItem(PROP_NOTE) : null;
    if (!note) {
        return null;
    }
    const s = note.getSettings();
    const text = function (k) { return String(s.getStringValue(k, "")); };
    return { owner: text("owner"), sent: text("sent"), label: text("label"), parent: text("parent"),
        place: JSON.parse(text("place")), world: JSON.parse(text("world")) };
}

// The props in the scene by the object of Blender's they are ("=" + owner -> nodes): more than one when the user copied it.
function sentProps() {
    const by = {};
    sceneNodes().forEach(function (n) {
        const note = n.inherits("DzBone") ? null : propNote(n);
        if (note) {
            (by["=" + note.owner] = by["=" + note.owner] || []).push(n);
        }
    });
    return by;
}

function placeChannels(node) {
    return [node.getXPosControl(), node.getYPosControl(), node.getZPosControl(), node.getXRotControl(), node.getYRotControl(),
        node.getZRotControl(), node.getXScaleControl(), node.getYScaleControl(), node.getZScaleControl(), node.getScaleControl()];
}

function placeOf(node) {
    return placeChannels(node).map(function (c) { return c.getRawValue(); });
}

function worldOf(node) {
    const m = node.getWSTransform();
    return [m.m11, m.m12, m.m13, m.m14, m.m21, m.m22, m.m23, m.m24, m.m31, m.m32, m.m33, m.m34];
}

function near(a, b) {
    return a.every(function (v, i) { return Math.abs(v - b[i]) <= MOVED; });
}

// The owner of what `node` hangs on, as a note says it.
function hangsOn(node) {
    const up = node.getNodeParent();
    const note = propNote(up);
    return !up ? "" : note ? note.owner : "other";
}

// `pairs` ([{ node, old, asset }]) are props just merged and the ones in the scene, sent before, whose places they take
// (root plan item 149): where the user moved the old one in Daz Studio, keyed or locked it, the new one stands there, else
// where Blender has it. What the user hung it on, hung on it, and its name stay. `owners` ("=" + owner) are in the package.
// Sets each pair's `stays`: whether Daz Studio's place counts.
function takePlaces(pairs, owners) {
    const own = {}, theirs = {}, heir = {};
    pairs.forEach(function (p) {
        own[elementKey(p.old)] = p.old;
        theirs[elementKey(p.node)] = true;
        heir[elementKey(p.old)] = p.node;
    });
    const spot = function (n) { return heir[elementKey(n)] || n; };
    const below = function (n, top) { // whether `n` is `top` or hangs from it
        for (let up = n; up; up = up.getNodeParent()) {
            if (elementKey(up) === elementKey(top)) {
                return true;
            }
        }
        return false;
    };
    pairs.forEach(function (p) {
        const was = propNote(p.old), up = p.old.getNodeParent(), on = hangsOn(p.old);
        const same = on === was.parent && on !== "other";
        const pinned = placeChannels(p.old).some(function (c) { return c.isLocked() || animatedProp(c); });
        const stands = near(worldOf(p.old), was.world);
        // sent without its parent, which is not in the package either: it goes on hanging there
        const alone = same && !!up && !p.node.getNodeParent() && !owners["=" + on];
        p.was = was;
        p.up = up ? spot(up) : null;
        const turned = !!up && below(p.up, p.node); // what it hangs on in Daz Studio hangs from it now: as Blender has them
        p.stays = !turned && (pinned || (same ? !near(placeOf(p.old), was.place) || (alone && !stands) : !stands));
        p.asSent = turned || (same && !alone && !p.stays);
        p.depth = 0;
        for (let n = up; n; n = n.getNodeParent()) {
            p.depth++;
        }
    });
    const change = function (p, inPlace) { // never straight from one parent to another
        const from = p.node.getNodeParent();
        if (from) {
            from.removeNodeChild(p.node, inPlace);
        }
        if (p.up) { // Daz Studio refuses one that hangs from the node itself
            p.up.addNodeChild(p.node, inPlace);
        }
    };
    // first those that stand where Blender has them, while the others still do too
    pairs.filter(function (p) { return !p.asSent && !p.stays; }).forEach(function (p) { change(p, true); });
    pairs.filter(function (p) { return p.stays; }).forEach(function (p) {
        change(p, false);
        const from = placeChannels(p.old);
        placeChannels(p.node).forEach(function (c, i) {
            c.copyFrom(from[i]); // keys and limits too, not the lock (platform-facts.md "Daz: parenting")
            c.lock(from[i].isLocked());
        });
    });
    pairs.forEach(function (p) {
        p.old.getNodeChildren(false).forEach(function (n) {
            if (!own[elementKey(n)] && !theirs[elementKey(n)]) {
                p.old.removeNodeChild(n, false);
                p.node.addNodeChild(n, false);
            }
        });
    });
    pointAt(own, theirs, spot);
    pairs.slice().sort(function (a, b) { return b.depth - a.depth; }).forEach(function (p) { // removing one takes its children
        const label = String(p.old.getLabel());
        const renamed = label !== p.was.label; // in Daz Studio
        Scene.removeNode(p.old);
        if (renamed || p.asset.target_label === p.was.sent) {
            p.node.setLabel(label);
        }
        p.renamed = renamed;
    });
}

// Notes on `node` which of Blender's objects it is, and what tells the next time what the user changed since: what the user
// moved or renamed (`pair` of takePlaces) keeps the note it had.
function noteProp(node, asset, pair) {
    const kept = pair ? pair.was : null;
    const note = new DzSimpleElementData(PROP_NOTE, true);
    const s = note.getSettings();
    const stays = !!kept && pair.stays, renamed = !!kept && pair.renamed;
    s.setStringValue("owner", asset.owner);
    s.setStringValue("sent", renamed ? kept.sent : asset.target_label);
    s.setStringValue("label", renamed ? kept.label : String(node.getLabel()));
    s.setStringValue("parent", stays ? kept.parent : hangsOn(node));
    s.setStringValue("place", JSON.stringify(stays ? kept.place : placeOf(node)));
    s.setStringValue("world", JSON.stringify(stays ? kept.world : worldOf(node)));
    unrecorded(function () { node.addDataItem(note); });
}

function loadProps(path, assets, owners, warnings) {
    // The scene file `path`, which holds a prop and what is parented to it, merged as File > Merge does; `assets` are
    // the props in it, `owners` ("=" + owner) those of the package. One that the scene has already, once, from the same
    // object of Blender's takes its place (takePlaces). Returns a row of the report for each.
    if (!new DzFileInfo(path).exists()) {
        throw new Error("the prop file " + path + " is missing: send it from Blender again");
    }
    const before = sentProps();
    const known = {};
    const labels = {};
    sceneNodes().forEach(function (n) {
        known[elementKey(n)] = true;
        if (!n.inherits("DzBone")) {
            labels["=" + n.getLabel()] = true;
        }
    });
    Scene.selectAllNodes(false); // what is selected could become its parent
    App.getContentMgr().openFile(path, true);
    dbb.settle();
    const added = sceneNodes().filter(function (n) { return !known[elementKey(n)] && !n.inherits("DzBone"); });
    if (!added.length) {
        throw new Error("Daz did not load " + path + " (see Help > Troubleshooting > View Log File)");
    }
    const loaded = assets.map(function (asset) {
        const node = added.filter(function (n) { return n.getObject() && String(n.getName()) === asset.name; })[0];
        if (!node) {
            throw new Error("Daz did not load " + asset.target_label + " from " + path);
        }
        const there = asset.owner ? before["=" + asset.owner] || [] : [];
        const label = String(node.getLabel());
        if (there.length > 1) {
            warnings.push(asset.target_label + ": the scene has " + there.length + " of it, copied in Daz Studio; they stay as "
                + "they are, and the one that came is another" + (label === asset.target_label ? "" : ", " + label));
        } else if (!there.length && labels["=" + asset.target_label]) {
            warnings.push(asset.target_label + ": there was one of this name in the scene already; it stays as it is, "
                + "and the one that came is another" + (label === asset.target_label ? "" : ", " + label));
        }
        return { asset: asset, node: node, old: there.length === 1 ? there[0] : null, stays: false };
    });
    takePlaces(loaded.filter(function (p) { return p.old; }), owners);
    return loaded.map(function (p) { // the parents come first
        if (p.asset.owner) {
            noteProp(p.node, p.asset, p.old ? p : null);
        }
        const shape = p.node.getObject().getCurrentShape();
        const parent = p.node.getNodeParent();
        return { name: p.asset.name, label: String(p.node.getLabel()), vertices: shape.getGeometry().getNumVertices(),
            surfaces: shape.getNumMaterials(), parent: parent ? String(parent.getLabel()) : null,
            saved: p.asset.saved_path || null, replaced: !!p.old, stays: p.stays };
    });
}

// The props of a package, each of its files once.
function loadPropFiles(assets, result, failed) {
    const files = [];
    const owners = {};
    assets.forEach(function (a) {
        if (files.indexOf(a.path) < 0) {
            files.push(a.path);
        }
        owners["=" + a.owner] = true;
        const dir = a.content_dir;
        if (a.saved_path && !App.getContentMgr().contentDirectoryIsMapped(dir)) {
            const text = dir + " is not a Daz content directory, so Daz does not list the props saved there; add it in "
                + "Edit > Preferences > Content > Content Directory Manager";
            if (result.warnings.indexOf(text) < 0) {
                result.warnings.push(text);
            }
        }
    });
    files.forEach(function (path) {
        const here = assets.filter(function (a) { return a.path === path; });
        try {
            result.props = result.props.concat(loadProps(path, here, owners, result.warnings));
        } catch (e) {
            failed(here[0].target_label, e);
        }
    });
}

// ---------------------------------------------------------------- cameras (plan item 19.3, spec/FORMAT.md "Cameras")

// Camera record fields by property name (tests/daz/probe_cameras.dsa: names, not labels; "Depth of Field" is the focal
// distance, "Aperature" the F/Stop, the boolean "DOF" turns depth of field on). Daz keys only the second list.
const CAMERA_FIXED = [["Perspective", "perspective"], ["Frame Width", "frame_width"], ["DOF", "depth_of_field"],
    ["Aperture Blades", "aperture_blades"], ["Aperture Blade Rotation", "aperture_rotation"]];
const CAMERA_KEYED = [["Focal Length", "focal_length"], ["Depth of Field", "focal_distance"], ["Aperature", "f_stop"]];
const CAMERA_TOLERANCE = { rotation: 1e-4, cm: 0.01, value: 1e-3 }; // read back against the record

function quaternionOf(m) {
    // [w, x, y, z] of an orthonormal rotation (column vectors)
    const tr = m[0][0] + m[1][1] + m[2][2];
    let s;
    if (tr > 0) {
        s = Math.sqrt(tr + 1) * 2;
        return [s / 4, (m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s];
    }
    if (m[0][0] > m[1][1] && m[0][0] > m[2][2]) {
        s = Math.sqrt(1 + m[0][0] - m[1][1] - m[2][2]) * 2;
        return [(m[2][1] - m[1][2]) / s, s / 4, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s];
    }
    if (m[1][1] > m[2][2]) {
        s = Math.sqrt(1 + m[1][1] - m[0][0] - m[2][2]) * 2;
        return [(m[0][2] - m[2][0]) / s, (m[0][1] + m[1][0]) / s, s / 4, (m[1][2] + m[2][1]) / s];
    }
    s = Math.sqrt(1 + m[2][2] - m[0][0] - m[1][1]) * 2;
    return [(m[1][0] - m[0][1]) / s, (m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, s / 4];
}

function placeCamera(cam, m) {
    // the camera's world transform at the current time, whatever its parent: setWSPos/setWSRot (within 3.3e-7, also
    // under an animated parent). new DzQuat(x, y, z, w) reads the conjugate of a column-vector rotation
    // (tests/daz/probe_camera_load.dsa). Both key the channels at the current time, also unkeyed ones at frame 0.
    const q = quaternionOf(m);
    cam.setWSPos(new DzVec3(m[0][3], m[1][3], m[2][3]));
    cam.setWSRot(new DzQuat(-q[1], -q[2], -q[3], q[0]));
}

function transformChannels(cam) {
    return [cam.getXPosControl(), cam.getYPosControl(), cam.getZPosControl(), cam.getXRotControl(),
        cam.getYRotControl(), cam.getZRotControl()];
}

function cameraProp(cam, name) {
    const p = cam.findProperty(name);
    if (!p) {
        throw new Error("the camera has no property " + name);
    }
    return p;
}

function withUnlocked(p, set) {
    // runs set() with p unlocked for the moment; true when p was locked
    const locked = p.isLocked();
    if (locked) {
        p.lock(false);
    }
    try {
        set();
    } finally {
        if (locked) {
            p.lock(true);
        }
    }
    return locked;
}

function setPropValue(p, value, time) {
    // a bool property gets a bool; at `time` when given (a key there), else at the current time
    const bool = p.inherits("DzBoolProperty");
    if (time === undefined) {
        if (bool) {
            p.setBoolValue(!!value);
        } else {
            p.setValue(value);
        }
    } else if (bool) {
        p.setBoolValue(time, !!value);
    } else {
        p.setValue(time, value);
    }
}

function animatedProp(p) {
    // keys of more than one value
    const n = p.getNumKeys ? p.getNumKeys() : 0;
    for (let i = 1; i < n; i++) {
        if (p.getValue(p.getKeyTime(i)) !== p.getValue(p.getKeyTime(0))) {
            return true;
        }
    }
    return false;
}

function flatten(p, value) {
    // every key to one value: Daz keys every change itself (one key at the current time, at times one more at another
    // frame with the old value; probe_camera_load.dsa step unkeyed_at_frame), and keys of one value hold it still
    for (let i = 0; i < p.getNumKeys(); i++) {
        const t = p.getKeyTime(i);
        if (Number(p.getValue(t)) !== Number(value)) {
            setPropValue(p, value, t);
        }
    }
}

function setStill(p, value, replaceKeys) {
    // the value at the current time: a property animated before (and kept: not replaceKeys) gets a key there, as when
    // the user changes it in Daz; any other holds the value at every frame
    withUnlocked(p, function () {
        const keep = !replaceKeys && animatedProp(p);
        setPropValue(p, value);
        if (!keep) {
            flatten(p, p.inherits("DzBoolProperty") ? !!value : value);
        }
    });
}

function setKeys(p, times, values) {
    // a key at every frame, or one value when it does not change
    const still = values.every(function (v) { return Math.abs(v - values[0]) <= 1e-9; });
    if (still) {
        setStill(p, values[0], true);
        return;
    }
    withUnlocked(p, function () {
        p.deleteAllKeys();
        times.forEach(function (t, i) { p.setValue(t, values[i]); });
    });
}

const CAMERA_NOTE = "RopewayCamera"; // a data item on a camera made of one of Blender's: its Camera.owner

function findSceneCamera(rec) {
    // the camera made of this one of Blender's before; one that came from Daz has no owner and keeps its name through
    // Blender (the Blender object's "dbb_camera")
    return dbb.sceneCameras().filter(function (cam) {
        const note = cam.findDataItem(CAMERA_NOTE);
        return rec.owner ? !!note && note.getSettings().getStringValue("owner", "") === rec.owner
            : String(cam.getName()) === rec.name;
    })[0] || null;
}

// `name`, or with a number between `open` and `close` the first that no node of the scene has; `of`(node): its name
function freeName(name, of, open, close) {
    const taken = {};
    sceneNodes().forEach(function (n) { taken["=" + of(n)] = true; });
    let free = name;
    for (let i = 2; taken["=" + free]; i++) {
        free = name + open + i + close;
    }
    return free;
}

function cameraDifferences(rec, back, frame) {
    // what Daz shows that is not the record's (at the current time)
    const out = [];
    const at = frame === undefined ? "" : " at frame " + frame;
    const a = rec.matrix, b = back.world_matrix;
    let rot = 0, cm = 0;
    for (let c = 0; c < 3; c++) {
        const n = Math.sqrt(b[0][c] * b[0][c] + b[1][c] * b[1][c] + b[2][c] * b[2][c]) || 1;
        for (let r = 0; r < 3; r++) {
            rot = Math.max(rot, Math.abs(b[r][c] / n - a[r][c]));
        }
        cm = Math.max(cm, Math.abs(b[c][3] - a[c][3]));
    }
    if (rot > CAMERA_TOLERANCE.rotation || cm > CAMERA_TOLERANCE.cm) {
        out.push("placed " + cm.toFixed(3) + " cm and " + rot.toFixed(5) + " (rotation) off" + at
            + " (Point At, limits or a parent scaled unevenly?)");
    }
    rec.values.forEach(function (v) {
        const got = back[v[0]];
        const want = v[1];
        if (typeof want === "boolean" ? got !== want
            : Math.abs(got - want) > CAMERA_TOLERANCE.value * Math.max(1, Math.abs(want))) {
            out.push(v[0] + " is " + got + ", not " + want + at + " (outside its limits?)");
        }
    });
    return out;
}

function expected(rec, i) {
    // the record's view at frame index i (or its own values without i)
    const a = rec.animation || {};
    const pick = function (key) {
        const arr = i === undefined ? null : a[key === "world_matrix" ? "world_matrices" : key];
        return arr ? (arr.length === 1 ? arr[0] : arr[i]) : rec[key];
    };
    const values = [["perspective", rec.perspective], ["frame_width", rec.frame_width],
        ["depth_of_field", rec.depth_of_field], ["aperture_blades", rec.aperture_blades],
        ["aperture_rotation", rec.aperture_rotation], ["focal_length", pick("focal_length")],
        ["focal_distance", pick("focal_distance")], ["f_stop", pick("f_stop")]];
    if (rec.perspective) { // Daz ignores Lens Shift on orthographic cameras (19.1)
        values.push(["lens_shift_x", rec.lens_shift[0]], ["lens_shift_y", rec.lens_shift[1]]);
    }
    return { matrix: pick("world_matrix"), values: values };
}

function loadCamera(rec, timeline, range, warnings) {
    // One Camera record onto the scene's camera it belongs to (findSceneCamera), else a new one (spec/FORMAT.md
    // "Cameras", Blender to Daz). An animated record keys the camera at every frame of the timeline (its transform channels, Focal Length,
    // Focal Distance and F/Stop; one value where it does not change), replacing the keys these had; the parent's motion
    // is taken out at every frame. The camera's own Pixel Size gets the render size when it has Local Dimensions.
    let cam = findSceneCamera(rec);
    const created = !cam;
    if (created) {
        cam = new DzBasicCamera();
        cam.setName(freeName(rec.name, function (n) { return String(n.getName()); }, "_", ""));
        cam.setLabel(freeName(rec.label, function (n) { return String(n.getLabel()); }, " (", ")"));
        if (rec.owner) {
            const note = new DzSimpleElementData(CAMERA_NOTE, true);
            note.getSettings().setStringValue("owner", rec.owner);
            cam.addDataItem(note);
        }
        Scene.addNode(cam);
    }
    const label = String(cam.getLabel());
    const animated = !!rec.animation && !!timeline;
    if (rec.animation && !timeline) {
        warnings.push(label + ": the package has no timeline: only its first frame was loaded");
    }
    CAMERA_FIXED.forEach(function (f) { setStill(cameraProp(cam, f[0]), rec[f[1]], animated); });
    setStill(cameraProp(cam, "Lens Shift X"), rec.lens_shift[0], animated);
    setStill(cameraProp(cam, "Lens Shift Y"), rec.lens_shift[1], animated);
    const local = cam.findProperty("Local Dimensions");
    if (local && local.getValue()) {
        cameraProp(cam, "Constrain Proportions").setBoolValue(false);
        // setInt2Value with a DzInt2 sets both (a Point gives 1 x 1; probe_camera_load.dsa step render_size_2)
        cameraProp(cam, "Pixel Size").setInt2Value(new DzInt2(rec.render_size[0], rec.render_size[1]));
    }
    const chans = transformChannels(cam);
    const before = chans.map(animatedProp);
    const problems = [];
    const check = function (i) {
        const back = dbb.cameraRecord(cam, rec.id, function () { return null; }, []);
        if (!back) {
            problems.push("not read back");
            return;
        }
        back.lens_shift_x = back.lens_shift[0];
        back.lens_shift_y = back.lens_shift[1];
        cameraDifferences(expected(rec, i), back, i === undefined ? undefined : timeline.start_frame + i)
            .forEach(function (p) { if (problems.indexOf(p) < 0 && problems.length < 5) { problems.push(p); } });
    };
    if (!animated) {
        if (timeline && range) {
            Scene.setTime(timeline.current_frame * range.step);
        }
        CAMERA_KEYED.forEach(function (f) { setStill(cameraProp(cam, f[0]), rec[f[1]], false); });
        placeCamera(cam, rec.world_matrix);
        chans.forEach(function (c, j) { // a channel that did not move before holds its new value at every frame
            if (!before[j]) {
                withUnlocked(c, function () { flatten(c, c.getValue()); });
            }
        });
        dbb.settle();
        check();
    } else {
        const n = timeline.frame_count;
        const times = [];
        for (let i = 0; i < n; i++) {
            times.push((timeline.start_frame + i) * range.step);
        }
        const mats = rec.animation.world_matrices || [rec.world_matrix];
        // the channel values that place it at every frame (the parent may move), then keys at every frame only
        const values = [];
        for (let i = 0; i < n; i++) {
            Scene.setTime(times[i]);
            placeCamera(cam, mats.length === 1 ? mats[0] : mats[i]);
            values.push(chans.map(function (c) { return c.getValue(); }));
        }
        for (let i = 1; i < n; i++) { // each rotation within 180 degrees of the frame before's
            for (let j = 3; j < 6; j++) {
                values[i][j] += 360 * Math.round((values[i - 1][j] - values[i][j]) / 360);
            }
        }
        chans.forEach(function (c, j) { setKeys(c, times, values.map(function (v) { return v[j]; })); });
        CAMERA_KEYED.forEach(function (f) {
            const arr = rec.animation[f[1]];
            if (!arr) {
                setStill(cameraProp(cam, f[0]), rec[f[1]], true);
            } else {
                setKeys(cameraProp(cam, f[0]), times,
                    arr.length === 1 ? times.map(function () { return arr[0]; }) : arr.slice(0, n));
            }
        });
        for (let i = 0; i < n; i++) {
            Scene.setTime(times[i]);
            dbb.settle();
            check(i);
        }
    }
    problems.forEach(function (p) { warnings.push(label + ": " + p); });
    return { cam: cam, info: { id: rec.id, name: String(cam.getName()), label: label, created: created,
        animated: animated, frames: animated ? timeline.frame_count : 1, problems: problems.length } };
}

// General Render's Constrain Proportions, null when the renderer has none.
function constrainSetting() {
    const rm = App.getRenderMgr();
    const els = rm.getRenderElementObjects ? rm.getRenderElementObjects() || [] : [];
    for (let i = 0; i < els.length; i++) {
        if (els[i].getName && String(els[i].getName()) === "General Render") {
            return els[i].findProperty("Constrain Proportions");
        }
    }
    return null;
}

function showCamera(cam, size, warnings) {
    // the camera into the active viewport, the render settings to its size: the render uses the options' imageSize
    // (with General Render's Constrain Proportions off; probe_camera_load.dsa step render_size_2: a 1-sample Iray
    // render came out at the size set, General Render's Pixel Size followed)
    try {
        MainWindow.getViewportMgr().getActiveViewport().get3DViewport().setCamera(cam);
    } catch (e) {
        warnings.push("the viewport camera was not set: " + e.message);
    }
    const constrain = constrainSetting();
    if (constrain) {
        constrain.setBoolValue(false);
    }
    const opts = App.getRenderMgr().getRenderOptions();
    opts.imageSize = new Size(size[0], size[1]);
    const got = [opts.imageSize.width, opts.imageSize.height];
    if (got[0] !== size[0] || got[1] !== size[1]) {
        warnings.push("the render size is " + got.join(" x ") + ", not " + size.join(" x "));
    }
    return got;
}

// ---------------------------------------------------------------- package

function emptyResult(manifest) {
    return { ok: false, manifest: manifest, morphs: [], shapes: [], poses: [], maps: [], clothing: [], props: [], cameras: [],
        warnings: [], failures: [], no_figure: false, saved_files: [], timeline: null, scene: {}, timings: { total: 0 } };
}

// `replaced` (sceneState().replaced) collects the deltas a morph had before this load replaced them.
function loadPackage(opts, replaced) {
    const t0 = Date.now();
    const result = emptyResult(opts.manifest);
    const manifest = readManifest(opts.manifest);
    const packageDir = dbb.folderOf(opts.manifest);
    const preferred = rootFigure(opts.figure || Scene.getPrimarySelection());
    const saved = saveSelection();
    // pose presets and cameras with a key per frame (spec/FORMAT.md "Animation")
    const timeline = manifest.timeline || null;
    let range = null;
    const failed = function (what, e) {
        result.failures.push(what + ": " + e.message);
        result.no_figure = result.no_figure || !!e.noFigure;
        result.warnings.push(what + ": " + e.message);
        result.saved_files = result.saved_files.concat(e.saved || []);
    };
    const useTimeline = function () {
        if (!range) {
            range = setTimeline(timeline, result.warnings);
            result.timeline = { fps: TICKS_PER_SECOND / range.step, start_frame: range.first,
                frame_count: range.frames, current_frame: timeline.current_frame };
        }
    };
    try {
        // the shape before the pose: the pose's own values are for the shape Blender has (spec/FORMAT.md "Sliders")
        ["morph", "shape", "pose", "displacement", "clothing"].forEach(function (type) {
            if ((type === "morph" && opts.morphs === false) || (type === "pose" && opts.pose === false)
                || (type === "shape" && opts.shape === false) || (type === "displacement" && opts.maps === false)
                || (type === "clothing" && opts.clothing === false)) {
                return;
            }
            const loaded = [];
            manifest.assets.filter(function (a) { return a.type === type; }).forEach(function (asset) {
                try {
                    const fig = findTarget(asset, preferred, opts.auto);
                    if (type === "morph") {
                        const r = loadMorph(fig, asset, packageDir, result.warnings, replaced);
                        r.value = asset.value;
                        loaded.push(r);
                    } else if (type === "shape") {
                        result.shapes.push(applyShape(fig, asset, result.warnings));
                    } else if (type === "pose" && timeline) {
                        useTimeline();
                        result.poses.push(applyAnimatedPose(fig, asset, timeline, range, result.warnings));
                    } else if (type === "pose") {
                        result.poses.push(applyPose(fig, asset, result.warnings));
                    } else if (type === "clothing") {
                        result.clothing.push(loadClothing(fig, asset, result.warnings));
                    } else {
                        result.maps.push(loadDisplacement(fig, asset, result.warnings));
                    }
                } catch (e) {
                    failed(asset.name, e);
                }
            });
            const valued = loaded.filter(function (r) { return r.value !== null && r.value !== undefined; });
            valued.forEach(function (r) { setStill(r.ctl, r.value); }); // at every frame, whichever Daz stands at
            dbb.settle();
            // A morph that follows another (a geograft's morph follows its target's morph of the same name) shows its
            // own value plus the other's change from its default (plan item 31, platform-facts.md "Daz: geografts"):
            // it gets the own value at which it shows the package's value, now that the morphs it follows have theirs
            valued.forEach(function (r) {
                if (r.ctl.getFollowProperty && r.ctl.getFollowProperty()) {
                    showValue(r.ctl, r.value);
                }
            });
            dbb.settle();
            loaded.forEach(function (r) {
                r.info.value = r.ctl.getValue();
                result.morphs.push(r.info);
                if (valued.indexOf(r) >= 0 && Math.abs(r.info.value - r.value) > TOLERANCE) {
                    result.warnings.push(r.info.name + ": it shows " + r.info.value.toFixed(4) + " instead of "
                        + r.value.toFixed(4) + (outsideLimits(r.ctl, r.value) ? limitsNote(r.ctl) : ""));
                }
            });
        });
        loadPropFiles(manifest.assets.filter(function (a) { return a.type === "prop"; }), result, failed);
        // cameras (plan item 19.3): the active one (Blender's scene camera), else the first, into the viewport
        let shown = null;
        (opts.cameras === false ? [] : manifest.cameras || []).forEach(function (rec) {
            try {
                if (rec.animation && timeline) {
                    useTimeline();
                }
                const r = loadCamera(rec, timeline, range, result.warnings);
                result.cameras.push(r.info);
                if (!shown || (rec.active && !shown.rec.active)) {
                    shown = { cam: r.cam, rec: rec, info: r.info };
                }
            } catch (e) {
                failed(rec.label || rec.name, e);
            }
        });
        if (shown && opts.camera !== false) {
            result.scene.camera = shown.info.name;
            result.scene.render_size = showCamera(shown.cam, shown.rec.render_size, result.warnings);
        }
    } finally {
        if (range) {
            Scene.setTime(timeline.current_frame * range.step);
        }
        restoreSelection(saved);
    }
    result.ok = !result.failures.length && result.morphs.length + result.shapes.length + result.poses.length
        + result.maps.length + result.clothing.length + result.props.length + result.cameras.length > 0;
    result.timings.total = Date.now() - t0;
    return result;
}

// ---------------------------------------------------------------- a load that fails (plan item 75)

// Where the scene is before a load, as far as cancelling the undo step does not bring it back (platform-facts.md "Daz:
// undo"): what is new after it (morphs, auto-follow's morphs on fitted items, fitted clothing), the deltas a morph
// loaded again had and its slider's range, the viewport camera and the render size. And the timeline, which cancelling brings back for this
// loader, and the selection.
function sceneState() {
    const known = {};
    sceneNodes().forEach(function (n) {
        known[elementKey(n)] = true;
        modifiersOf(n).forEach(function (m) { known[elementKey(m)] = true; });
    });
    const anim = Scene.getAnimRange();
    const play = Scene.getPlayRange();
    const render = App.getRenderMgr().getRenderOptions();
    const constrain = constrainSetting();
    let view = null;
    try {
        view = MainWindow.getViewportMgr().getActiveViewport().get3DViewport();
    } catch (e) {
        // no viewport: nothing to put back there
    }
    return {
        known: known, replaced: [], selection: saveSelection(), step: Scene.getTimeStep(), time: Scene.getTime(),
        anim: [anim.start, anim.end], play: [play.start, play.end], view: view, camera: view ? view.getCamera() : null,
        size: [render.imageSize.width, render.imageSize.height], aspect: [render.aspectWidth, render.aspectHeight],
        aspectConstrained: !!render.isAspectConstrained, constrain: constrain ? !!constrain.getValue() : null,
    };
}

function modifiersOf(node) {
    const obj = node.inherits("DzBone") ? null : node.getObject();
    const out = [];
    for (let i = 0; obj && i < obj.getNumModifiers(); i++) {
        out.push(obj.getModifier(i));
    }
    return out;
}

// The scene back to `state` once the load's undo step is cancelled; what could not be put back. Nothing of it is
// recorded, so the user's next undo is of what they did before the load.
function putBack(state) {
    const problems = [];
    const step = function (what, fn) {
        try {
            fn();
        } catch (e) {
            problems.push(what + " (" + (e && e.message ? e.message : e) + ")");
        }
    };
    UndoStack.lock();
    try {
        step("new objects", function () {
            const added = sceneNodes().filter(function (n) { return !state.known[elementKey(n)]; });
            added.filter(function (n) { // with everything parented to it
                return !n.getNodeParent() || state.known[elementKey(n.getNodeParent())];
            }).forEach(function (n) {
                if (!Scene.removeNode(n)) {
                    throw new Error(String(n.getLabel()) + " stays");
                }
            });
        });
        step("new morphs", function () {
            sceneNodes().forEach(function (n) {
                modifiersOf(n).filter(function (m) { return !state.known[elementKey(m)]; }).forEach(function (m) {
                    n.getObject().removeModifier(m);
                });
            });
        });
        step("the shape of morphs loaded before", function () {
            state.replaced.forEach(function (r) {
                const d = r.morph.getDeltas();
                d.removeAllDeltas();
                r.deltas.copyDeltasTo(d);
                r.slider.setMinMax(r.min, r.max);
            });
        });
        step("the timeline", function () {
            Scene.setTimeStep(state.step);
            Scene.setAnimRange(new DzTimeRange(state.anim[0], state.anim[1])); // the play range stays within it: first
            Scene.setPlayRange(new DzTimeRange(state.play[0], state.play[1]));
            Scene.setTime(state.time);
        });
        step("the viewport camera", function () {
            if (state.view && state.camera) {
                state.view.setCamera(state.camera);
            }
        });
        step("the render size", function () {
            const render = App.getRenderMgr().getRenderOptions();
            const constrain = constrainSetting();
            if (constrain) {
                constrain.setBoolValue(false);
            }
            render.isAspectConstrained = false; // the size and the ratio as they were, then the locks
            render.imageSize = new Size(state.size[0], state.size[1]);
            render.setAspectRatio(state.aspect[0], state.aspect[1]);
            render.isAspectConstrained = state.aspectConstrained;
            if (constrain) {
                constrain.setBoolValue(state.constrain);
            }
        });
        step("the selection", function () { restoreSelection(state.selection); });
        dbb.settle();
    } finally {
        UndoStack.unlock();
    }
    return problems;
}

// loadPackage (`auto`: findTarget) as the user and the AI tools run it (Load from Blender, a package Blender sent, load_from_blender): one
// undo step (named `undo`), or, when not all of the package loads, the scene as it was and no undo step. Never throws.
// The result has `put_back` too: null when it loaded, else { problems: what could not be put back }; then `failures`
// says why, `no_figure` whether one reason is that its figure is not in the scene, `saved_files` names what is left of clothing that could not be saved whole, and `warnings` is empty: they were
// about what is no longer there.
function loadOrPutBack(opts) {
    const state = sceneState();
    let result = null;
    UndoStack.beginHold();
    try {
        result = loadPackage(opts, state.replaced);
    } catch (e) {
        result = emptyResult(opts.manifest);
        result.failures.push(String(e && e.message ? e.message : e));
    }
    if (result.ok) {
        UndoStack.accept(opts.undo || "Load from Blender");
        result.put_back = null;
    } else {
        UndoStack.cancel();
        result.put_back = { problems: putBack(state) };
        result.warnings = [];
    }
    return result;
}

// Why loadOrPutBack's result is not ok, for the user and for Blender (`kept`: dbb_link.js handleClaimed).
function failureText(result) {
    const why = result.failures.slice(0, 3);
    if (result.failures.length > why.length) {
        why.push("and " + (result.failures.length - why.length) + " more");
    }
    const left = result.put_back.problems;
    const saved = result.clothing.filter(function (c) { return c.saved; }).map(function (c) { return c.saved; })
        .concat(result.saved_files);
    return "Daz Studio could not load the package: " + (why.join("; ") || "there is nothing in it to load")
        + ". The scene was put back" + (left.length ? ", except " + left.join("; ") : "") + "."
        + (saved.length ? " The clothing files it saved stay: " + saved.join(", ") + "." : "")
        + (result.kept ? " The package is kept: open its scene, or select the figure, and run Load from Blender." : "");
}

// What a package holds, for the question before it is loaded: a line for each part.
function contents(manifest) {
    const labels = {}; // of a prop, "=" + label: whether the scene has one of this name (loading adds another)
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        labels["=" + Scene.getNode(i).getLabel()] = true;
    }
    const sent = sentProps();
    const maps = manifest.assets.filter(function (a) { return a.type === "displacement"; }).length;
    return manifest.assets.filter(function (a) { return a.type !== "displacement"; }).map(function (a) {
        if (a.type === "prop" && a.owner && (sent["=" + a.owner] || []).length === 1) {
            return "A prop: " + a.target_label + " (in place of the one in the scene)";
        }
        if (a.type === "prop") {
            return labels["=" + a.target_label] ? "A prop: " + a.target_label + " (the scene has one of this name: this "
                + "will be another)" : "A prop: " + a.target_label;
        }
        return a.type === "morph" ? "A morph: " + a.name : a.type === "shape" ? "A body shape: " + a.name
            : a.type === "pose" ? "A pose: " + a.name : "Clothing: " + a.name;
    }).concat(maps ? ["Detail maps: " + maps] : [], (manifest.cameras || []).map(function (c) { return "A camera: " + c.label; }));
}

module.exports = {
    loadPackage: loadPackage,
    loadOrPutBack: loadOrPutBack,
    failureText: failureText,
    contents: contents,
    readManifest: readManifest,
    channelOf: channelOf,
    transfer: transfer, // for tests: the same Transfer Utility settings on another mesh
    projectionTemplate: projectionTemplate,
    smoother: dbb.smoother, // for tests: a node's mesh smoothing modifier
    smoothingOf: smoothingOf, // and what it holds
    smoothClothing: smoothClothing, // for tests: the smoothing a fitted item gets
    PLUGIN_VERSION: "0.5.0",
    FORMAT_VERSION: FORMAT_VERSION, // the exchange format version this loader reads (the AI tools check it)
};
