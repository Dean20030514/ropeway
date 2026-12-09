// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// "Blender to Daz" loader: brings the morphs, pose presets, displacement maps and clothing of a blender_to_daz
// package (format/SPEC.md, format 0.12) into the current scene.
// CommonJS module (Daz Studio 6.26 supports require()): const dbbIn = require("./dbb_import.js");
//   dbbIn.loadPackage({ manifest: "C:/.../manifest.json", morphs: true, pose: true, maps: true, clothing: true })
// returns { ok, manifest, morphs: [{ name, label, group, figure, value, updated, mapped }],
//           poses: [{ name, figure, channels, sliders, changed, unlocked }],
//           maps: [{ name, figure, material, file, gamma, strength, min, max, subd_level, render_level, replaced }],
//           clothing: [{ name, label, figure, vertices, bones, template, fit_error, saved }],
//           timeline, warnings: [...], timings: {...} }.
// A package with a timeline (plan item 10.2) keys its pose presets at every frame: Daz takes the frame rate and range
// (timeline: { fps, start_frame, frame_count, current_frame } as set, else null) and each pose also has frames, keys
// and blocked: [{ channel, frame, frames, value, target, limited }], the channels that did not reach the preset's
// value (limited: held by their limits) from their first such frame on.
// Undo: wrapped in one hold (UndoStack.beginHold() / accept(), or beginUndo() / acceptUndo() as Load from Blender.dsa
// does) the load is one undo step (checked with pose presets, animated ones and their timeline included: undo gives
// the frame rate, ranges and time back, tests/daz/undo_timeline.dsa; morphs and maps not tested); without a hold Daz
// records only its own file loads, one entry each. Clothing is not undoable and stays after undo (loadClothing).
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
//   kept when that shows it (channels the pose drives). Its modifier values (the sliders, format/SPEC.md "Sliders")
//   are own values, as in Daz's own expression presets, and are set first.
"use strict";

const dbb = require("./dbb_export.js");

const FORMAT = "dazblender-exchange";
const FORMAT_VERSION = "0.12";
const TOLERANCE = 1e-4; // degrees, cm or scale units: channels closer than this count as reached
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
        throw new Error(path + " is not a DazBlenderBridge exchange package");
    }
    if (m.format_version !== FORMAT_VERSION) {
        throw new Error(path + " has format " + m.format_version + "; this script reads " + FORMAT_VERSION
            + " (update the Blender add-on and the Daz scripts together)");
    }
    if (m.direction !== "blender_to_daz") {
        throw new Error(path + " was written for Blender (direction " + m.direction + "), not for Daz");
    }
    return m;
}

// ---------------------------------------------------------------- scene

