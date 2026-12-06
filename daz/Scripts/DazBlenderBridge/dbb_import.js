// DAZ Studio version 6 filetype DAZ Script
// "Blender to Daz" loader: brings the morphs, pose presets and displacement maps of a blender_to_daz package
// (format/SPEC.md, format 0.7) into the current scene.
// CommonJS module (Daz Studio 6.26 supports require()): const dbbIn = require("./dbb_import.js");
//   dbbIn.loadPackage({ manifest: "C:/.../manifest.json", morphs: true, pose: true, maps: true })
// returns { ok, manifest, morphs: [{ name, label, group, figure, value, updated, mapped }],
//           poses: [{ name, figure, channels, changed, unlocked }],
//           maps: [{ name, figure, material, file, gamma, strength, min, max, subd_level, render_level, replaced }],
//           warnings: [...], timings: {...} }.
//
// Measured in Daz Studio 6.26 (tests/daz/probe_load.dsa, docs/ai/agents/live-testing.md):
// - a morph asset merged with openFile() needs its scene instance to name a parent: a small loader .duf (written
//   into the package folder) attaches the morph file to the selected figure; this works from folders that are not
//   content directories too;
// - merging the same morph file again keeps Daz's cached deltas, so a morph that is already on the figure gets its
//   deltas replaced in place (DzMorphDeltas);
// - a pose preset sets raw channel values: what ERC adds (Genesis 9's eye convergence) comes on top, and locked
//   channels do not change. The preset's values are what Blender showed, so every channel is then set so that Daz
//   shows that value (locked channels are unlocked for it and locked again).
"use strict";

const dbb = require("./dbb_export.js");

const FORMAT = "dazblender-exchange";
const FORMAT_VERSION = "0.7";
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

function folderOf(path) {
    return String(path).replace(/\\/g, "/").replace(/\/[^\/]*$/, "");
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

function settle() {
    if (typeof processEvents === "function") {
        processEvents();
    }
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
        settle();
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

const URL_PATTERN = /^name:\/\/@selection(?:\/([^:#?]+))?(?:#([^:?]+))?:\?([a-z]+)\/([a-z]+)\/value$/;

function channelOf(fig, url) {
    const p = URL_PATTERN.exec(url);
    if (!p) {
        return null;
    }
    if (p[2]) {
        const mod = fig.getObject().findModifier(decodeURIComponent(p[2]));
        return mod ? mod.getValueControl() : null;
    }
    const node = p[1] ? fig.findBone(decodeURIComponent(p[1])) : fig;
    const getter = CHANNELS[p[3]] && CHANNELS[p[3]][p[4]];
    return node && getter && node[getter] ? node[getter]() : null;
}

function applyPose(fig, asset, warnings) {
    selectOnly(fig);
    App.getContentMgr().openFile(asset.path, true);
    settle();
    const duf = readJson(asset.path);
    const targets = [];
    const missing = [];
    (duf.scene && duf.scene.animations || []).forEach(function (a) {
        const prop = channelOf(fig, a.url);
        if (prop) {
            targets.push({ url: a.url, prop: prop, value: a.keys[0][1] });
        } else {
            missing.push(a.url);
        }
    });
    // Set what Daz shows (getValue) to the preset's value: what ERC adds on top is subtracted from the raw value.
    // Several passes, because a channel can drive others.
    const changed = {}, unlocked = {};
    for (let pass = 0; pass < 4; pass++) {
        let off = 0;
        targets.forEach(function (t) {
            const diff = t.value - t.prop.getValue();
            if (Math.abs(diff) <= TOLERANCE) {
                return;
            }
            off++;
            const locked = t.prop.isLocked();
            if (locked) {
                t.prop.lock(false);
                unlocked[t.url] = true;
            }
            t.prop.setValue(t.prop.getRawValue() + diff);
            if (locked) {
                t.prop.lock(true);
            }
            changed[t.url] = true;
        });
        if (off === 0) {
            break;
        }
    }
    settle();
    targets.forEach(function (t) {
        const v = t.prop.getValue();
        if (Math.abs(v - t.value) > TOLERANCE) {
            const limited = t.prop.isClamped() && (t.value < t.prop.getMin() || t.value > t.prop.getMax());
            warnings.push(asset.name + ": " + t.url.replace("name://@selection", "") + " is " + v.toFixed(4)
                + " instead of " + t.value.toFixed(4) + (limited ? " (outside its limits " + t.prop.getMin() + " to "
                + t.prop.getMax() + "; turn limits off to reach it)" : ""));
        }
    });
    if (missing.length) {
        warnings.push(asset.name + ": " + missing.length + " channels not found on " + fig.getLabel() + ", e.g. " + missing[0]);
    }
    return {
        name: asset.name, figure: String(fig.getLabel()), channels: targets.length,
        changed: Object.keys(changed).length, unlocked: Object.keys(unlocked).length,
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

// ---------------------------------------------------------------- package

function loadPackage(opts) {
    const t0 = Date.now();
    const result = { ok: false, manifest: opts.manifest, morphs: [], poses: [], maps: [], warnings: [], timings: {} };
    const manifest = readManifest(opts.manifest);
    const packageDir = folderOf(opts.manifest);
    const preferred = rootFigure(opts.figure || Scene.getPrimarySelection());
    const saved = saveSelection();
    let failed = 0;
    try {
        ["morph", "pose", "displacement"].forEach(function (type) {
            if ((type === "morph" && opts.morphs === false) || (type === "pose" && opts.pose === false)
                || (type === "displacement" && opts.maps === false)) {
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
                    } else if (type === "pose") {
                        result.poses.push(applyPose(fig, asset, result.warnings));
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
            settle();
            loaded.forEach(function (r) {
                r.info.value = r.ctl.getValue();
                result.morphs.push(r.info);
            });
        });
    } finally {
        restoreSelection(saved);
    }
    result.ok = failed === 0 && result.morphs.length + result.poses.length + result.maps.length > 0;
    result.timings.total = Date.now() - t0;
    return result;
}

module.exports = {
    loadPackage: loadPackage,
    readManifest: readManifest,
    channelOf: channelOf,
    PLUGIN_VERSION: "0.1.0",
};