function rootFigure(node) {
    let n = node;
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

function findTarget(asset, preferred) {
    // the figure a morph or pose belongs to: same geometry asset (morphs; fitted figures such as geografts too), then
    // the selected figure or the one fitted to it, the same label, or the only candidate
    const byGeometry = !!asset.target_geometry_url;
    const cands = figures(byGeometry).filter(function (n) {
        return !byGeometry || geometryUri(n) === asset.target_geometry_url;
    });
    const mine = preferred ? cands.filter(function (n) { return n === preferred || rootFigure(n) === preferred; }) : [];
    if (mine.length === 1) {
        return mine[0];
    }
    const byLabel = cands.filter(function (n) { return String(n.getLabel()) === asset.target_label; });
    if (byLabel.length === 1) {
        return byLabel[0];
    }
    if (cands.length === 1) {
        return cands[0];
    }
    throw new Error(cands.length === 0
        ? "no figure in the scene matches " + asset.target_label + " (load it first)"
        : "several figures match " + asset.target_label + ": select the one to use");
}

function saveSelection() {
    const nodes = [];
    for (let i = 0; i < Scene.getNumSelectedNodes(); i++) {
        nodes.push(Scene.getSelectedNode(i));
    }
    return { nodes: nodes, primary: Scene.getPrimarySelection() };
}

function restoreSelection(saved) {
    Scene.selectAllNodes(false);
    saved.nodes.forEach(function (n) { n.select(true); });
    if (saved.primary) {
        Scene.setPrimarySelection(saved.primary);
    }
}

function selectOnly(node) {
    Scene.selectAllNodes(false);
    node.select(true);
    Scene.setPrimarySelection(node);
}

// ---------------------------------------------------------------- morphs

function loadMorph(fig, asset, packageDir, warnings) {
    const data = readJson(asset.path);
    const lib = data.modifier_library && data.modifier_library[0];
    if (!lib || !lib.morph) {
        throw new Error(asset.path + " holds no morph");
    }
    const name = String(lib.id);
    const obj = fig.getObject();
    const nv = obj.getCurrentShape().getGeometry().getNumVertices();
    if (lib.morph.vertex_count !== nv) {
        throw new Error("made for " + lib.morph.vertex_count + " vertices, " + fig.getLabel() + " has " + nv);
    }
    const cm = App.getContentMgr();
    const mapped = !!cm.contentDirectoryIsMapped(asset.content_dir);
    let m = obj.findModifier(name);
    let updated = false;
    if (m) {
        // loaded before (an earlier export of the same shape key): Daz keeps the old deltas cached, replace them
        const uri = decodeURIComponent(String(m.assetUri || "").split("#")[0]);
        const ours = [decodeURIComponent(String(data.asset_info.id)), "/" + String(asset.path).replace(/\\/g, "/")];
        if (ours.indexOf(uri) < 0) {
            throw new Error("already a morph of " + fig.getLabel() + " (" + uri + "); rename the shape key in Blender");
        }
        const d = m.getDeltas();
        if (d.usesDeferredLoading()) {
            d.loadDeltas();
        }
        d.removeAllDeltas();
        lib.morph.deltas.values.forEach(function (v) { d.addDelta(v[0], new DzVec3(v[1], v[2], v[3])); });
        updated = true;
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
                + "this morph with the figure next time; add it in Edit > Preferences > Content Directory Manager");
        }
    }
    // the value is set once every morph of the package is loaded (loadPackage): dialling a figure's morph first would
    // let Daz project it onto a geograft that is about to get its own morph of that name
    const ctl = m.getValueControl();
    return {
        ctl: ctl,
        info: { name: name, label: String(ctl.getLabel()), group: String(ctl.getPath()), figure: String(fig.getLabel()),
            value: ctl.getValue(), updated: updated, mapped: mapped },
    };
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

function applyPose(fig, asset, warnings) {
    // Daz loads the preset as a double click does: its values become the own values, and Daz adds what formulas give.
    // Then every channel must show what Blender showed (format/SPEC.md "DSON assets written by Blender to Daz"):
    // `asset.shown` where formulas add to the own value, else the preset's value. Only a channel that shows something
    // else (a formula Blender evaluates otherwise, a figure changed since it was sent, a limit) gets another own value.
    const duf = readJson(asset.path);
    const shown = asset.shown || {};
    const targets = [];
    const missing = [];
    (duf.scene && duf.scene.animations || []).forEach(function (a) {
        const c = presetTarget(fig, a.url);
        if (c) {
            const value = a.keys[0][1];
            targets.push({ url: a.url, prop: c.prop, own: c.own, value: value,
                shown: shown[a.url] ? shown[a.url][0] : value });
        } else {
            missing.push(a.url);
        }
    });
    selectOnly(fig);
    App.getContentMgr().openFile(asset.path, true);
    dbb.settle();
    const changed = {}, unlocked = {};
    function setRaw(t, raw) {
        const locked = t.prop.isLocked();
        if (locked) {
            t.prop.lock(false);
            unlocked[t.url] = true;
        }
        t.prop.setValue(raw);
        if (locked) {
            t.prop.lock(true);
        }
        changed[t.url] = true;
    }
    function setShown(t) {
        // the raw value at which Daz shows `t.shown`. Daz clamps raw value plus ERC to the channel's limits, so at a
        // limit what Daz shows minus the raw value is not what ERC adds: the limits are off for the moment
        // (tests/daz/probe_pose_load.dsa: a lower eyelid left at its limit by an earlier pose kept twice the value)
        const clamped = t.prop.isClamped();
        if (clamped) {
            t.prop.setIsClamped(false);
        }
        try {
            setRaw(t, t.prop.getRawValue() + t.shown - t.prop.getValue());
        } finally {
            if (clamped) {
                t.prop.setIsClamped(true);
            }
        }
    }
    // Every own value as the preset has it: Daz's own loading leaves locked channels as they were.
    targets.forEach(function (t) {
        if (Math.abs(t.prop.getRawValue() - t.value) > TOLERANCE) {
            setRaw(t, t.value);
        }
    });
    // Then the channels that do not show what Blender showed. Several passes, because a channel can drive others.
    for (let pass = 0; pass < 4; pass++) {
        let off = 0;
        targets.forEach(function (t) {
            if (!t.own && Math.abs(t.shown - t.prop.getValue()) > TOLERANCE) {
                off++;
                setShown(t);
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
        if (Math.abs(v - want) > TOLERANCE) {
            const limited = t.prop.isClamped() && (want < t.prop.getMin() || want > t.prop.getMax());
            warnings.push(asset.name + ": " + t.url.replace("name://@selection", "") + " is " + v.toFixed(4)
                + " instead of " + want.toFixed(4) + (limited ? " (outside its limits " + t.prop.getMin() + " to "
                + t.prop.getMax() + "; turn limits off to reach it)" : ""));
        }
    });
    if (missing.length) {
        warnings.push(asset.name + ": " + missing.length + " channels not found on " + fig.getLabel() + ", e.g. " + missing[0]);
    }
    return {
        name: asset.name, figure: String(fig.getLabel()), channels: targets.length,
        sliders: targets.filter(function (t) { return t.own; }).length,
        changed: Object.keys(changed).length, unlocked: Object.keys(unlocked).length,
    };
}

// ---------------------------------------------------------------- animated poses (plan item 10.2)

const TICKS_PER_SECOND = 4800;

function setTimeline(timeline, warnings) {
    // Daz Studio's frame rate, animation range and play range from the package's timeline (format/SPEC.md
    // "Animation"). Daz keeps the play range within the animation range, also while undoing, which replays these
    // changes backwards: the animation range first takes in both the old and the new ranges, then the play range is
    // set, then the animation range, so the old play range comes back inside the old animation range (setting the
    // animation range first left the undone play range cut to the new one; reported by DazBlenderMCP 2026-12-07)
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

function applyAnimatedPose(fig, asset, timeline, range, warnings) {
    // Every frame of the range as applyPose sets one pose: the preset's own values, then each channel that does not
    // show what Blender showed (`asset.shown`, else the preset's value) gets the own value at which it does. A
    // property is left as it is while it has the preset's own value and Daz shows what it should with it; from the
    // first frame where it does not, it is keyed at every frame, the frames before with the raw values they had, so no
    // key changes a frame already set. Keys are linear.
    const duf = readJson(asset.path);
    const shown = asset.shown || {};
    const targets = [];
    const missing = [];
    (duf.scene && duf.scene.animations || []).forEach(function (a) {
        const c = presetTarget(fig, a.url);
        if (c) {
            const values = frameValues(a.keys, timeline, a.url);
            const s = shown[a.url];
            targets.push({ url: a.url, prop: c.prop, own: c.own, values: values,
                shown: !s ? values : values.map(function (_v, i) { return s.length === 1 ? s[0] : s[i]; }),
                keyed: false, setAt: -1, raws: [], off: null });
        } else {
            missing.push(a.url);
        }
    });
    const n = range.frames;
    const unlocked = {};
    function unlocking(t, fn) {
        const locked = t.prop.isLocked();
        if (locked) {
            t.prop.lock(false);
            unlocked[t.url] = true;
        }
        try {
            fn();
        } finally {
            if (locked) {
                t.prop.lock(true);
            }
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
        // keys the raw value at which Daz shows `t.shown[i]`, worked out with the limits off for the moment (see
        // applyPose); false when that is the raw value it has (a limit keeps the channel from the value)
        const clamped = t.prop.isClamped();
        if (clamped) {
            t.prop.setIsClamped(false);
        }
        try {
            const raw = t.prop.getRawValue();
            const want = raw + t.shown[i] - t.prop.getValue();
            if (Math.abs(want - raw) <= TOLERANCE * 1e-3) {
                return false;
            }
            key(t, i, want);
            return true;
        } finally {
            if (clamped) {
                t.prop.setIsClamped(true);
            }
        }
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
            if (t.keyed || Math.abs(t.prop.getRawValue() - t.values[i]) > TOLERANCE) {
                key(t, i, t.values[i]);
            }
        });
        for (let pass = 0; pass < 4; pass++) {
            let off = 0;
            targets.forEach(function (t) {
                if (!t.own && Math.abs(t.shown[i] - t.prop.getValue()) > TOLERANCE && keyShown(t, i)) {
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
            if (Math.abs(v - want) > TOLERANCE) {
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
        const limited = t.prop.isClamped() && (t.off.target < t.prop.getMin() || t.off.target > t.prop.getMax());
        const channel = t.url.replace("name://@selection", "");
        blocked.push({ channel: channel, frame: t.off.frame, frames: t.off.count, value: t.off.value,
            target: t.off.target, limited: limited });
        warnings.push(asset.name + ": " + channel + " is " + t.off.value.toFixed(4) + " instead of "
            + t.off.target.toFixed(4) + " at frame " + t.off.frame + (t.off.count > 1 ? " (and " + (t.off.count - 1)
            + " more frames)" : "") + (limited ? " (outside its limits " + t.prop.getMin() + " to "
            + t.prop.getMax() + "; turn limits off to reach it)" : ""));
    });
    if (missing.length) {
        warnings.push(asset.name + ": " + missing.length + " channels not found on " + fig.getLabel() + ", e.g. " + missing[0]);
    }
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
    // format/SPEC.md "Displacement maps": the map goes on the material's Iray Uber displacement (gamma 1, strength 1),
    // with its range and enough SubD Displacement Level for the render to reach the level it was baked at
    const shape = fig.getObject().getCurrentShape();
    let mat = null;
    for (let i = 0; i < shape.getNumMaterials() && !mat; i++) {
        if (String(shape.getMaterial(i).getName()) === asset.material) {
            mat = shape.getMaterial(i);
        }
    }
    if (!mat) {
        throw new Error(fig.getLabel() + " has no material " + asset.material);
    }
    const props = {};
    DISPLACEMENT.forEach(function (label) {
        const p = mat.findProperty(label) || mat.findPropertyByLabel(label);
        if (!p) {
            throw new Error(asset.material + " (" + mat.className() + ") has no " + label
                + " property; displacement maps need an Iray Uber material");
        }
        props[label] = p;
    });
    if (!new DzFileInfo(asset.path).exists()) {
        throw new Error("the map " + asset.path + " is missing");
    }
    const strength = props["Displacement Strength"];
    const old = strength.getMapValue();
    const oldFile = old && old.getFilename ? String(old.getFilename()) : "";
    if (oldFile && oldFile !== asset.path) {
        warnings.push(fig.getLabel() + " / " + asset.material + ": displacement map " + oldFile + " replaced");
    }
    const tex = App.getImageMgr().getImage(asset.path);
    if (!tex) {
        throw new Error("Daz could not load " + asset.path);
    }
    tex.setGamma(1.0); // the image manager's gamma 0 (automatic) would read the grey values as sRGB
    strength.setMap(tex);
    strength.setValue(1);
    props["Minimum Displacement"].setValue(asset.displacement_min);
    props["Maximum Displacement"].setValue(asset.displacement_max);
    const render = shape.getSubDRenderLevel ? shape.getSubDRenderLevel() : 0;
    props["SubD Displacement Level"].setValue(Math.max(0, Math.min(MAX_SUBD_DISPLACEMENT, asset.detail_level - render)));
    return {
        name: asset.name, figure: String(fig.getLabel()), material: asset.material, file: String(tex.getFilename()),
        gamma: tex.getGamma(), strength: strength.getValue(), min: props["Minimum Displacement"].getValue(),
        max: props["Maximum Displacement"].getValue(), subd_level: props["SubD Displacement Level"].getValue(),
        render_level: render, replaced: oldFile || null,
    };
}

// ---------------------------------------------------------------- clothing

// AssetEntry.projection -> the end of a projection template folder's name (format/SPEC.md "Clothing")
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

function transfer(fig, prop, template) {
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
    tu.setTransferFaceGroups(true);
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

function saveClothing(item, asset, author, warnings) {
    // as File > Save As > Support Asset > Figure/Prop Assets: data/<author>/Clothing/<name>/ and the wearable .duf at
    // saved_path, which fits the item to the selected figure when loaded
    const cm = App.getContentMgr();
    if (!cm.contentDirectoryIsMapped(asset.content_dir)) {
        warnings.push(asset.name + ": " + asset.content_dir + " is not a Daz content directory, so Daz will not find "
            + "the saved clothing's files; add it in Edit > Preferences > Content Directory Manager");
    }
    new DzDir(dbb.folderOf(asset.saved_path)).mkpath(dbb.folderOf(asset.saved_path));
    const filter = new DzNodeSupportAssetFilter();
    filter.setNode(item);
    const s = new DzFileIOSettings();
    filter.getDefaultOptions(s);
    s.setStringValue("RunSilent", "yes");
    s.setStringValue("BaseDataPath", asset.content_dir);
    s.setStringValue("VendorName", author);
    s.setStringValue("ProductName", "Clothing");
    s.setStringValue("ItemName", asset.name);
    const err = filter.doSave(s, asset.saved_path, "");
    const code = err && err.valueOf ? err.valueOf() : err;
    if (code || !new DzFileInfo(asset.saved_path).exists()) {
        throw new Error("Daz could not save " + asset.saved_path + " (error " + code + ")");
    }
    return asset.saved_path;
}

function fitClothing(fig, asset, warnings) {
    // format/SPEC.md "Clothing": open the prop, fit it to the figure at rest with the Transfer Utility, put the pose
    // back, and save it when asked
    if (!new DzFileInfo(asset.path).exists()) {
        throw new Error("the clothing file " + asset.path + " is missing");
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
    if (fig.getNodeParent && fig.getNodeParent()) {
        warnings.push(asset.name + ": " + fig.getLabel() + " is parented to " + fig.getNodeParent().getLabel()
            + "; the clothing was placed for the figure at the origin");
    }
    const known = {};
    sceneNodes().forEach(function (n) { known[elementKey(n)] = true; });
    Scene.selectAllNodes(false);
    App.getContentMgr().openFile(asset.path, true);
    dbb.settle();
    const added = sceneNodes().filter(function (n) { return !known[elementKey(n)] && !n.inherits("DzBone"); });
    const prop = added.filter(function (n) { return n.getObject() && String(n.getName()) === asset.name; })[0]
        || added.filter(function (n) { return n.getObject(); })[0];
    if (!prop) {
        throw new Error("Daz did not load " + asset.path + " (see Help > Troubleshooting > View Log File)");
    }
    const label = String(prop.getLabel());
    const saved = [];
    let item = null;
    let fitError = null;
    try {
        dbb.setRestChannels(fig, saved); // the clothing is in the figure's rest space, at the origin
        dbb.setRestPose(fig, saved);
        dbb.settle();
        const modelled = worldPoints(prop);
        item = transfer(fig, prop, template);
        if (!item) {
            // the result is a new figure fitted to this one, labelled with the prop's name (DS 6.26)
            item = sceneNodes().filter(function (n) {
                const target = n.inherits("DzFigure") && n.getFollowTarget ? n.getFollowTarget() : null;
                const l = String(n.getLabel());
                return target && elementKey(target) === elementKey(fig) && (l === label || l === asset.name)
                    && !known[elementKey(n)];
            })[0] || null;
        }
        if (!item) {
            throw new Error("the Transfer Utility did not fit " + label + " to " + fig.getLabel()
                + "; it stays in the scene as a prop");
        }
        if (String(item.getName()) !== asset.name) {
            item.setName(asset.name); // the Transfer Utility appends the vertex count (DS 6.26)
        }
        if (String(item.getLabel()) !== label) {
            item.setLabel(label); // and labels it with the prop's name: back to the Blender object's name
        }
        fitError = maxDistance(worldPoints(item), modelled);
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
        fit_error: fitError, saved: null,
    };
    if (asset.saved_path) {
        info.saved = saveClothing(item, asset, author, warnings);
    }
    return info;
}

function loadClothing(fig, asset, warnings) {
    // Not undoable: nothing of this step is recorded (format/SPEC.md "Clothing"). Daz Studio 6.26's Transfer Utility
    // drops every undo item the enclosing hold recorded before it, so a recorded load undid into the unfitted prop
    // back at the scene root and the figure in its rest pose, and left what was recorded earlier in the same hold
    // (the package's morphs and pose, the caller's own changes) in place; its redo loses the fitted figure's bones.
    // With the stack locked the rest of the hold undoes and redoes as recorded. lock() counts, so a caller's lock
    // stays (docs/ai/agents/platform-facts.md "Daz: undo", tests/daz/undo_clothing.dsa).
    UndoStack.lock();
    try {
        return fitClothing(fig, asset, warnings);
    } finally {
        UndoStack.unlock();
    }
}

// ---------------------------------------------------------------- package

function loadPackage(opts) {
    const t0 = Date.now();
    const result = { ok: false, manifest: opts.manifest, morphs: [], poses: [], maps: [], clothing: [], warnings: [],
        timeline: null, timings: {} };
    const manifest = readManifest(opts.manifest);
    const packageDir = dbb.folderOf(opts.manifest);
    const preferred = rootFigure(opts.figure || Scene.getPrimarySelection());
    const saved = saveSelection();
    const timeline = manifest.timeline || null; // pose presets with a key per frame (format/SPEC.md "Animation")
    let range = null;
    let failed = 0;
    try {
        ["morph", "pose", "displacement", "clothing"].forEach(function (type) {
            if ((type === "morph" && opts.morphs === false) || (type === "pose" && opts.pose === false)
                || (type === "displacement" && opts.maps === false) || (type === "clothing" && opts.clothing === false)) {
                return;
            }
            const loaded = [];
            manifest.assets.filter(function (a) { return a.type === type; }).forEach(function (asset) {
                try {
                    const fig = findTarget(asset, preferred);
                    if (type === "morph") {
                        const r = loadMorph(fig, asset, packageDir, result.warnings);
                        r.value = asset.value;
                        loaded.push(r);
                    } else if (type === "pose" && timeline) {
                        if (!range) {
                            range = setTimeline(timeline, result.warnings);
                            result.timeline = { fps: TICKS_PER_SECOND / range.step, start_frame: range.first,
                                frame_count: range.frames, current_frame: timeline.current_frame };
                        }
                        result.poses.push(applyAnimatedPose(fig, asset, timeline, range, result.warnings));
                    } else if (type === "pose") {
                        result.poses.push(applyPose(fig, asset, result.warnings));
                    } else if (type === "clothing") {
                        result.clothing.push(loadClothing(fig, asset, result.warnings));
                    } else {
                        result.maps.push(loadDisplacement(fig, asset, result.warnings));
                    }
                } catch (e) {
                    failed++;
                    result.warnings.push(asset.name + ": " + e.message);
                }
            });
            loaded.forEach(function (r) {
                if (r.value !== null && r.value !== undefined) {
                    r.ctl.setValue(r.value);
                }
            });
            dbb.settle();
            loaded.forEach(function (r) {
                r.info.value = r.ctl.getValue();
                result.morphs.push(r.info);
            });
        });
    } finally {
        if (range) {
            Scene.setTime(timeline.current_frame * range.step);
        }
        restoreSelection(saved);
    }
    result.ok = failed === 0
        && result.morphs.length + result.poses.length + result.maps.length + result.clothing.length > 0;
    result.timings.total = Date.now() - t0;
    return result;
}

module.exports = {
    loadPackage: loadPackage,
    readManifest: readManifest,
    channelOf: channelOf,
    transfer: transfer, // for tests: the same Transfer Utility settings on another mesh
    projectionTemplate: projectionTemplate,
    PLUGIN_VERSION: "0.3.0",
    FORMAT_VERSION: FORMAT_VERSION, // the exchange format version this loader reads (DazBlenderMCP checks it)
};
