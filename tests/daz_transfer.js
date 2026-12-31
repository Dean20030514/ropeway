// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The transfer's Daz scripts (daz/scripts) under Node with stand-ins for Daz Studio's objects (root plan item 88): what a
// live run cannot make happen, or only with the user's own clicks: a cancel after dForce ran, a disk that fails, a
// package taken while the question was open. Files are real, in a temporary folder. The stand-ins hold only what these
// cases use, by the names of the DAZ Script reference (DS 6.26 SDK). dbb_simulate.js by itself: tests/daz_simulate.js.
// Run by crates/ropeway/tests/daz_simulate.rs, or by hand: node tests/daz_transfer.js [another folder of the scripts]
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const vm = require("node:vm");

const SCRIPTS = path.resolve(process.argv[2] || path.join(__dirname, "../daz/scripts")).replace(/\\/g, "/");
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "ropeway-daz-")).replace(/\\/g, "/");
const DAZ_TEMP = TMP + "/daz-temp";
fs.mkdirSync(DAZ_TEMP);
let made = 0;
const signals = []; // what was connected
const folder = (name) => TMP + "/" + (++made) + "-" + name;

// ---------------------------------------------------------------- files

const failing = new Set(); // paths nothing can be written to

class DzFile {
    constructor(file) { this.file = String(file); }
    exists() { return fs.existsSync(this.file); }
    open(mode) {
        this.parts = [];
        this.writes = !!(mode & DzFile.WriteOnly);
        if (!this.writes) { return this.exists(); }
        if (failing.has(this.file) || ((mode & DzFile.NewOnly) && this.exists()) || !fs.existsSync(path.dirname(this.file))) {
            return false;
        }
        fs.writeFileSync(this.file, "");
        return true;
    }
    write(text) { this.parts.push(Buffer.from(text, "latin1")); }
    writeBytes(b) { this.parts.push(Buffer.from(b)); return b.byteLength; }
    read() { return fs.readFileSync(this.file, "latin1"); }
    close() { if (this.writes) { fs.writeFileSync(this.file, Buffer.concat(this.parts)); } }
    copy(to) { fs.copyFileSync(this.file, to); return true; }
    remove() {
        if (!this.exists()) { return false; }
        fs.unlinkSync(this.file);
        return true;
    }
}
Object.assign(DzFile, { ReadOnly: 1, WriteOnly: 2, Truncate: 8, NewOnly: 0x40 });

class DzFileInfo {
    constructor(file) { this.file = String(file); }
    exists() { return fs.existsSync(this.file); }
    // QFileInfo: the text before the last "/", "." when there is none
    path() { return this.file.indexOf("/") < 0 ? "." : this.file.replace(/\/[^\/]*$/, "") || "/"; }
    lastModified() { return new Date(this.exists() ? fs.statSync(this.file).mtimeMs : 0); }
}

class DzDir {
    constructor(dir) { this.dir = String(dir); }
    exists() { return fs.existsSync(this.dir) && fs.statSync(this.dir).isDirectory(); }
    mkpath(dir) {
        try {
            fs.mkdirSync(dir, { recursive: true });
            return true;
        } catch (e) {
            return false;
        }
    }
    entryList(filters) {
        return fs.readdirSync(this.dir).filter((n) => fs.statSync(this.dir + "/" + n).isFile()
            && filters.some((f) => new RegExp("^" + f.replace(/\./g, "\\.").replace(/\*/g, ".*") + "$", "i").test(n)));
    }
    remove(name) { return new DzFile(this.dir + "/" + name).remove(); }
    rename(from, to) {
        if (fs.existsSync(this.dir + "/" + to) || !fs.existsSync(this.dir + "/" + from)) { return false; }
        fs.renameSync(this.dir + "/" + from, this.dir + "/" + to);
        return true;
    }
}
DzDir.Files = 2;

// ---------------------------------------------------------------- the scene

const BASES = { DzFigure: ["DzSkeleton", "DzNode"], DzBone: ["DzNode"], DzNode: [], DzImageProperty: ["DzProperty"],
    DzDForceModifier: ["DzModifier"], DzDForceHairGenerationModifier: ["DzModifier"], DzMeshSmoothModifier: ["DzModifier"], DzMorph: ["DzModifier"],
    DzFloatProperty: ["DzNumericProperty"], DzBoolProperty: ["DzNumericProperty"],
    DzEnumProperty: ["DzNumericProperty"], DzNumericProperty: [], DzPushNode: ["DzNode"], DzGroupNode: ["DzNode"],
    DzInstanceNode: ["DzNode"], DzPointLight: ["DzLight", "DzCamera", "DzNode"], DzBasicCamera: ["DzCamera", "DzNode"],
    DzColorProperty: ["DzProperty"], DzNodeProperty: ["DzProperty"], DzInstanceGroupNode: ["DzInstanceNode", "DzNode"] };
const EMPTY = ["DzBone", "DzPointLight", "DzBasicCamera", "DzGroupNode", "DzInstanceNode", "DzInstanceGroupNode"]; // no geometry of their own
const kind = (cls, members) => Object.assign({ className: () => cls, inherits: (c) => c === cls || BASES[cls].includes(c) },
    members);
const IDENTITY = { m11: 1, m12: 0, m13: 0, m14: 0, m21: 0, m22: 1, m23: 0, m24: 0, m31: 0, m32: 0, m33: 1, m34: 0 };
const STEP = 160; // 30 fps: DzTime ticks per frame

let scene;
let nextId = 0;

function property(cls, name, value) {
    return kind(cls, { getName: () => name, getLabel: () => name, getValue: () => value, getBoolValue: () => !!value,
        setValue: (v) => { value = v; } });
}

// what keeps clothing out of `item` (a DzMeshSmoothModifier, collisions on)
function smoothing(item) {
    const props = [property("DzBoolProperty", "Enable Smoothing", true), property("DzEnumProperty", "Smoothing Type", 1),
        property("DzNumericProperty", "Smoothing Iterations", 2), property("DzNumericProperty", "Collision Iterations", 3),
        property("DzBoolProperty", "Interactive Update", false)];
    return kind("DzMeshSmoothModifier", { findProperty: (n) => props.filter((p) => p.getName() === n)[0] || null,
        getCollisionItem: () => item, getName: () => "Mesh Smoothing" });
}

// a property with a key a frame, each value for one of them (a colour: [r, g, b])
function keyed(name, values) {
    const at = (t) => values[Math.round((t === undefined ? scene.time : t) / STEP)];
    const colour = Array.isArray(values[0]);
    return kind(colour ? "DzColorProperty" : "DzFloatProperty", { getName: () => name, getLabel: () => name + " (label)",
        getNumKeys: () => values.length, getKeyTime: (i) => i * STEP, getValue: at,
        getColorValue: (t) => ({ red: at(t)[0], green: at(t)[1], blue: at(t)[2] }), elementID: ++nextId });
}

// a morph of a quad: lifts vertex 0 by `lift` cm at 1. o: { value, uri, group, locked, range, keys (time -> value) }
function morph(name, lift, options) {
    const o = Object.assign({ value: 0, uri: "/data/DAZ%203D/Morphs/" + name + ".dsf#" + name, group: "/Morphs", locked: false,
        range: [0, 1], keys: {} }, options);
    const clamp = (v) => Math.min(Math.max(v, o.range[0]), o.range[1]);
    const control = Object.assign(property("DzFloatProperty", "Value", 0), { getLabel: () => name + " (label)",
        getPath: () => o.group, getMin: () => o.range[0], getMax: () => o.range[1], setMinMax: (a, b) => { o.range = [a, b]; },
        isClamped: () => true, isLocked: () => o.locked, lock: (on) => { o.locked = on; },
        getValue: (t) => clamp(t === undefined ? o.value : o.keys[t]), getRawValue: () => o.value,
        setValue: (...a) => { // at a time: its key there; else the current value, and that of the key at the current time
            if (o.locked) { return; }
            const time = a.length > 1 ? a[0] : scene.time;
            if (time in o.keys) { o.keys[time] = a[a.length - 1]; }
            if (time === scene.time) { o.value = a[a.length - 1]; }
        }, getNumKeys: () => Object.keys(o.keys).length, getKeyTime: (i) => Number(Object.keys(o.keys)[i]),
        getNumControllers: () => 0, elementID: ++nextId });
    const deltas = { list: [[0, 0, lift, 0]], getNumDeltas: () => 1, getDeltaIndex: () => 0,
        getDeltaVec: () => ({ x: 0, y: lift, z: 0 }), usesDeferredLoading: () => false, removeAllDeltas: () => { deltas.list = []; },
        addDelta: (i, v) => { deltas.list.push([i, v.x, v.y, v.z]); },
        copyDeltas: () => { const was = deltas.list; return { copyDeltasTo: (d) => { d.list = was; } }; } };
    const m = kind("DzMorph", { o: o, elementID: ++nextId, getName: () => name, assetUri: o.uri, getValueControl: () => control,
        getDeltas: () => deltas });
    control.getOwner = () => m;
    return m;
}

// A quad in the scene. o: { cls, type (its dForce modifier's, none without), frozen, drape (cm it falls once simulated),
// draped (now), cached (vertices of the cached mesh), modifiers, texture, follow, graft, bones, children, x (its place),
// centre (the x of it and its items), size, target, single, items (the x of an instance group's) }
function node(label, options) {
    const o = Object.assign({ cls: "DzNode", drape: 6, draped: false, cached: 4, modifiers: [], bones: [], hidden: [],
        faces: 1, hiddenFaces: [], skin: [], children: [], x: 0, centre: 0, size: 1, items: [], keyed: [] },
        options);
    const at = (x, size) => Object.assign({}, IDENTITY, { m11: size, m22: size, m33: size, m14: x });
    const base = [[0, 100, 0], [10, 100, 0], [10, 100, 10], [0, 100, 10]];
    const mesh = { getName: () => label, assetUri: "/data/" + label, getNumVertices: () => 4,
        getVertex: (i) => ({ x: base[i][0], y: base[i][1], z: base[i][2] }), getNumMaterialGroups: () => 1,
        getMaterialGroup: () => ({ getName: () => "Cloth" }), getNumFaceGroups: () => 0, getUVs: () => null, getNumFacets: () => 1,
        getFacet: () => ({ vertIdx1: 0, vertIdx2: 1, vertIdx3: 2, vertIdx4: 3, faceGroupIndex: 0, materialIndex: 0 }),
        hasHiddenFacets: () => o.hiddenFaces.length > 0, isFacetHidden: (i) => o.hiddenFaces.includes(i),
        makeCopy() {
            const hidden = new Set(o.hiddenFaces);
            return Object.assign({}, this, { getNumFacets: () => o.faces, isFacetHidden: (i) => hidden.has(i),
                hide: (i) => hidden.add(i) });
        } };
    const image = kind("DzImageProperty", { getLabel: () => "Base Color", getName: () => "Base Color",
        getValue: () => o.texture ? { getFilename: () => o.texture } : null });
    const material = { getName: () => "Cloth", getMaterialName: () => "Iray Uber", getNumProperties: () => 1 + o.keyed.length,
        getProperty: (i) => i ? o.keyed[i - 1] : image };
    // Daz's own marking, on the mesh it is given: a bone's own faces (its option `skin`)
    const shape = { getGeometry: () => mesh, getNumMaterials: () => 1, getMaterial: () => material,
        setFacetsForNodeVisibility: (figure, target, isRender) => {
            assert.notEqual(target, mesh); // else the marks stay on the user's figure
            figure.getAllBones().forEach((b) => {
                if (!b.isVisible() || (isRender && !b.isVisibleInRender())) { b.o.skin.forEach((i) => target.hide(i)); }
            });
        } };
    if (o.type !== undefined) {
        o.modifiers.push(kind("DzDForceModifier", { getName: () => "dForce", getSimulationObjectType: () => o.type,
            getFreezeSimulation: () => !!o.frozen, setFreezeSimulation: (on) => { o.frozen = on; },
            clearSimulationData: () => { o.draped = false; },
            getFreezeSimulationControl: () => ({ getNumKeys: () => 0, isLocked: () => false }) }));
    }
    const object = { getCurrentShape: () => shape, getNumModifiers: () => o.modifiers.length, getModifier: (i) => o.modifiers[i],
        findModifier: (name) => o.modifiers.filter((m) => m.getName() === name)[0] || null,
        forceCacheUpdate: () => {}, getCachedGeom: () => ({ getNumVertices: () => o.cached,
            getVertex: (i) => ({ x: base[i][0], y: base[i][1] - (o.draped ? o.drape : 0), z: base[i][2] }) }) };
    const n = kind(o.cls, { o: o, elementID: ++nextId, assetUri: "", getName: () => label.replace(/ /g, "_"),
        getLabel: () => label, getObject: () => EMPTY.includes(o.cls) ? null : object, isVisible: () => !o.hidden.includes("all"),
        isVisibleInViewport: () => !o.hidden.includes("viewport"), isVisibleInRender: () => !o.hidden.includes("render"),
        getNodeChildren: (all) => o.children.concat(all ? [].concat(...o.children.map((k) => k.getNodeChildren(true))) : []),
        getNodeParent: () => o.parent || null, getWSTransform: () => at(o.x, o.size),
        getOrigin: () => ({ x: o.centre, y: 0, z: 0 }), getOrientation: () => ({ w: 1, x: 0, y: 0, z: 0 }), getRotationOrder: () => "XYZ",
        getNumProperties: () => EMPTY.includes(o.cls) ? o.keyed.length : 0, getProperty: (i) => o.keyed[i],
        findProperty: () => null, select: () => {},
        addNodeChild(k, inPlace) {
            assert.equal(k.o.parent, null); // straight from another parent Daz Studio does not keep its place
            if (inPlace) { k.keep(k.stands() - o.x); }
            k.o.parent = n;
            o.children.push(k);
        },
        removeNodeChild(k, inPlace) {
            assert.equal(k.o.parent, n);
            if (inPlace) { k.keep(k.stands()); }
            k.o.parent = null;
            o.children = o.children.filter((c) => c !== k);
        },
        addDataItem: (item) => { o.items = (o.items || []).concat([item]); },
        findDataItem: (name) => (o.items || []).filter((i) => i.name === name)[0] || null });
    o.children.forEach((k) => { k.o.parent = n; });
    if (/Instance/.test(o.cls)) {
        Object.assign(n, { getTarget: () => o.target || null, getCopyModeControl: () => property("DzEnumProperty", "Instance Mode",
            o.single ? 1 : 0), getNumberOfGroupItems: () => o.items.length, getGroupItem: (i) => ({
            getLabel: () => i ? "Item " + i : "", getWSTransform: () => at(o.items[i], 1),
            getOriginValues: () => ({ x: o.centre, y: 0, z: 0 }) }) });
    }
    if (o.cls === "DzBone") {
        n.getEndPoint = () => ({ x: 0, y: 10, z: 0 });
        n.inheritsScale = () => true;
        const channel = (name, value) => Object.assign(property("DzFloatProperty", name, value), { getNumControllers: () => 0,
            isClamped: () => false, getRawValue: () => value, elementID: ++nextId, getNumKeys: () => 0 });
        ["X", "Y", "Z"].forEach((axis) => [["Pos", 0], ["Rot", 0], ["Scale", 1]].forEach(([what, value]) => {
            const c = channel(axis + what, value);
            n["get" + axis + what + "Control"] = () => c;
        }));
        const general = channel("Scale", 1);
        n.getScaleControl = () => general;
    }
    if (o.cls === "DzFigure") {
        Object.assign(n, { getFollowTarget: () => o.follow || null, getAllBones: () => o.bones,
            findBone: (name) => o.bones.filter((b) => b.getName() === name)[0] || null, getSkinBinding: () => null,
            isGraftFollowing: () => !!o.graft, getNumWeldPoints: () => 1, getFollowerWeldIndex: () => 0,
            getFollowTargetWeldIndex: () => 0, getFollowTargetHiddenFaces: () => [] });
    }
    scene.nodes.push(n);
    return n;
}

// A camera with the properties a record reads; `own`: one of the viewports' own views, no node of the scene
function camera(label, own, values) {
    const n = node(label, { cls: "DzBasicCamera" });
    const props = Object.assign({ "Focal Length": 65, "Frame Width": 36, "Depth of Field": 200, Aperature: 22, Perspective: 1 }, values);
    n.findProperty = (name) => name in props ? property("DzFloatProperty", name, props[name]) : null;
    n.isViewCamera = () => !!own;
    if (own) { scene.nodes.pop(); }
    return n;
}

// The channels of a camera (camera()) that a load sets
function cameraChannels(n) {
    const channel = (cls, name, value) => Object.assign(property(cls, name, value), { getNumKeys: () => 0, isLocked: () => false,
        setBoolValue(v) { this.setValue(v); } });
    const props = {};
    [["Perspective", true], ["DOF", false], ["Local Dimensions", false]].forEach(([k, v]) => { props[k] = channel("DzBoolProperty", k, v); });
    [["Frame Width", 36], ["Focal Length", 65], ["Depth of Field", 200], ["Aperature", 22], ["Aperture Blades", 0],
        ["Aperture Blade Rotation", 0], ["Lens Shift X", 0], ["Lens Shift Y", 0]].forEach(([k, v]) => {
        props[k] = channel("DzFloatProperty", k, v);
    });
    n.findProperty = (name) => props[name] || null;
    ["XPos", "YPos", "ZPos", "XRot", "YRot", "ZRot"].forEach((c) => {
        const p = channel("DzFloatProperty", c, 0);
        n["get" + c + "Control"] = () => p;
    });
    return Object.assign(n, { setWSPos: () => {}, setWSRot: () => {} });
}

function start() {
    scene = { nodes: [], time: 0, selected: [], simulate: () => {
        scene.nodes.forEach((n) => { if (n.o.type && !n.o.frozen) { n.o.draped = true; } });
    }, asked: [], shown: [], status: [], answer: 0, loads: [], render: [], locked: 0 };
    failing.clear();
}

class Widget {
    constructor() { Object.assign(this, { text: "", checked: false, enabled: true, visible: true, caption: "" }); }
    addWidget() {} addItem() {} setWidget() {} setColSpacing() {} setColStretch() {} adjustSize() {} getWidget() { return {}; }
}
for (const name of ["DzBasicDialog", "DzCheckBox", "DzGroupBox", "DzGridLayout", "DzRadioButton", "DzLabel", "DzLineEdit",
    "DzPushButton", "DzScrollArea", "DzComboBox"]) {
    globalThis[name] = Widget;
}

const framesSetting = property("DzEnumProperty", "Frames To Simulate", 1);
const manager = { getActiveSimulationEngine: () => ({ inherits: (c) => c === "DzDForceEngine" }),
    getSimulationElementObjects: () => [{ inherits: (c) => c === "DzDForceEngineSettings", findProperty: () => framesSetting }],
    simulate() {
        scene.simulate();
        manager.end(true);
        return { valueOf: () => 0 };
    } };
const appSettings = {};

Object.assign(globalThis, {
    DzFile, DzFileInfo, DzDir, print: () => {},
    Scene: { getTime: () => scene.time, setTime: (t) => { scene.time = t; }, getTimeStep: () => STEP, setTimeStep: () => {},
        getPlayRange: () => ({ start: 0, end: 2 * STEP }), setPlayRange: () => {}, getAnimRange: () => ({ start: 0, end: 2 * STEP }),
        setAnimRange: () => {}, getNumNodes: () => scene.nodes.length, getNode: (i) => scene.nodes[i],
        getSelectedNodeList: () => scene.selected, getNumSelectedNodes: () => scene.selected.length,
        getSelectedNode: (i) => scene.selected[i], getPrimarySelection: () => scene.selected[0] || null,
        selectAllNodes: () => {}, setPrimarySelection: () => {}, removeNode: () => true },
    App: { getTempPath: () => DAZ_TEMP, longVersionString: "6.26.0.0", getSimulationMgr: () => manager,
        getDocumentsPath: () => TMP + "/documents", showPrompts: () => false, statusLine: (t) => { scene.status.push(t); },
        getContentMgr: () => ({ getNumContentDirectories: () => 0, contentDirectoryIsMapped: (d) => d !== TMP + "/unmapped",
        getAbsolutePaths: (types, relative) => (scene.libraries || []).map((d) => d + relative).filter((p) => fs.existsSync(p)),
        openFile: (path) => { if (scene.opens) { scene.opens(path); } return true; } }),
        getRenderMgr: () => ({ getRenderElementObjects: () => scene.render, getActiveRenderer: () => null,
            getRenderOptions: () => ({ imageSize: { width: 10, height: 10 }, setAspectRatio: () => {} }) }) },
    MainWindow: { getViewportMgr: () => {
        if (!scene.view) { throw new Error("no viewport"); }
        return { getActiveViewport: () => ({ get3DViewport: () => ({ getCamera: () => scene.view.shown }) }),
            getViewCamera: (type) => type === DzCamera.PerspectiveCamera ? scene.view.perspective : null };
    } },
    DzCamera: { PerspectiveCamera: 6 },
    DzContentMgr: { NativeDirs: 0 },
    MessageBox: { question: (text, title, first) => {
        scene.asked.push(text);
        scene.button = first;
        return scene.onQuestion ? scene.onQuestion() : 0;
    },
        information: (text) => { scene.shown.push(text); }, warning: (text) => { scene.shown.push(text); } },
    FileDialog: { doFileDialog: () => scene.picked },
    UndoStack: { beginHold() {}, accept() {}, cancel() {}, lock() { scene.locked++; }, unlock() { scene.locked--; } },
    DzProcess: class { systemEnvironment() { return ["ROPEWAY_MAILBOX=" + scene.mailbox]; } },
    DzSimpleElementData: class {
        constructor(name, persistent) {
            this.name = name;
            assert.equal(persistent, true); // else it is not saved with the scene
            const values = {};
            this.getSettings = () => ({ getStringValue: (k, d) => k in values ? values[k] : d,
                setStringValue: (k, v) => { values[k] = String(v); } });
        }
    },
    DzVec3: class { constructor(x, y, z) { this.x = x; this.y = y; this.z = z; } },
    DzTimeRange: class { constructor(start, end) { this.start = start; this.end = end; } },
    Size: class { constructor(width, height) { this.width = width; this.height = height; } },
    DzAppSettings: class {
        constructor(group) { this.group = appSettings[group] = appSettings[group] || {}; }
        getStringValue(k, d) { return k in this.group ? this.group[k] : d; }
        getBoolValue(k, d) { return k in this.group ? this.group[k] : d; }
        setStringValue(k, v) { this.group[k] = String(v); }
        setBoolValue(k, v) { this.group[k] = !!v; }
    },
    connect: (sender, signal, slot) => {
        signals.push({ from: sender, then: slot });
        if (signal.indexOf("simulationFinished") === 0) { manager.end = slot; }
    },
    disconnect: () => {}, processEvents: () => {}, sleep: () => {}, setBusyCursor: () => {}, clearBusyCursor: () => {},
});

const dbb = require(SCRIPTS + "/dbb_export.js");
const link = require(SCRIPTS + "/dbb_link.js");
const dbbIn = require(SCRIPTS + "/dbb_import.js");
const dialog = require(SCRIPTS + "/dbb_dialog.js");
const lastSends = require(SCRIPTS + "/dbb_sent.js");

const send = (nodes, options) => dbb.exportPackage(Object.assign({ folder: folder("package"), nodes: nodes }, options));
const objectOf = (r, i) => JSON.parse(fs.readFileSync(r.folder + "/objects/" + r.objects[i || 0].id + ".json", "utf8"));

// Runs a script of the content library as Daz Studio does; `args`: what it was started with.
function run(name, args) {
    const file = SCRIPTS + "/" + name;
    vm.runInThisContext("(function (require, getArguments, getScriptFileName) {" + fs.readFileSync(file, "utf8") + "\n})",
        { filename: file })(require, () => args || [], () => file);
}

// the message box a script showed, a line each
const box = () => { assert.equal(scene.shown.length, 1); return scene.shown[0].split("\n"); };

const STAYS = "The dForce simulation stays in the scene; Clear Simulation Data removes it";

// ---------------------------------------------------------------- cases

// what sendPackage() gives when Blender answered that it has imported the package
const IMPORTED = { state: "replied", reply: { ok: true, content: [{ type: "text", text: "Blender imported it" }] }, otherVersions: [] };

// a figure with a pose control in each of two groups, a shape control and two morphs that are on
const POSES = "/Pose Controls/Head/Mouth", ARMS = "/Pose Controls/Arms", FACE = "/Actor/Head/Face";
function person(label) {
    return node(label, { cls: "DzFigure", modifiers: [morph("Smile", 1, { value: 0.5, group: POSES }), morph("Raise", 2, { group: ARMS }),
        morph("Chin", 3, { value: 1, group: FACE }), morph("Fat", 5, { value: 1 }), morph("Tall", 7, { value: 0.5 })] });
}
// the height of the rest shape Blender would look the figure up by
const restOf = (r) => objectOf(r).update_of.samples[0][2];

// a mailbox with requests of Blender's; send(name) adds one with a package of its own and gives its paths
function mailbox() {
    const root = scene.mailbox = folder("mailbox");
    fs.mkdirSync(root + "/inbox/daz", { recursive: true });
    let n = 0;
    return { root: root, send(name) {
        const dir = folder("sent-" + name);
        fs.mkdirSync(dir);
        const manifest = dir + "/manifest.json";
        const write = (assets) => fs.writeFileSync(manifest, JSON.stringify({ format: "dazblender-exchange",
            format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", assets: assets, cameras: [] }));
        write([]);
        const id = "20261224T00000" + (++n) + "Z-blender-" + name;
        const file = root + "/inbox/daz/" + id + ".json";
        fs.writeFileSync(file, JSON.stringify({ format: "ropeway-mailbox", format_version: "0.1", id: id,
            created: "2026-12-24T00:00:0" + n + ".000Z", action: "import_package", manifest: manifest, options: {} }));
        fs.utimesSync(file, new Date(), new Date(Date.now() - 60000 + 1000 * n)); // newer than the one before
        return { id: id, file: file, manifest: manifest, fill: write,
            reply: () => { try { return JSON.parse(fs.readFileSync(root + "/replies/" + id + ".json", "utf8")); }
                catch (e) { return null; } } };
    } };
}

// loadOrPutBack() answers for a package without looking into it, as after a load that worked
function loads(answer) {
    const real = dbbIn.loadOrPutBack;
    dbbIn.loadOrPutBack = (opts) => {
        scene.loads.push(opts.manifest);
        return answer || { ok: true, manifest: opts.manifest, morphs: [{ label: "Smile", figure: "Genesis 9", group: "/", value: 1 }],
            poses: [], warnings: [], put_back: null, timings: { total: 100 } };
    };
    return () => { dbbIn.loadOrPutBack = real; };
}

const cases = {
    // ---- the export
    "what is animated and goes only as it is now is named"() {
        const moving = keyed("YRotate", [0, 45, 90]);
        const lamp = node("Lamp", { cls: "DzPointLight", keyed: [keyed("Intensity", [1, 0.5, 0]),
            keyed("Color", [[255, 0, 0], [255, 0, 0], [0, 0, 255]]), keyed("Flux", [1500, 1500, 1500])] });
        const holder = node("Holder", { cls: "DzGroupNode", children: [lamp] });
        holder.getYRotControl = () => moving;
        const still = node("Still", { cls: "DzPointLight", keyed: [keyed("Intensity", [1, 1, 1])] });
        const wall = node("Wall", { keyed: [keyed("Luminance", [0, 0, 5]), keyed("Glossiness", [1, 1, 1])] });
        const env = { findProperty: () => null, getNumProperties: () => 1, getProperty: () => keyed("Environment Intensity", [1, 2, 3]) };
        scene.render = [env];
        const said = (nodes, options) => send(nodes, options).warnings.filter((w) => w.includes("animated"));
        const goes = " is animated, but only sent as at the current frame: ";
        assert.deepEqual(said([lamp, still, wall], { animation: true }), [
            "the light Lamp" + goes + "Intensity (label), Color (label), YRotate (label)",
            "a material of Wall" + goes + "Luminance (label)",
            "Iray's environment or tone mapping" + goes + "Environment Intensity (label)"]);
        assert.deepEqual(said([lamp, still, wall]), []); // one frame was asked for
        // what holds the light goes too: the light is on it in Blender
        const stand = node("Stand", { children: [node("Bulb", { cls: "DzPointLight" })] });
        stand.getYRotControl = () => moving;
        scene.render = [];
        assert.deepEqual(said([stand, stand.o.children[0]], { animation: true }), []);
        assert.deepEqual(said([stand.o.children[0]], { animation: true }), ["the light Bulb" + goes + "YRotate (label)"]);
        // what Iray's sun points at: named once when it is a light that goes
        const lit = node("Spot", { cls: "DzPointLight" });
        const mark = node("Mark");
        lit.getYRotControl = mark.getYRotControl = () => moving;
        let target = lit;
        scene.render = [{ findProperty: (n) => n === "SS Sun Direction" ? property("DzNodeProperty", n, target) : null,
            getNumProperties: () => 0, getProperty: () => null }];
        lit.o.keyed = [moving];
        assert.deepEqual(said([lit], { animation: true }), ["the light Spot" + goes + "YRotate (label)"]);
        target = mark;
        assert.deepEqual(said([lit], { animation: true }), ["the light Spot" + goes + "YRotate (label)",
            "Iray's environment or tone mapping" + goes + "YRotate (label)"]);
    },
    "cancelled after dForce ran: the answer says that it did"() {
        const shirt = node("Shirt", { type: 1 });
        const before = send([shirt], { simulate: true, progress: () => false });
        assert.deepEqual([before.cancelled, before.simulation, shirt.o.draped], [true, null, false]);
        const r = send([shirt], { simulate: true, progress: (text) => text !== "Writing the package" });
        assert.deepEqual([r.ok, r.cancelled, r.simulation.ran, r.simulation.objects], [false, true, true, ["Shirt"]]);
        assert.equal(typeof r.simulation.seconds, "number");
        assert.deepEqual([shirt.o.draped, fs.existsSync(r.folder)], [true, false]);
    },
    "a note leaves Send to Blender quiet, a warning does not"() {
        const lamp = node("Lamp", { cls: "DzPointLight" }); // without most of a light's properties
        const r = send([lamp]);
        assert.deepEqual(r.notes, r.warnings);
        assert.match(r.notes.join("\n"), /^lights without .*; their defaults exported$/);
        r.link = { state: "replied", reply: { ok: true, warnings: [] }, otherVersions: [] };
        const quiet = (change) => link.quietSend(Object.assign({}, r, change));
        assert.deepEqual([quiet({}), quiet({ notes: [] }), quiet({ warnings: r.warnings.concat(["Lamp: not sent"]) }),
            quiet({ link: Object.assign({}, r.link, { reply: { ok: true, warnings: ["Lamp: dark"] } }) })],
            [true, false, false, false]);
        assert.deepEqual(link.realWarnings({ warnings: ["a", "b"], notes: ["b"] }), ["a"]);
    },
    "Send to Blender cancelled after dForce ran: the status line says what stays"() {
        scene.selected = [node("Shirt", { type: 1 })];
        for (const simulate of [true, false]) {
            const real = dbb.exportPackage;
            const ask = dialog.build;
            dialog.build = () => ({ dlg: { exec: () => true }, accept: () => ({ folder: folder("package"), simulate: simulate }) });
            dbb.exportPackage = (opts) => real(Object.assign(opts, { progress: (text) => text !== "Writing the package" }));
            try {
                run("Send to Blender.dsa");
            } finally {
                dbb.exportPackage = real;
                dialog.build = ask;
            }
        }
        assert.deepEqual(scene.shown, []);
        assert.deepEqual(scene.status, ["Send to Blender: cancelled, nothing was exported. " + STAYS,
            "Send to Blender: cancelled, nothing was exported"]);
    },
    "an export that breaks off after dForce ran says what stays"() {
        const shirt = node("Shirt", { type: 1 });
        const dir = folder("package");
        failing.add(dir + "/objects/Shirt.json");
        assert.throws(() => send([shirt], { folder: dir, simulate: true }),
            (e) => e.message === "cannot write " + dir + "/objects/Shirt.json\n" + STAYS);
        assert.throws(() => send([shirt], { folder: dir }), (e) => e.message === "cannot write " + dir + "/objects/Shirt.json");
    },
    "frozen clothing keeps its drape"() {
        const r = send([node("Shirt", { type: 1, frozen: true, draped: true })], { simulate: true });
        assert.equal(objectOf(r).cache.frame_count, 1);
        assert.ok(fs.statSync(r.folder + "/cache/Shirt.pc2").size > 32);
        assert.deepEqual([r.simulation.ran, r.simulation.objects], [false, ["Shirt"]]);
        assert.deepEqual(r.warnings.filter((w) => /simulate/.test(w)),
            ["nothing to simulate: the dForce clothing is frozen or hidden, and goes as it looks now"]);
        const plain = send([scene.nodes[0]], {}); // not asked for: as posed
        assert.equal(objectOf(plain).cache, undefined);
    },
    "clothing as it is draped now, without the animation"() {
        const r = send([node("Shirt", { type: 1, draped: true })], { simulation: true });
        assert.equal(objectOf(r).cache.frame_count, 1);
        assert.deepEqual([r.simulation, r.warnings], [{ ran: false, seconds: 0, objects: ["Shirt"] }, []]);
        const none = send([node("Chair")], { simulation: true });
        assert.deepEqual([none.simulation, none.warnings], [null, ["nothing goes as it is draped: no dForce clothing in it"]]);
    },
    "dForce ran but no result could be read: it still ran"() {
        const shirt = node("Shirt", { type: 1, cached: 3 }); // a cached mesh of another size than the shirt's
        const r = send([shirt], { simulate: true });
        assert.deepEqual([r.ok, r.simulation.ran, r.simulation.objects], [true, true, []]);
        assert.equal(send([shirt], {}).simulation, null);
    },
    "what Blender would not smooth is not warned about"() {
        const wall = node("Wall");
        const told = (r) => r.warnings.filter((w) => /keeps it out of/.test(w));
        const shirt = node("Shirt", { type: 1, modifiers: [smoothing(wall)] });
        assert.equal(told(send([shirt], {})).length, 1); // the shirt alone: Blender would, but has no wall
        const draped = send([shirt], { simulate: true });
        assert.deepEqual([told(draped), objectOf(draped).smoothing.collide], [[], true]);
        const figure = node("Genesis 9", { cls: "DzFigure" });
        const graft = node("Graft", { cls: "DzFigure", follow: figure, graft: true, modifiers: [smoothing(wall)] });
        const r = send([figure, graft], {});
        const record = objectOf(r, r.objects.findIndex((o) => o.id === "Graft"));
        assert.deepEqual([told(r), record.smoothing, record.graft.vertex_pairs], [[], null, [[0, 0]]]);
    },
    "a failed export leaves no old manifest, and an export only takes its own old files away"() {
        const dir = folder("package");
        const texture = (name) => { fs.writeFileSync(DAZ_TEMP + "/" + name, name); return DAZ_TEMP + "/" + name; };
        const shirt = node("Shirt", { type: 1, texture: texture("old \u00e9.png") });
        assert.ok(send([shirt], { folder: dir, simulate: true }).ok);
        const files = () => fs.readdirSync(dir, { recursive: true }).map((f) => String(f).replace(/\\/g, "/"))
            .filter((f) => fs.statSync(dir + "/" + f).isFile()).sort();
        assert.deepEqual(files(), ["cache/Shirt.pc2", "manifest.json", "objects/Shirt.bin", "objects/Shirt.json",
            "textures/old \u00e9.png"]);
        const mine = ["cache/mine.pc2", "hd/mine.bin", "objects/mine.json", "textures/mine.png", "notes.txt"];
        fs.mkdirSync(dir + "/hd");
        mine.concat(["hd/Shirt.bin"]).forEach((f) => fs.writeFileSync(dir + "/" + f, "x")); // the last: from an HD export
        shirt.o.texture = texture("new.png");
        fs.writeFileSync(dir + "/manifest.json", fs.readFileSync(dir + "/manifest.json", "utf8") // not the exporter's own
            .replace("{", '{"x": "textures/\\u002e\\u002e\\u002fnotes.txt",'));

        failing.add(dir + "/objects/Shirt.bin");
        assert.throws(() => send([shirt], { folder: dir }), /cannot write/);
        assert.deepEqual(files(), mine.concat(["textures/new.png"]).sort());

        failing.clear();
        assert.ok(send([shirt], { folder: dir }).ok);
        shirt.o.texture = texture("third.png");
        assert.ok(send([shirt], { folder: dir }).ok);
        assert.deepEqual(files(), mine.concat(["manifest.json", "objects/Shirt.bin", "objects/Shirt.json",
            "textures/third.png"]).sort());
    },
    "what is held hangs from its bone, whatever was selected first"() {
        const figure = node("Genesis 9", { cls: "DzFigure" });
        const hand = Object.assign(node("Hand", { cls: "DzBone" }), { getSkeleton: () => figure,
            getNodeParent: () => figure });
        const group = Object.assign(node("Group"), { getNodeParent: () => hand, getObject: () => null });
        const sword = Object.assign(node("Sword"), { getNodeParent: () => group });
        const rider = Object.assign(node("Rider", { cls: "DzFigure" }), { getNodeParent: () => hand });
        const ring = Object.assign(node("Ring"), { getNodeParent: () => rider });
        figure.getNodeChildren = () => [hand, group, sword, rider, ring];
        rider.getNodeChildren = () => [ring];
        for (const nodes of [[figure, rider, sword, ring], [ring, sword, rider, figure], [hand, ring, rider, sword]]) {
            const r = send(nodes, {});
            const held = {};
            r.objects.forEach((o, i) => { const rec = objectOf(r, i); held[o.id] = [rec.parent, rec.parent_bone]; });
            assert.deepEqual(held, { Genesis_9: [null, null], Sword: ["Genesis_9", "Hand"], Rider: ["Genesis_9", "Hand"],
                Ring: ["Rider", null] });
            assert.equal(r.objects[0].id, "Genesis_9");
        }
        // two that do not go with the figure keep each other
        assert.equal(objectOf(send([ring, rider], {}), 1).parent, "Rider");
    },
    "what hangs from a bone of strands hair hangs from the hair"() {
        const figure = node("Genesis 9", { cls: "DzFigure" });
        const generator = kind("DzDForceHairGenerationModifier", { getName: () => "Hair", getGeneratesForRender: () => true,
            getPreviewRenderHairsControl: () => property("DzBoolProperty", "Preview PR Hairs", true) });
        const hair = node("Hair", { cls: "DzFigure", follow: figure, modifiers: [generator] });
        const lock = Object.assign(node("Lock", { cls: "DzBone" }), { getSkeleton: () => hair, getNodeParent: () => hair });
        const pin = Object.assign(node("Pin"), { getNodeParent: () => lock });
        hair.getNodeChildren = () => [lock, pin];
        const mesh = hair.getObject().getCurrentShape().getGeometry();
        const cached = hair.getObject().getCachedGeom;
        hair.getObject().getCachedGeom = () => Object.assign(cached(), { getNumMaterialGroups: () => 1,
            getMaterialGroup: mesh.getMaterialGroup, getNumPolylines: () => 1, getPolylineVertexIndices: () => [0, 1, 2],
            getPolylineMaterialGroupIndex: () => 0 });
        const why = "Pin: hangs from Hair itself in Blender, not from its bone Lock (the hair goes there as strands, "
            + "without bones)";
        for (const strands of [false, true]) {
            mesh.getNumPolylines = () => strands ? 1 : 0;
            const r = send([figure, hair], {});
            const record = objectOf(r, r.objects.findIndex((o) => o.id === "Pin"));
            assert.deepEqual([record.parent, record.parent_bone, r.warnings.filter((w) => /hangs from/.test(w))],
                ["Hair", strands ? null : "Lock", strands ? [why] : []]);
        }
    },
    "a sculpt Blender sent is at 0 in the rest shape and goes along with its value"() {
        const file = "/D%3A/Lib/data/Daz%203D/Genesis%209/Base/Morphs/DazBlenderBridge/";
        const belly = morph("Belly", 5, { value: 0.5, uri: file + "Belly.dsf#Belly", locked: true });
        const off = morph("Off", 7, { uri: file + "Off.dsf#Off" });
        const again = morph("Again", 11, { value: 0.25, uri: "#Again", group: "/Morphs/DazBlenderBridge" }); // sent twice
        const noted = morph("Mine", 13, { value: 0.75, uri: "/C%3A/Scenes/a.duf#Mine", group: "/Body/My Group" });
        const fat = morph("Fat", 2, { value: 1 });
        const own = morph("Own", 3, { value: 1, uri: "#Own", group: "/Body/My Group" }); // the user's, made in Daz Studio
        const figure = node("Genesis 9", { cls: "DzFigure", modifiers: [belly, off, again, noted, fat, own] });
        dbb.noteSculpt(figure, "Mine", "/Body/My Group");
        dbb.noteSculpt(figure, "Again", "/Morphs/DazBlenderBridge"); // its group tells already
        assert.equal(figure.findDataItem("RopewaySculpts").getSettings().getStringValue("names", ""), "Mine");

        const sculpts = [{ name: "Belly", value: 0.5 }, { name: "Off", value: 0 }, { name: "Again", value: 0.25 },
            { name: "Mine", value: 0.75 }];
        const whole = objectOf(send([figure], {}));
        assert.deepEqual(whole.sculpts, sculpts);
        assert.deepEqual(whole.morphs.map((m) => [m.name, m.kind, m.value]), [["Belly", "shape", 0.5], ["Again", "shape", 0.25],
            ["Mine", "shape", 0.75]]);
        const pose = objectOf(send([figure], { poseOnly: true }));
        assert.deepEqual([pose.sculpts, pose.morphs], [sculpts, []]);
        assert.equal(pose.update_of.samples[0][2], 105); // the quad with Fat and Own, without the sculpts
        assert.deepEqual([belly, off, again, noted, fat, own].map((m) => m.o.value), [0.5, 0, 0.25, 0.75, 1, 1]);
        assert.equal(belly.o.locked, true);

        // the clothing alone: its figure is measured the same way
        const shirt = node("Shirt", { cls: "DzFigure", follow: figure });
        assert.equal(objectOf(send([shirt], {})).fitted_to.samples[0][2], 105);
        // nothing from Blender: nothing said
        assert.equal(objectOf(send([node("Plain", { cls: "DzFigure", modifiers: [morph("Fat", 2, { value: 1 })] })], {})).sculpts,
            undefined);
    },
    "what Daz Studio hides is said, whole things and faces"() {
        const bones = [["all"], ["render"], ["viewport"], []].map((hidden, i) => node("Bone " + i, { cls: "DzBone", hidden: hidden,
            skin: [2 * i, 2 * i + 1] }));
        const figure = node("Genesis 9", { cls: "DzFigure", bones: bones, faces: 12, hiddenFaces: [9] }); // 9: Geometry Editor
        const shirt = node("Shirt", { cls: "DzFigure", follow: figure, hidden: ["all"] });
        const things = [["viewport"], ["render"], ["viewport", "render"], []].map((hidden, i) => node("Box " + i, { hidden: hidden }));
        const said = (r, i) => {
            const o = objectOf(r, i);
            return [o.hidden_viewport, o.hidden_render, o.hidden_faces, o.hidden_faces_render];
        };
        const none = [undefined, undefined, undefined, undefined];
        const whole = send([figure, shirt].concat(things), {});
        assert.deepEqual(whole.objects.map((o, i) => said(whole, i)), [[undefined, undefined, [0, 1, 9], [2, 3]],
            [true, true, undefined, undefined], [true, undefined, undefined, undefined], [undefined, true, undefined, undefined],
            [true, true, undefined, undefined], none]);
        // an update leaves what Blender shows alone
        const pose = send([figure, shirt], { poseOnly: true });
        assert.deepEqual(pose.objects.map((o, i) => said(pose, i)), [none, none]);
    },
    "a group goes with what is in it, instances with what they draw"() {
        const instance = (label, target, options) => node(label, Object.assign({ cls: "DzInstanceNode", target: target }, options));
        const chair = node("Chair", { x: 5, size: 2, centre: 2 }), cup = node("Cup"), lamp = node("Lamp", { children: [cup] });
        const second = instance("Chair again", chair, { x: 50, centre: 1, hidden: ["render"] });
        const inner = node("Corner", { cls: "DzGroupNode", children: [lamp, second] });
        const empty = node("Nothing", { cls: "DzGroupNode", children: [node("Nothing either", { cls: "DzGroupNode" })] });
        const set = node("Set", { cls: "DzGroupNode", x: 3, children: [chair, inner, empty] });
        const manifest = () => JSON.parse(fs.readFileSync(folderOf(whole) + "/manifest.json", "utf8"));
        const folderOf = (r) => r.folder;
        let whole = send([set], {});
        let m = manifest();
        assert.deepEqual(m.objects.map((o) => o.id), ["Chair", "Lamp", "Cup"]);
        assert.deepEqual(m.groups.map((g) => [g.id, g.members, g.instanced_only]), [["Set", ["Chair", "Corner"], undefined],
            ["Corner", ["Lamp", "Chair_again"], undefined]]);
        assert.equal(m.groups[0].world_matrix[0][3], 3);
        const [one] = m.instances;
        assert.deepEqual([one.id, one.parent, one.target, one.single, one.items, one.world_matrix[0][3], one.shift,
            one.hidden_render, one.hidden_viewport], ["Chair_again", null, "Chair", false, undefined, 50 - 2, [2 - 1, 0, 0], true, undefined]);
        assert.deepEqual(whole.warnings, ["Nothing: a group with nothing in it to send",
            "Nothing either: a group with nothing in it to send"]);
        assert.deepEqual([whole.groups, whole.instances], [[{ id: "Set", label: "Set" }, { id: "Corner", label: "Corner" }],
            [{ id: "Chair_again", label: "Chair again", of: "Chair", count: 1 }]]);

        // what is not selected comes for its instances only; an instance of an instance draws the first one's target
        const row = node("Row", { cls: "DzInstanceGroupNode", target: second, items: [1, 2], centre: 2, single: true });
        whole = send([row, instance("Corner again", inner)], {});
        m = manifest();
        assert.deepEqual(m.objects.map((o, i) => [o.id, objectOf(whole, i).instanced_only]), [["Chair", true], ["Lamp", true],
            ["Cup", true]]);
        assert.deepEqual(m.groups.map((g) => [g.id, g.members, g.instanced_only]), [["Corner", ["Lamp"], true]]);
        assert.deepEqual(m.instances.map((i) => [i.id, i.target, i.single,
            (i.items || []).map((x) => [x.label, x.world_matrix[0][3]])]),
            [["Row", "Chair", true, [["Row", 1 - 2], ["Item 1", 2 - 2]]], ["Corner_again", "Corner", false, []]]);
        assert.deepEqual([whole.warnings, whole.instances.map((i) => i.count)], [[], [2, 1]]);

        // below an object: found, held by it; its own group is no level
        const table = node("Table", { children: [node("On the table", { cls: "DzGroupNode", children: [instance("Third", chair)] })] });
        whole = send([table, chair], {});
        m = manifest();
        assert.deepEqual([m.groups, m.instances.map((i) => [i.id, i.parent]), objectOf(whole, 1).instanced_only],
            [undefined, [["Third", "Table"]], undefined]);

        // what cannot be drawn is said; an update carries none
        const flat = node("Flat", { size: 0 });
        whole = send([chair, instance("A", null), instance("B", empty), instance("C", flat)], {});
        assert.deepEqual(whole.warnings, ["A: an instance of nothing, not sent",
            "B: not sent, there is nothing to send in Nothing, which it is an instance of",
            "C: not sent, Flat is scaled to nothing"]);
        assert.equal(manifest().instances, undefined);
        const figure = node("Genesis 9", { cls: "DzFigure" });
        whole = send([node("Cast", { cls: "DzGroupNode", children: [figure] }), second], { poseOnly: true });
        assert.deepEqual([whole.ok, manifest().groups, manifest().instances, whole.objects.map((o) => o.label)],
            [true, undefined, undefined, ["Genesis 9"]]);
    },
    "a refused export: the reason comes first"() {
        const figure = node("Genesis 9", { cls: "DzFigure" });
        const camera = kind("DzPushNode", { elementID: ++nextId, getLabel: () => "Push", getObject: () => null,
            getNodeParent: () => null });
        const none = send([camera], {});
        assert.deepEqual([none.ok, none.warnings.length, none.warnings[0]],
            [false, 2, "nothing to export: select a figure, a prop, a group, a camera or a light"]);
        const shirt = node("Shirt", { type: 1 });
        scene.simulate = () => { throw new Error("Device lost"); };
        const failed = send([camera, shirt], { simulate: true });
        assert.deepEqual([failed.ok, failed.warnings.length], [false, 2]);
        assert.deepEqual(failed.warnings[0].split("\n"), ["the simulation failed: Device lost",
            "Any earlier simulation of Shirt was cleared",
            "Clear Simulation Data in Daz Studio gives the posed shape back; Simulate makes a new simulation"]);
        const sliders = send([camera, figure], { slidersOnly: true, sliders: ["/Pose Controls/Head"] });
        assert.equal(sliders.warnings[0], "sliders only: tick the pose control groups to add to Genesis 9");
        const shapes = send([camera, figure], { slidersOnly: true, sliders: ["/Actor/Head"] });
        assert.equal(shapes.warnings[0], "sliders only: shape groups cannot be added to a figure already in Blender; send the "
            + "whole figure with them ticked");
    },

    // ---- the load
    "Load loads the package the question showed"() {
        const mail = mailbox();
        const undo = loads();
        try {
            const shown = mail.send("shown");
            let newer = null;
            scene.onQuestion = () => { newer = mail.send("newer"); return 0; };
            run("Load from Blender.dsa");
            assert.deepEqual([scene.asked.length, scene.button], [1, "&Load"]);
            assert.ok(scene.asked[0].includes(shown.manifest));
            assert.deepEqual(scene.loads, [shown.manifest]);
            assert.deepEqual([shown.reply().ok, fs.existsSync(shown.file)], [true, false]);
            assert.deepEqual([newer.reply(), fs.existsSync(newer.file)], [null, true]); // still waits
        } finally {
            undo();
        }
    },
    // root plan item 131: several wait. Oldest first, each a load of its own; one that is gone meanwhile is said
    "Load All loads what waits, the oldest first"() {
        const undo = loads();
        try {
            const mail = mailbox();
            const [first, gone, last] = ["first", "gone", "last"].map((n) => mail.send(n));
            scene.onQuestion = () => { fs.unlinkSync(gone.file); return 0; };
            run("Load from Blender.dsa");
            assert.deepEqual([scene.asked.length, scene.button], [1, "&Load All"]);
            const at = [first, gone, last].map((p) => scene.asked[0].indexOf(p.manifest));
            assert.ok(at[0] > 0 && at[0] < at[1] && at[1] < at[2], scene.asked[0]);
            assert.deepEqual(scene.loads, [first.manifest, last.manifest]);
            assert.deepEqual([first.reply().ok, last.reply().ok], [true, true]);
            assert.deepEqual(fs.readdirSync(mail.root + "/inbox/daz"), []);
            const text = box();
            assert.deepEqual(text.filter((l) => /^Package |^The package/.test(l)), ["Package 1 of 3:", "Package 2 of 3:",
                "The package is not waiting any more: another Daz Studio loaded it, or Blender took it back", "Package 3 of 3:"]);
        } finally {
            undo();
        }
    },
    "Load All: what has no figure in the scene stays, and is named"() {
        const mail = mailbox();
        const pose = folder("pose") + ".duf";
        fs.writeFileSync(pose, JSON.stringify({ scene: { animations: [] } }));
        const sent = [["Genesis 9", "Walk"], ["Genesis 8 Female", "Sit"], ["Genesis 9", "Run"]].map(([label, name]) => {
            const p = mail.send(name);
            p.fill([{ type: "pose", name: name, target_label: label, path: pose, shown: {} }]);
            return p;
        });
        node("Genesis 9", { cls: "DzFigure" });
        node("Genesis 9 (2)", { cls: "DzFigure" });
        run("Load from Blender.dsa");
        assert.deepEqual(sent.map((p) => p.reply().ok), [true, false, true]);
        assert.match(box().join("\n"), /several figures match Genesis 8 Female[^]*waiting: 1\. Run Load from Blender again/);
        assert.deepEqual(link.offers(mail.root).map((o) => o.request.manifest), [sent[1].manifest]);
    },
    // root plan item 160
    "Load from Blender says in the status bar that all went well, and in a window what is left to see"() {
        const r = (change) => Object.assign({ ok: true, warnings: [], morphs: [], poses: [], timings: { total: 1230 } }, change);
        const smile = { label: "Smile", value: 0.5 };
        const all = r({ morphs: [smile, smile], shapes: [{}], poses: [{}], maps: [{}, {}], clothing: [{}], props: [{}, {}], cameras: [{}] });
        assert.equal(link.quietLoad([all], 0), "Load from Blender: loaded in 1.2 s (morphs: 2; body shapes: 1; poses: 1; "
            + "detail maps: 2; clothing: 1; props: 2; cameras: 1)");
        assert.equal(link.quietLoad([r({ props: [{}] }), r({ props: [{}] })], 0), "Load from Blender: loaded in 2.5 s (props: 2)");
        const still = [[[all], 1], [[all, r({ ok: false })], 0], [[r({ poses: [{}], warnings: ["odd"] })], 0],
            [[r({ morphs: [smile, { label: "Frown", value: 0 }] })], 0]];
        assert.deepEqual(still.map((s) => link.quietLoad(s[0], s[1])), ["", "", "", ""]);
        const mail = mailbox();
        const undo = loads();
        try {
            mail.send("one");
            run("Load from Blender.dsa");
            assert.deepEqual(scene.shown, []);
            assert.match(scene.status.join("\n"), /^Load from Blender: loaded in \d+\.\d s \(morphs: 1\)$/);
        } finally {
            undo();
        }
    },
    "a package picked by hand that was waiting waits no longer"() {
        const undo = loads();
        try {
            const mail = mailbox();
            const [older, newer] = [mail.send("older"), mail.send("newer")];
            scene.onQuestion = () => 1; // Choose File
            scene.picked = older.manifest.replace(/\//g, "\\").toUpperCase();
            run("Load from Blender.dsa");
            assert.deepEqual(scene.loads, [older.manifest]);
            assert.deepEqual([older.reply().ok, fs.existsSync(older.file), fs.existsSync(newer.file)], [true, false, true]);
            start();
            scene.mailbox = mail.root;
            scene.onQuestion = () => 1;
            scene.picked = older.manifest; // again: nobody waits for it
            run("Load from Blender.dsa");
            assert.deepEqual([scene.loads, older.reply().ok, fs.existsSync(newer.file)], [[older.manifest], true, true]);
        } finally {
            undo();
        }
    },
    "what the plugin loads by itself goes to the figure of that name, what the user loads to the selected one"() {
        const mail = mailbox();
        const pose = folder("pose") + ".duf";
        fs.writeFileSync(pose, JSON.stringify({ scene: { animations: [] } }));
        const load = (what) => {
            const p = mail.send("pose");
            p.fill([{ type: "pose", name: "Walk", target_label: "Genesis 9", path: pose, shown: {} }]);
            if (what === "plugin") {
                run("Load from Blender.dsa", [{ claimed: link.claim(p.file), mailbox: mail.root }]);
            } else {
                run("Load from Blender.dsa");
            }
            return p.reply().ok ? p.reply().content[0].text.replace(/^.* on /, "") : p.reply().error.message;
        };
        node("Genesis 9", { cls: "DzFigure" });
        scene.selected = [node("Genesis 9 (2)", { cls: "DzFigure" })];
        assert.deepEqual([load("user"), load("plugin")], ["Genesis 9 (2)", "Genesis 9"]);
        // several at once (root plan item 143): each to the figure of its name, else to the selected one
        const several = ["Genesis 9", "Genesis 9 (2)", "Someone"].map((label) => {
            const p = mail.send(label.replace(/\W/g, ""));
            p.fill([{ type: "pose", name: "Walk", target_label: label, path: pose, shown: {} }]);
            return p;
        });
        run("Load from Blender.dsa");
        assert.equal(scene.button, "&Load All");
        assert.deepEqual(several.map((p) => p.reply().content[0].text.replace(/^.* on /, "")),
            ["Genesis 9", "Genesis 9 (2)", "Genesis 9 (2)"]);
        node("Genesis 9", { cls: "DzFigure" }); // two of that name: the selected one
        assert.equal(load("plugin"), "Genesis 9 (2)");
    },
    "a reply that cannot be written: what was loaded is told as loaded"() {
        const mail = mailbox();
        const undo = loads();
        try {
            const sent = mail.send("one");
            fs.writeFileSync(mail.root + "/replies", ""); // a file where the folder should be
            run("Load from Blender.dsa");
            const text = box();
            assert.equal(text[0], "Morph Smile on Genesis 9: /, value 1");
            assert.deepEqual(text.slice(-2), ["Warnings:",
                "Blender was not told the outcome: cannot create folder " + mail.root + "/replies"]);
            assert.equal(fs.existsSync(sent.file), false);
            assert.deepEqual(fs.readdirSync(mail.root + "/inbox/daz"), []);
        } finally {
            undo();
        }
    },
    "a request that cannot be read is answered with the reason"() {
        const mail = mailbox();
        const sent = mail.send("one");
        fs.writeFileSync(sent.file, "{}");
        const handled = link.loadNewestPending(mail.root);
        assert.equal(handled.result, null);
        assert.deepEqual([handled.reply.ok, handled.message], [false, sent.reply().error.message]);
        assert.match(handled.message, /^Daz Studio could not load it: .* is not a mailbox message$/);
    },
    // root plan item 118: the plugin takes what was sent while Daz Studio was closed before the user has opened a scene
    "a package for a figure that is not in the scene is kept for later"() {
        const mail = mailbox();
        const sent = mail.send("pose");
        const pose = folder("pose") + ".duf";
        fs.writeFileSync(pose, JSON.stringify({ scene: { animations: [] } }));
        sent.fill([{ type: "pose", name: "Walk", target_label: "Genesis 9", path: pose, shown: {} }]);
        const first = link.handleClaimed(mail.root, link.claim(sent.file));
        assert.equal(first.reply.ok, false);
        assert.match(first.message, /no figure in the scene matches Genesis 9/);
        const offer = link.offers(mail.root)[0];
        assert.ok(offer, "nothing is offered any more");
        assert.equal(offer.request.manifest, sent.manifest);
        scene.selected = [node("Genesis 9", { cls: "DzFigure" })]; // the scene is open now
        const second = link.loadOffered(mail.root, offer);
        assert.deepEqual([second.result.ok, second.result.poses.length], [true, 1]);
        assert.deepEqual(link.offers(mail.root), []);
        assert.equal(sent.reply().ok, true); // Blender, which still looks for the answer to its request, hears of it
        assert.deepEqual(fs.readdirSync(mail.root + "/unsent/daz"), []);
    },
    // rule M20: what Blender set aside because no Daz Studio listened
    "what waits for the user is offered with the rest, oldest first"() {
        const mail = mailbox();
        const undo = loads();
        try {
            const [old, middle, last, gone] = ["old", "middle", "last", "gone"].map((n) => mail.send(n));
            fs.mkdirSync(mail.root + "/unsent/daz", { recursive: true });
            [old, last, gone].forEach((s) => fs.renameSync(s.file, mail.root + "/unsent/daz/" + s.id + ".json"));
            fs.unlinkSync(gone.manifest); // its files are gone: not offered
            assert.equal(link.pending(mail.root, "daz", true).length, 1, "only the inbox's is a listener's");
            const waits = link.offers(mail.root);
            assert.deepEqual(waits.map((o) => o.request.id), [old.id, middle.id, last.id]);
            waits.forEach((o) => assert.equal(link.loadOffered(mail.root, o).reply.ok, true));
            assert.deepEqual(link.offers(mail.root), []);
            assert.deepEqual(fs.readdirSync(mail.root + "/unsent/daz"), [gone.id + ".json"]);
        } finally {
            undo();
        }
    },
    "a second whole package of one name leaves the files of the first"() {
        const groups = { sliderGroups: () => [], shapeGroups: () => [], sceneCameras: () => [], sceneLights: () => [],
            dforceItems: () => [], lastSent: () => null };
        const settings = new DzAppSettings("test" + (++made));
        settings.setStringValue("folderParent", folder("exports"));
        const texture = (name) => { fs.writeFileSync(DAZ_TEMP + "/" + name, name); return DAZ_TEMP + "/" + name; };
        const sent = ["one.png", "two.png"].map((name) => {
            const shirt = node("Shirt", { type: 1, texture: texture(name) });
            scene.selected = [shirt];
            const to = dialog.build(groups, settings).accept().folder;
            assert.ok(send([shirt], { folder: to }).ok);
            return to;
        });
        assert.ok(fs.existsSync(sent[0] + "/textures/one.png"), "the first figure's texture is gone");
        assert.ok(fs.existsSync(sent[1] + "/textures/two.png"));
        assert.deepEqual(sent.map((to) => to.replace(/^.*\//, "")), ["Shirt", "Shirt (2)"]);
        // an update of the pose has no files to lose: one folder, written over
        const pose = dialog.saved(groups, settings, true).folder;
        fs.mkdirSync(pose, { recursive: true });
        fs.writeFileSync(pose + "/manifest.json", "{}");
        assert.equal(dialog.saved(groups, settings, true).folder, pose);
        assert.match(dialog.saved(groups, settings, false).folder, /\/Shirt \(3\)$/);
    },
    "an update goes with what the figure was last sent with"() {
        const figure = person("Genesis 9");
        const whole = send([figure], { morphs: ["Fat (label)"], sliders: [POSES, FACE, "/Pose Controls/None"] });
        assert.deepEqual(whole.figures, [{ key: String(figure.elementID), label: "Genesis 9", sliders: [FACE, POSES], morphs: ["Fat"],
            activeMorphs: false }]);
        const rest = (options) => restOf(send([figure], Object.assign({ poseOnly: true }, options)));
        const right = rest({ morphs: ["Fat"], sliders: [POSES, FACE] });
        assert.equal(right, 106.5); // Chin and Tall are part of the shape
        assert.equal(rest({ asSent: true }), 112); // nothing noted: as the options say, everything baked in
        assert.equal(lastSends.of(figure), null);
        assert.equal(dbb.lastSent([figure]), null);

        const noted = (link, options, r) => {
            lastSends.remember(Object.assign({}, r || whole, { link: link }), options || {});
            return lastSends.of(figure);
        };
        for (const link of [undefined, { state: "cancelled" }, { state: "error" }, { state: "replied", reply: { ok: false } },
            { state: "not_listening" }]) {
            assert.equal(noted(link), null, JSON.stringify(link)); // Blender did not say that it has it
        }
        assert.equal(figure.o.items.length, 0);
        assert.deepEqual(noted(IMPORTED), { sliders: [FACE, POSES], morphs: ["Fat"], activeMorphs: false });
        assert.deepEqual(dbb.lastSent([figure]), { sliders: [FACE, POSES], morphs: ["Fat"], activeMorphs: false });
        assert.equal(rest({ asSent: true, activeMorphs: true, morphs: ["Tall"], sliders: [ARMS] }), right);
        assert.equal(rest({ activeMorphs: true, sliders: [POSES, FACE] }), 103); // a script that does not ask for it
        // a whole package for the figure in Blender takes them too
        const again = send([figure], { asSent: true });
        assert.deepEqual([again.figures, objectOf(again).morphs.filter((m) => m.kind === "shape").map((m) => m.name)],
            [whole.figures, ["Fat"]]);
        // the pose alone and the materials alone leave the rest shape in Blender as it was
        const other = send([figure], { sliders: [ARMS] });
        assert.deepEqual(noted(IMPORTED, { poseOnly: true }, other).sliders, [FACE, POSES]);
        assert.deepEqual(noted(IMPORTED, { updateMaterials: true }, other).sliders, [FACE, POSES]);
        // more pose controls join those it has
        const more = send([figure], { slidersOnly: true, sliders: [ARMS] });
        assert.deepEqual(noted(IMPORTED, { slidersOnly: true }, more), { sliders: [FACE, POSES, ARMS], morphs: ["Fat"],
            activeMorphs: false });
        assert.deepEqual(noted(IMPORTED, { updateFigure: true, updateMaterials: true }, other), { sliders: [ARMS], morphs: [],
            activeMorphs: false });
        // refused there: Blender has the one of before; taken without an answer: nobody knows
        assert.deepEqual(noted({ state: "replied", reply: { ok: false } }).sliders, [ARMS]);
        assert.equal(noted({ state: "withdrawn" }), null);
        for (const link of [undefined, { state: "cancelled" }, { state: "error" }]) { // written: the user may import it by hand
            assert.ok(noted(IMPORTED));
            assert.deepEqual(noted(link, { poseOnly: true }).sliders, [FACE, POSES]);
            assert.equal(noted(link), null, JSON.stringify(link));
        }
        assert.equal(noted(IMPORTED, { slidersOnly: true }, more), null); // more than what?
        // every morph in use was asked for: one dialed in since then is no part of the rest shape either
        const every = noted(IMPORTED, {}, send([figure], { activeMorphs: true, morphs: ["Raise"], sliders: [POSES, FACE] }));
        assert.deepEqual([every.morphs, every.activeMorphs], [["Raise"], true]);
        figure.getObject().getModifier(1).o.value = 0.25; // Raise
        assert.equal(rest({ asSent: true }), 103);
    },
    "a copy of a figure does not have its note, and one that cannot be read is said"() {
        const first = person("Genesis 9");
        const has = { sliders: [POSES], morphs: ["Fat"], activeMorphs: false };
        lastSends.remember(Object.assign(send([first], has), { link: IMPORTED }), {});
        const copy = person("Genesis 9 (2)");
        copy.o.items = first.o.items.map((item) => { // as Edit > Duplicate and a merged scene do
            const own = new DzSimpleElementData(item.name, true);
            for (const k of ["version", "id", "label", "sliders", "morphs", "active"]) {
                own.getSettings().setStringValue(k, item.getSettings().getStringValue(k, ""));
            }
            return own;
        });
        assert.deepEqual([lastSends.of(first), lastSends.of(copy), dbb.lastSent([first, copy])], [has, null, null]);
        first.getLabel = () => "Anna"; // renamed: nothing tells which of the two it is
        assert.deepEqual([lastSends.of(first), lastSends.of(copy)], [null, null]);
        scene.nodes = [first];
        assert.deepEqual(lastSends.of(first), has); // the only one: renamed or not
        scene.nodes = [first, copy];
        lastSends.remember(Object.assign(send([copy], { sliders: [ARMS] }), { link: IMPORTED }), {});
        assert.deepEqual([lastSends.of(first), lastSends.of(copy)], [has, { sliders: [ARMS], morphs: [], activeMorphs: false }]);
        assert.deepEqual(dbb.lastSent([first, copy]), { sliders: [POSES, ARMS], morphs: ["Fat"], activeMorphs: false });

        first.findDataItem("RopewaySent").getSettings().setStringValue("version", "2");
        assert.deepEqual([lastSends.of(first), dbb.lastSent([first])], [{ unreadable: true }, null]);
        const told = (options) => send([first], options).warnings.filter((w) => /noted by another version/.test(w));
        assert.equal(told({ poseOnly: true, asSent: true }).length, 1);
        assert.match(told({ poseOnly: true, asSent: true })[0], /^Anna: /);
        assert.deepEqual(told({ poseOnly: true }), []);
    },
    "a selected bone stands for its figure"() {
        const manifest = folder("bones") + ".json";
        const first = node("Genesis 9", { cls: "DzFigure" });
        const second = node("Genesis 9", { cls: "DzFigure" });
        const bone = Object.assign(node("Head", { cls: "DzBone" }), { getSkeleton: () => second });
        fs.writeFileSync(manifest, JSON.stringify({ format: "dazblender-exchange", format_version: dbb.FORMAT_VERSION,
            direction: "blender_to_daz", assets: [{ type: "displacement", name: "Skin", target_label: "Genesis 9",
                material: "Torso" }], cameras: [] }));
        // the figure it chose: the one whose surfaces it then looks through
        const looked = [];
        [first, second].forEach((n, i) => {
            const real = n.getObject;
            n.getObject = () => { looked.push(i); return real(); };
        });
        const why = (selected) => {
            scene.selected = [selected];
            looked.length = 0;
            return dbbIn.loadPackage({ manifest: manifest }).failures[0];
        };
        assert.equal(why(bone), "Skin: Genesis 9 has no material Torso: send the figure to Blender again");
        assert.deepEqual([...new Set(looked)], [1]);
        assert.equal(why(node("Prop")), "Skin: several figures match Genesis 9: select the one to use");
    },
    "an animated figure in a group that Blender does not have"() {
        const dir = folder("world");
        fs.mkdirSync(dir);
        const pose = folder("pose") + ".duf";
        fs.writeFileSync(pose, JSON.stringify({ scene: { animations: [] } }));
        const load = (x, more, still) => {
            const figure = node("Genesis 9", { cls: "DzFigure" });
            node("Row", { cls: "DzGroupNode", x: x, children: [figure] });
            scene.selected = [figure];
            fs.writeFileSync(dir + "/manifest.json", JSON.stringify({ format: "dazblender-exchange",
                format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", cameras: [],
                timeline: still ? null : { fps: 30, start_frame: 0, frame_count: 2, current_frame: 0 }, assets: [Object.assign({
                    type: "pose", name: "Walk", target_label: "Genesis 9", path: pose, shown: {} }, more)] }));
            const r = dbbIn.loadPackage({ manifest: dir + "/manifest.json" });
            assert.deepEqual([r.failures, r.poses.length], [[], 1]);
            return r.warnings.filter((w) => /is in Row, which Blender does not have/.test(w)).length;
        };
        assert.deepEqual([load(50, { in_world: true }), load(0, { in_world: true }), load(50, {})], [1, 0, 0]);
        assert.deepEqual([load(50, { in_world: true }, true), load(50, {}, true)], [1, 0]); // one pose too (item 132)
    },

    // root plan item 132
    "a morph sent again has the range and the value it has in Blender"() {
        const dir = folder("morph-again");
        fs.mkdirSync(dir);
        const file = dir + "/Dent.dsf";
        const ours = { uri: "/data/a/Morphs/DazBlenderBridge/Dent.dsf#Dent", group: "/Morphs/DazBlenderBridge" };
        const load = (figure, value, range, more) => {
            fs.writeFileSync(file, JSON.stringify({ asset_info: { id: "/data/a/Morphs/DazBlenderBridge/Dent.dsf" },
                modifier_library: [{ id: "Dent", group: "/Morphs/DazBlenderBridge", channel: { min: range[0], max: range[1] },
                    morph: { vertex_count: 4, deltas: { values: [[1, 0, 2, 0]] } } }] }));
            fs.writeFileSync(dir + "/manifest.json", JSON.stringify({ format: "dazblender-exchange", cameras: [],
                format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", assets: [{ type: "morph", name: "Dent",
                    target_label: "Genesis 9", path: file, value: value, content_dir: dir }].concat(more || []) }));
            scene.selected = [figure];
            return dbbIn.loadOrPutBack({ manifest: dir + "/manifest.json" });
        };
        const figure = (o) => {
            start();
            const dent = morph("Dent", 1, Object.assign({}, ours, o));
            return [node("Genesis 9", { cls: "DzFigure", modifiers: [dent] }), dent];
        };
        let [fig, dent] = figure({ value: 1 });
        let r = load(fig, 1.5, [0, 2]);
        assert.deepEqual([r.ok, r.morphs[0].value, dent.o.range, dent.getDeltas().list, r.warnings],
            [true, 1.5, [0, 2], [[1, 0, 2, 0]], []]);
        // wherever Daz stands: a key it made of an earlier value holds the new one; the user's own animation is left
        [fig, dent] = figure({ value: 1, keys: { 0: 1 } });
        scene.time = 5 * STEP;
        load(fig, 0.5, [0, 1]);
        assert.deepEqual([dent.o.keys, dent.o.value], [{ 0: 0.5 }, 0.5]);
        [fig, dent] = figure({ value: 1, keys: { 0: 0, 320: 1 } });
        scene.time = 320;
        load(fig, 0.5, [0, 1]);
        assert.deepEqual(dent.o.keys, { 0: 0, 320: 0.5 });
        // what it does not show is said
        [fig, dent] = figure({ value: 1 });
        r = load(fig, 1.5, [0, 1]);
        assert.deepEqual([r.ok, r.warnings], [true, ["Dent: it shows 1.0000 instead of 1.5000 (outside its limits 0 to 1; "
            + "turn limits off to reach it)"]]);
        // a load that fails puts the range back too
        [fig, dent] = figure({ value: 1 });
        r = load(fig, 1.5, [0, 2], [{ type: "displacement", name: "Skin", target_label: "Genesis 9", material: "Torso" }]);
        assert.deepEqual([r.ok, r.put_back.problems, dent.o.range, dent.getDeltas().list], [false, [], [0, 1], [[0, 0, 1, 0]]]);
    },
    // root plan item 133
    "a morph is the one just sent, also when an older file of it lies in another content directory"() {
        const libraries = [folder("library-a"), folder("library-b")], rel = "/data/a/Morphs/DazBlenderBridge/Dent.dsf";
        const write = (dir, lift, max) => {
            fs.mkdirSync(path.dirname(dir + rel), { recursive: true });
            fs.writeFileSync(dir + rel, JSON.stringify({ asset_info: { id: rel }, modifier_library: [{ id: "Dent",
                group: "/Morphs/DazBlenderBridge", channel: { min: 0, max: max },
                morph: { vertex_count: 4, deltas: { values: [[1, 0, lift, 0]] } } }] }));
        };
        const older = [libraries[0] + rel, "Dent: Daz Studio finds an older file of it first, " + libraries[0] + rel + ", and will "
            + "load that one with the figure next time; delete it if you do not need it"];
        const send = (to, there) => {
            start();
            scene.libraries = libraries;
            write(libraries[0], 1, 1);
            write(libraries[1], 1, 1);
            write(to, 2, 3);
            const fig = node("Genesis 9", { cls: "DzFigure" });
            const load = () => { // as Daz does: the file of the first content directory
                const lib = JSON.parse(fs.readFileSync(older[0])).modifier_library[0];
                const m = morph("Dent", 1, { uri: rel + "#Dent", group: lib.group, range: [0, lib.channel.max] });
                m.getDeltas().list = lib.morph.deltas.values;
                fig.o.modifiers.push(m);
            };
            if (there) { load(); }
            scene.opens = load;
            const dir = folder("sent");
            fs.mkdirSync(dir, { recursive: true });
            fs.writeFileSync(dir + "/manifest.json", JSON.stringify({ format: "dazblender-exchange", cameras: [],
                format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", assets: [{ type: "morph", name: "Dent",
                    target_label: "Genesis 9", path: to + rel, value: 2.5, content_dir: to }] }));
            scene.selected = [fig];
            const r = dbbIn.loadPackage({ manifest: dir + "/manifest.json" });
            const m = fig.o.modifiers[0];
            assert.deepEqual([r.failures, fig.o.modifiers.length], [[], 1]);
            return [m.getDeltas().list, m.o.range, m.o.value, r.warnings];
        };
        const sent = [[[1, 0, 2, 0]], [0, 3], 2.5];
        assert.deepEqual(send(libraries[1]), sent.concat([[older[1]]]));
        assert.deepEqual(send(libraries[1], true), sent.concat([[older[1]]]));
        assert.deepEqual(send(libraries[0]), sent.concat([[]]));
        assert.deepEqual(send(libraries[0], true), sent.concat([[]]));
    },
    "a camera of Blender's is found by who it is, one of Daz Studio's by its name"() {
        const dir = folder("cameras");
        fs.mkdirSync(dir);
        const load = (...recs) => {
            fs.writeFileSync(dir + "/manifest.json", JSON.stringify({ format: "dazblender-exchange", assets: [],
                format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", cameras: recs }));
            const r = dbbIn.loadPackage({ manifest: dir + "/manifest.json" });
            assert.deepEqual(r.failures, []);
            return r.cameras.map((c) => [c.name, c.created]);
        };
        const rec = (name, owner) => Object.assign({ id: name, name: name, label: name, world_matrix: [[1, 0, 0, 0], [0, 1, 0, 0],
            [0, 0, 1, 0]], perspective: true, focal_length: 65, frame_width: 36, lens_shift: [0, 0], depth_of_field: false,
        focal_distance: 200, f_stop: 22, aperture_blades: 0, aperture_rotation: 0, render_size: [10, 10], active: false,
        parent: null }, owner ? { owner: owner } : {});
        const make = () => {
            const n = camera("made");
            scene.nodes.pop(); // addNode puts it there
            const named = { name: "", label: "" };
            Object.assign(n, { setName: (v) => { named.name = v; }, setLabel: (v) => { named.label = v; },
                getName: () => named.name, getLabel: () => named.label });
            cameraChannels(n);
            return n;
        };
        const theirs = cameraChannels(camera("Camera"));
        globalThis.DzBasicCamera = function () { return make(); };
        globalThis.DzQuat = class {};
        Scene.addNode = (n) => { scene.nodes.push(n); };
        const cams = () => scene.nodes.map((n) => [n.getName(), n.getLabel()]);
        try {
            assert.deepEqual(load(rec("Camera")), [["Camera", false]]); // from Daz: that one
            assert.deepEqual(load(rec("Camera", "aa"), rec("Camera", "bb")), [["Camera_2", true], ["Camera_3", true]]);
            assert.deepEqual(cams(), [["Camera", "Camera"], ["Camera_2", "Camera (2)"], ["Camera_3", "Camera (3)"]]);
            assert.deepEqual(load(rec("Renamed", "bb"), rec("Camera", "aa")), [["Camera_3", false], ["Camera_2", false]]);
            assert.equal(theirs, scene.nodes[0]);
        } finally {
            delete Scene.addNode;
        }
    },
    "a failed load warns about nothing that was put back"() {
        const dir = folder("failed");
        fs.mkdirSync(dir);
        const figure = node("Genesis 9", { cls: "DzFigure" });
        scene.selected = [figure];
        fs.writeFileSync(dir + "/manifest.json", JSON.stringify({ format: "dazblender-exchange",
            format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", assets: [], content_dirs: [],
            timeline: { fps: 23.976, start_frame: 0, frame_count: 2, current_frame: 0 },
            cameras: [{ name: "Cam", label: "Cam", animation: {} }] }));
        globalThis.DzBasicCamera = function () { throw new Error("no camera"); };
        const direct = dbbIn.loadPackage({ manifest: dir + "/manifest.json" });
        assert.ok(direct.warnings.some((w) => /frame rate is 4800/.test(w))); // the load itself does warn
        const r = dbbIn.loadOrPutBack({ manifest: dir + "/manifest.json" });
        assert.deepEqual([r.ok, r.failures.length, r.warnings], [false, 1, []]);
    },
    "clothing that was saved in part is named"() {
        const lib = folder("library");
        fs.mkdirSync(lib);
        const file = folder("skirt") + ".dsf";
        fs.writeFileSync(file, JSON.stringify({ asset_info: { contributor: { author: "Me" } } }));
        const manifest = folder("clothing") + ".json";
        fs.writeFileSync(manifest, JSON.stringify({ format: "dazblender-exchange", format_version: dbb.FORMAT_VERSION,
            direction: "blender_to_daz", assets: [{ type: "clothing", name: "Skirt", target_label: "Genesis 9", path: file,
                projection: "figure", face_groups: "figure", content_dir: lib, saved_path: lib + "/People/Skirt.duf" }], cameras: [] }));
        const figure = node("Genesis 9", { cls: "DzFigure" });
        // fitted with the pose sliders at 0, else a slider that raises an arm spoils the fit (root plan item 105)
        const slider = (name, path) => Object.assign(property("DzNumericProperty", name, 0.5), { getPath: () => path });
        const sliders = [slider("ArmsUp", "/Pose Controls/Arms"), slider("Heavy", "/Actor/Full Body")];
        const values = () => sliders.map((p) => p.getValue()).join(" ");
        Object.assign(figure, { getNumProperties: () => 2, getProperty: (i) => sliders[i] });
        let fitted = null;
        scene.selected = [figure];
        const app = globalThis.App;
        const wrote = { data: true };
        let fits = true;
        globalThis.App = Object.assign({}, app, { getContentMgr: () => Object.assign(app.getContentMgr(), {
            openFile: () => { node("Skirt"); return true; } }) });
        globalThis.DzTransferUtility = class {
            constructor() { // its settings: any setter
                return new Proxy(this, { get: (t, k) => k === "doTransfer" ? () => { fitted = values(); return fits; } : k === "getTargetOutputFigure"
                    ? () => Object.assign(node("Skirt", { cls: "DzFigure", follow: figure }), { getPresentation: () => null })
                    : () => {} });
            }
        };
        globalThis.DzFileIOSettings = class { setStringValue() {} };
        globalThis.DzNodeSupportAssetFilter = class {
            setNode() {} getDefaultOptions() {}
            doSave() {
                if (wrote.data) { fs.mkdirSync(lib + "/data/Me/Clothing/Skirt", { recursive: true }); }
                return { valueOf: () => 7 };
            }
        };
        try {
            const load = () => dbbIn.failureText(dbbIn.loadOrPutBack({ manifest: manifest }));
            assert.equal(load(), "Daz Studio could not load the package: Skirt: Daz could not save " + lib + "/People/Skirt.duf "
                + "(error 7). The scene was put back. The clothing files it saved stay: " + lib + "/data/Me/Clothing/Skirt.");
            assert.deepEqual([fitted, values()], ["0 0.5", "0.5 0.5"]);
            wrote.data = false; // it wrote nothing: what is there is from before
            assert.equal(load(), "Daz Studio could not load the package: Skirt: Daz could not save " + lib + "/People/Skirt.duf "
                + "(error 7). The scene was put back.");
            fits = false;
            scene.nodes = [figure];

            assert.equal(load(), "Daz Studio could not load the package: Skirt: the Transfer Utility did not fit Skirt to "
                + "Genesis 9: send it as a prop, then fit it with Edit > Object > Transfer Utility. The scene was put back.");
        } finally {
            globalThis.App = app;
        }
    },

    // root plan item 131
    "a garment sent again takes the older one's place"() {
        const lib = folder("library");
        fs.mkdirSync(lib);
        const file = folder("skirt") + ".duf";
        fs.writeFileSync(file, JSON.stringify({ asset_info: { contributor: { author: "Me" } } }));
        const manifest = folder("clothing") + ".json";
        const write = (dir, saved) => fs.writeFileSync(manifest, JSON.stringify({ format: "dazblender-exchange",
            format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", assets: [{ type: "clothing", name: "Skirt",
                target_label: "Genesis 9", path: file, projection: "figure", face_groups: "figure", content_dir: dir,
                saved_path: saved ? dir + "/People/Skirt_2.duf" : null }], cameras: [] }));
        const figure = node("Genesis 9", { cls: "DzFigure" }), other = node("Genesis 9 (2)", { cls: "DzFigure" });
        const worn = (name, label, uri, on) => {
            const n = node(name, { cls: "DzFigure", follow: on || figure, bones: uri === of_ours ? grown() : [] });
            let shown = label;
            n.getObject().getCurrentShape().getGeometry().assetUri = uri;
            return Object.assign(n, { getLabel: () => shown, setLabel: (l) => { shown = l; }, getPresentation: () => null,
                came: ++nextId });
        };
        const of_ours = "/data/Me/Clothing/Skirt_2/Skirt_2.dsf#Skirt-geometry";
        const app = globalThis.App, removeNode = Scene.removeNode;
        const removed = [], copies = [];
        let merges = true, grown = () => [];
        Scene.removeNode = (n) => {
            removed.push([n.came, scene.locked > 0]);
            scene.nodes = scene.nodes.filter((o) => o !== n);
            return true;
        };
        globalThis.App = Object.assign({}, app, { getContentMgr: () => Object.assign(app.getContentMgr(), {
            openFile: (path) => {
                if (path !== lib + "/People/Skirt_2.duf") {
                    // never the package's own file, which Daz Studio knows once it was loaded; the copy goes afterwards
                    assert.ok(path !== file && path.indexOf(file.slice(0, -4) + "-") === 0 && fs.existsSync(path), path);
                    copies.push(path);
                    node("Skirt");
                } else if (merges) {
                    assert.deepEqual([path, scene.locked], [lib + "/People/Skirt_2.duf", 0]); // recorded
                    worn("Skirt", "Skirt (3)", of_ours);
                }
                return true;
            } }) });
        globalThis.DzTransferUtility = class {
            constructor() {
                return new Proxy(this, { get: (t, k) => k === "doTransfer" ? () => {
                    assert.equal(scene.locked, 1);
                    scene.nodes = scene.nodes.filter((n) => n.className() !== "DzNode" || n.getLabel() !== "Skirt"); // the prop
                    return true;
                } : k === "getTargetOutputFigure" ? () => worn("Skirt", "Skirt (2)", "#Skirt-geometry") : () => {} });
            }
        };
        const options = {};
        globalThis.DzFileIOSettings = class { setStringValue(k, v) { options[k] = v; } };
        globalThis.DzNodeSupportAssetFilter = class {
            setNode() {} getDefaultOptions() {}
            doSave(s, to) {
                fs.writeFileSync(to, "{}");
                const dir = lib + "/data/Me/Clothing/" + options.ItemName;
                fs.mkdirSync(dir, { recursive: true });
                fs.writeFileSync(dir + "/Skirt.dsf", "{}");
                return { valueOf: () => 0 };
            }
        };
        const clothes = () => scene.nodes.filter((n) => n.getFollowTarget && n.getFollowTarget() === figure).map((n) => n.getLabel());
        const load = (selected) => {
            scene.selected = [selected || figure];
            const r = dbbIn.loadOrPutBack({ manifest: manifest });
            assert.equal(r.ok, true, JSON.stringify(r.failures));
            return [r.clothing[0].label, r.clothing[0].replaced, clothes()];
        };
        try {
            write(lib, true);
            const others = [worn("Skirt", "Mine", "/data/Someone/Skirt.dsf#Skirt-geometry"), // the user's own of that name
                worn("Hat", "Hat", "/data/Me/Clothing/Hat/Hat.dsf#Hat-geometry"), worn("Skirt", "Hers", of_ours, other)];
            assert.deepEqual(load(), ["Skirt", false, ["Mine", "Hat", "Skirt"]]);
            assert.deepEqual([options.ItemName, options.VendorName], ["Skirt_2", "Me"]); // the name Blender saw free
            const first = scene.nodes[scene.nodes.length - 1];
            first.setLabel("The red one"); // the user's name for it stays
            removed.length = 0;
            assert.deepEqual(load(first), ["The red one", true, ["Mine", "Hat", "The red one"]]);
            // Daz Studio would show the mesh it read from that file before (root plan item 147)
            assert.equal(options.ItemName, "Skirt_2/2");
            // what the fit made goes unrecorded, the older one recorded: undo brings it back
            assert.deepEqual([removed.length, removed[0][1], removed[1]], [2, true, [first.came, false]]);
            assert.ok(others.every((n) => scene.nodes.indexOf(n) >= 0));
            // what hangs on it goes onto the new one's bones first, and what points at it points at the new one (root plan
            // item 143): the thigh stands where the older one's does, the spine 15 cm on, there is no third one
            const bone = (name, x) => node(name, { cls: "DzBone", x: x });
            const older = scene.nodes[scene.nodes.length - 1];
            older.o.bones.push(bone("l_thigh", 10), bone("spine", 10), bone("Ribbon", 10));
            grown = () => [bone("l_thigh", 10), bone("spine", 25)];
            const hang = (label, parent, own, locked) => {
                const n = node(label);
                n.stands = () => own + (n.o.parent ? n.o.parent.o.x : 0);
                n.own = () => own;
                n.keep = (x) => { own = locked ? own : x; }; // a locked channel does not take the value
                n.o.parent = parent;
                parent.o.children.push(n);
                return Object.assign(n, { getWSTransform: () => Object.assign({}, IDENTITY, { m14: n.stands() }) });
            };
            const [thigh, spine, ribbon] = older.o.bones;
            const pin = hang("Pin", thigh, 3, true), brooch = hang("Brooch", spine, 5), stuck = hang("Stuck", spine, 5, true),
                bell = hang("Bell", ribbon, 2), charm = hang("Charm", older, 7);
            const points = (value, keys) => {
                const prop = kind("DzNodeProperty", { getNumKeys: () => keys.length, getKeyValue: (i) => keys[i],
                    setKeyValue: (i, n) => { keys[i] = n; }, getValue: () => value, setValue: (n) => { value = n; } });
                const n = node("Pointer");
                return Object.assign(n, { getNumProperties: () => 1, getProperty: () => prop, sees: () => keys.concat(value || []) });
            };
            const instance = points(older, []), aims = points(null, [thigh, figure]), idle = points(figure, []);
            scene.selected = [figure];
            const r = dbbIn.loadOrPutBack({ manifest: manifest });
            grown = () => [];
            assert.deepEqual(r.failures, []);
            const item = scene.nodes.filter((n) => n.o.bones.some((b) => b.o.x === 25))[0];
            const on = (n) => [n.o.parent === item ? "item" : n.o.parent.getName(), n.o.parent.o.x, n.stands()];
            assert.deepEqual([pin, brooch, stuck, bell, charm].map(on), [["l_thigh", 10, 13], ["spine", 25, 15], ["spine", 25, 30],
                ["item", 0, 12], ["item", 0, 7]]);
            assert.deepEqual([pin.own(), brooch.own()], [3, -10]);
            assert.deepEqual([instance.sees(), aims.sees(), idle.sees()], [[item], [item.o.bones[0], figure], [figure]]);
            assert.deepEqual(r.warnings, [
                "Stuck, which hung on the older The red one, is 15.00 cm from where it was (locked or limited channels?)",
                "Bell hung on Ribbon of the older The red one, which the new one does not have: it hangs on the garment itself now"]);
            // not saved: what the fit made stays, noted as ours, and the next one takes its place
            write(lib, false);
            removed.length = 0;
            assert.deepEqual([load(), load()], [["The red one", true, ["Mine", "Hat", "The red one"]],
                ["The red one", true, ["Mine", "Hat", "The red one"]]]);
            assert.deepEqual(removed.map((r) => r[1]), [false, false]);
            // saved where Daz Studio does not find the files, or not merged: the same
            write(TMP + "/unmapped", true);
            assert.deepEqual(load(), ["The red one", true, ["Mine", "Hat", "The red one"]]);
            write(lib, true);
            merges = false;
            assert.deepEqual(load(), ["The red one", true, ["Mine", "Hat", "The red one"]]);
            assert.deepEqual([copies.length, copies.filter((p) => fs.existsSync(p))], [7, []]);
        } finally {
            globalThis.App = app;
            Scene.removeNode = removeNode;
        }
    },

    // plan item 101: the props of a package, each of its files once, told from what the scene had
    "props, one of the same name in the scene"() {
        const at = folder("props");
        fs.mkdirSync(at);
        const files = ["Crate", "Stool", "Gone"].map((n) => at + "/" + n + ".duf");
        files.slice(0, 2).forEach((f) => fs.writeFileSync(f, "{}"));
        const prop = (name, label, path, more) => Object.assign({ type: "prop", name: name, target_label: label, path: path },
            more);
        const manifest = at + "/manifest.json";
        const write = (assets) => fs.writeFileSync(manifest, JSON.stringify({ format: "dazblender-exchange",
            format_version: dbb.FORMAT_VERSION, direction: "blender_to_daz", assets: assets, cameras: [] }));
        const opened = [], added = [];
        const app = globalThis.App;
        const removeNode = Scene.removeNode;
        const come = (label) => { const n = node(label); added.push(n); return n; };
        Scene.removeNode = (n) => { // with everything parented to it
            scene.nodes = scene.nodes.filter((o) => o !== n && !n.getNodeChildren(true).includes(o));
            return true;
        };
        globalThis.App = Object.assign({}, app, { getContentMgr: () => Object.assign(app.getContentMgr(), {
            openFile: (path, merge) => {
                opened.push([path, merge]);
                if (/Crate/.test(path)) { // Daz gives the second one another label
                    const crate = Object.assign(come("Crate (2)"), { getName: () => "Crate" });
                    crate.o.children.push(come("Lid 1"));
                    crate.o.children[0].o.parent = crate;
                } else {
                    come("Stool");
                }
                return true;
            } }) });
        try {
            const there = node("Crate");
            const all = [prop("Crate", "Crate", files[0]), prop("Lid_1", "Lid 1", files[0]),
                prop("Stool", "Stool", files[1], { content_dir: TMP + "/unmapped", saved_path: TMP + "/unmapped/Stool.duf" })];
            write(all);
            const r = dbbIn.loadOrPutBack({ manifest: manifest });
            assert.equal(r.ok, true, JSON.stringify(r));
            assert.deepEqual(opened, [[files[0], true], [files[1], true]]); // merged, each file once
            const row = (name, label, parent, saved) => ({ name: name, label: label, vertices: 4, surfaces: 1, parent: parent,
                saved: saved, replaced: false, stays: false });
            assert.deepEqual(dbbIn.contents({ assets: all.concat([{ type: "morph", name: "Smile" }, { type: "shape", name: "Tall" },
                { type: "pose", name: "Walk" }, { type: "clothing", name: "Shirt" }]), cameras: [{ label: "Camera 1" }] }), [
                "A prop: Crate (the scene has one of this name: this will be another)", "A prop: Lid 1 (the scene has one of this "
                    + "name: this will be another)", "A prop: Stool (the scene has one of this name: this will be another)",
                "A morph: Smile", "A body shape: Tall", "A pose: Walk", "Clothing: Shirt", "A camera: Camera 1"]);
            assert.deepEqual(dbbIn.contents({ assets: [prop("New", "New", files[0])] }), ["A prop: New"]);
            const map = { type: "displacement", name: "Skin_1" };
            assert.deepEqual(dbbIn.contents({ assets: [map, { type: "pose", name: "Walk" }, map], cameras: [] }),
                ["A pose: Walk", "Detail maps: 2"]);
            assert.deepEqual(r.props, [row("Crate", "Crate (2)", null, null), row("Lid_1", "Lid 1", "Crate (2)", null),
                row("Stool", "Stool", null, TMP + "/unmapped/Stool.duf")]);
            assert.deepEqual(r.warnings, [TMP + "/unmapped is not a Daz content directory, so Daz does not list the props "
                + "saved there; add it in Edit > Preferences > Content > Content Directory Manager",
            "Crate: there was one of this name in the scene already; it stays as it is, and the one that came is another, "
                + "Crate (2)"]);
            // one that fails takes those that came with it
            write(all.concat([prop("Gone", "Gone", files[2])]));
            const failed = dbbIn.loadOrPutBack({ manifest: manifest });
            assert.equal(dbbIn.failureText(failed), "Daz Studio could not load the package: Gone: the prop file " + files[2]
                + " is missing: send it from Blender again. The scene was put back.");
            assert.ok(added.length === 6 && scene.nodes.length === 4
                && scene.nodes.every((n) => n === there || added.indexOf(n) < 3)); // the first load's stay
            // a prop of the package that is not in its file
            write([prop("Other", "Other", files[1])]);
            assert.equal(dbbIn.failureText(dbbIn.loadOrPutBack({ manifest: manifest })), "Daz Studio could not load the "
                + "package: Other: Daz did not load Other from " + files[1] + ". The scene was put back.");
        } finally {
            globalThis.App = app;
            Scene.removeNode = removeNode;
        }
    },

    // root plan item 149
    "a prop sent again takes the older one's place"() {
        const dir = folder("props-again");
        fs.mkdirSync(dir);
        const manifest = dir + "/manifest.json";
        const app = globalThis.App, removeNode = Scene.removeNode;
        // a thing that stands on a line: `x` from what it hangs on; its ten channels as measured in Daz Studio
        // (tests/daz/props_again.dsa): copyFrom() takes keys and limits along, not the lock
        const channel = (name, value) => {
            const c = kind("DzFloatProperty", { v: value, keys: [], locked: false, limits: [-10000, 10000], getName: () => name,
                getValue: () => c.v, getRawValue: () => c.v, isLocked: () => c.locked, lock: (on) => { c.locked = on; },
                setValue: (v) => { c.v = c.locked ? c.v : v; }, getNumKeys: () => c.keys.length, getKeyTime: (i) => i,
                copyFrom: (o) => { Object.assign(c, { v: o.v, keys: o.keys.slice(), limits: o.limits }); } });
            c.getValue = (t) => t === undefined ? c.v : c.keys[t];
            return c;
        };
        const thing = (label, name, x, parent, options) => {
            const n = node(label, options);
            const ways = {};
            [["Rot", 0], ["Pos", 0], ["Scale", 1]].forEach(([w, rest]) => ["X", "Y", "Z"].forEach((a) => {
                ways["get" + a + w + "Control"] = channel(a + w, rest);
            }));
            ways.getScaleControl = channel("Scale", 1);
            Object.keys(ways).forEach((k) => { n[k] = () => ways[k]; });
            const own = ways.getXPosControl;
            own.v = x;
            let shown = label;
            Object.assign(n, { getName: () => name, getLabel: () => shown, setLabel: (l) => { shown = l; }, own: own,
                stands: () => own.v + (n.o.parent ? n.o.parent.stands() : 0), keep: (v) => own.setValue(v),
                getWSTransform: () => Object.assign({}, IDENTITY, { m14: n.stands() }) });
            Object.defineProperty(n.o, "x", { get: () => n.stands() });
            n.o.parent = parent;
            if (parent) {
                parent.o.children.push(n);
            }
            return n;
        };
        // each file: [[name, x in its parent, index of the parent or null]], what Blender sends now
        const files = {};
        Scene.removeNode = (n) => {
            assert.ok(scene.nodes.includes(n), n.getLabel() + " was removed before");
            const gone = [n].concat(n.getNodeChildren(true));
            scene.nodes = scene.nodes.filter((o) => !gone.includes(o));
            if (n.o.parent) { n.o.parent.o.children = n.o.parent.o.children.filter((o) => o !== n); }
            return true;
        };
        globalThis.App = Object.assign({}, app, { getContentMgr: () => Object.assign(app.getContentMgr(), {
            openFile: (path) => {
                const came = [];
                files[path].forEach(([name, x, up]) => {
                    const taken = scene.nodes.some((n) => n.getLabel() === name);
                    came.push(thing(taken ? name + " (2)" : name, name, x, up === null ? null : came[up]));
                });
                return true;
            } }) });
        // one load: `trees` as in `files`, `more` changes the assets; what the scene holds after it
        const send = (trees, more) => {
            const assets = [];
            trees.forEach((tree) => {
                const path = dir + "/" + (++made) + ".duf";
                fs.writeFileSync(path, "{}");
                files[path] = tree;
                tree.forEach(([name]) => assets.push(Object.assign({ type: "prop", name: name, target_label: name, path: path,
                    owner: "id-" + name }, more && more[name])));
            });
            fs.writeFileSync(manifest, JSON.stringify({ format: "dazblender-exchange", format_version: dbb.FORMAT_VERSION,
                direction: "blender_to_daz", assets: assets, cameras: [] }));
            const says = dbbIn.contents({ assets: assets });
            const r = dbbIn.loadOrPutBack({ manifest: manifest });
            assert.deepEqual(r.failures, []);
            return Object.assign(r, { says: says, summary: r.props.map((p) => [p.label, p.parent, p.replaced, p.stays]) });
        };
        const named = (label) => {
            const all = scene.nodes.filter((n) => n.getLabel() === label);
            assert.equal(all.length, 1, label + ": " + all.length);
            return all[0];
        };
        const at = (label) => { const n = named(label); return [n.stands(), n.o.parent ? n.o.parent.getLabel() : null]; };
        const fresh = () => { scene.nodes = []; };
        const crate = (x, lid) => [["Crate", x, null], ["Lid", lid === undefined ? 5 : lid, 0]];
        try {
            // left alone in Daz Studio: where Blender has it now, each once
            let r = send([crate(10)]);
            assert.deepEqual([r.summary, r.warnings], [[["Crate", null, false, false], ["Lid", "Crate", false, false]], []]);
            const olds = scene.nodes.slice();
            r = send([crate(30, 7)]);
            assert.deepEqual(r.says, ["A prop: Crate (in place of the one in the scene)", "A prop: Lid (in place of the one in the "
                + "scene)"]);
            assert.deepEqual([r.summary, r.warnings], [[["Crate", null, true, false], ["Lid", "Crate", true, false]], []]);
            assert.deepEqual([at("Crate"), at("Lid"), scene.nodes.length], [[30, null], [37, "Crate"], 2]);
            assert.ok(olds.every((n) => !scene.nodes.includes(n)));
            // moved in Daz Studio: there it stays, with its keys, limits and lock, and the next time too; its lid is Blender's
            const c = named("Crate").own;
            Object.assign(c, { v: 100, keys: [100, 120], limits: [90, 130], locked: true });
            for (let again = 0; again < 2; again++) {
                r = send([crate(40, 9)]);
                assert.deepEqual(r.summary, [["Crate", null, true, true], ["Lid", "Crate", true, false]]);
                assert.deepEqual([at("Crate"), at("Lid"), scene.nodes.length], [[100, null], [109, "Crate"], 2]);
                const is = named("Crate").own;
                assert.deepEqual([is.keys, is.limits, is.locked], [[100, 120], [90, 130], true]);
            }
            // the lid moved as well: from its crate, which has moved in Blender
            fresh();
            send([crate(10)]);
            named("Lid").own.v = 6;
            send([crate(20)]);
            assert.deepEqual([at("Crate"), at("Lid")], [[20, null], [26, "Crate"]]);
            // in a hand: it goes on hanging there, at Blender's place while it only was hung there, else where it is in the hand
            fresh();
            send([crate(10)]);
            const hand = thing("Hand", "hand", 100, null);
            hand.addNodeChild(named("Crate"), true);
            send([crate(12)]);
            assert.deepEqual([at("Crate"), at("Lid"), named("Crate").own.v], [[12, "Hand"], [17, "Crate"], -88]);
            hand.own.v = 200;
            r = send([crate(14)]);
            assert.deepEqual([at("Crate"), r.summary[0]], [[112, "Hand"], ["Crate", "Hand", true, true]]);
            // the lid in the hand, its crate not
            fresh();
            send([crate(10)]);
            const lid = named("Lid"), palm = thing("Palm", "palm", 50, null);
            lid.o.parent.removeNodeChild(lid, true);
            palm.addNodeChild(lid, true);
            send([crate(20)]);
            assert.deepEqual([at("Crate"), at("Lid")], [[20, null], [25, "Palm"]]);
            send([crate(30)]);
            assert.deepEqual(at("Lid"), [35, "Palm"]);
            // what hangs on it goes along, an instance of it shows the new one
            fresh();
            send([crate(10)]);
            const lamp = thing("Lamp", "lamp", 3, named("Lid"));
            let target = named("Crate");
            const points = kind("DzNodeProperty", { getNumKeys: () => 0, getValue: () => target, setValue: (n) => { target = n; } });
            const ghost = node("Ghost");
            Object.assign(ghost, { getNumProperties: () => 1, getProperty: () => points });
            send([crate(20)]);
            assert.deepEqual([at("Lamp"), scene.nodes.length], [[28, "Lid"], 4]);
            assert.ok(named("Lamp") === lamp && target === named("Crate"));
            // only the lid, and only the crate: each takes the other as it is
            send([[["Lid", 90, null]]]);
            assert.deepEqual([at("Lid"), at("Crate"), at("Lamp"), scene.nodes.length], [[90, "Crate"], [20, null], [93, "Lid"], 4]);
            send([[["Crate", 21, null]]]);
            assert.deepEqual([at("Lid"), at("Crate"), scene.nodes.length], [[91, "Crate"], [21, null], 4]);
            // the crate was moved in Daz Studio, the lid went with it
            named("Crate").own.v = 500;
            r = send([[["Lid", 90, null]]]);
            assert.deepEqual([at("Lid"), r.summary], [[570, "Crate"], [["Lid", "Crate", true, true]]]);
            // taken off the crate in Blender: two files now
            fresh();
            send([crate(10)]);
            send([[["Crate", 10, null]], [["Lid", 60, null]]]);
            assert.deepEqual([at("Lid"), at("Crate"), scene.nodes.length], [[60, null], [10, null], 2]);
            // turned round in Blender while the lid was moved in Daz Studio: nothing hangs from itself
            fresh();
            send([crate(10)]);
            named("Lid").own.v = 6;
            send([[["Lid", 15, null], ["Crate", -5, 0]]]);
            assert.deepEqual([at("Lid"), at("Crate"), scene.nodes.length], [[15, null], [10, "Lid"], 2]);
            // copied in Daz Studio: nothing is replaced, and it is said; with one left, that one is
            fresh();
            send([[["Crate", 10, null]]]);
            const copy = thing("Crate copy", "Crate", 70, null);
            copy.addDataItem(named("Crate").findDataItem("RopewayProp"));
            r = send([[["Crate", 20, null]]]);
            assert.deepEqual([r.summary, r.warnings, at("Crate")], [[["Crate (2)", null, false, false]], ["Crate: the scene has 2 of it, "
                + "copied in Daz Studio; they stay as they are, and the one that came is another, Crate (2)"], [10, null]]);
            Scene.removeNode(named("Crate"));
            Scene.removeNode(named("Crate (2)"));
            r = send([[["Crate", 30, null]]]);
            assert.deepEqual([r.summary, at("Crate copy"), scene.nodes.length], [[["Crate copy", null, true, true]], [70, null], 1]);
            // the name: the user's stays; else a new one in Blender counts; "(2)" stays too
            const rename = { Crate: { owner: "id-Crate", target_label: "Box" } };
            r = send([[["Crate", 30, null]]], rename);
            assert.deepEqual(r.summary.map((s) => s[0]), ["Crate copy"]);
            fresh();
            thing("Crate", "Other", 0, null);
            assert.equal(send([[["Crate", 1, null]]]).summary[0][0], "Crate (2)"); // a stranger's label: another one, said
            r = send([[["Crate", 2, null]]]);
            assert.deepEqual([r.summary, r.warnings, scene.nodes.length], [[["Crate (2)", null, true, false]], [], 2]);
            named("Crate (2)").setLabel("My crate");
            assert.equal(send([[["Crate", 2, null]]]).summary[0][0], "My crate");
            assert.equal(send([[["Crate", 2, null]]], rename).summary[0][0], "My crate");
            // renamed in Blender only
            fresh();
            send([[["Crate", 1, null]]]);
            r = send([[["Box", 2, null]]], { Box: { owner: "id-Crate" } });
            assert.deepEqual([r.summary, scene.nodes.length], [[["Box", null, true, false]], 1]);
            // from an earlier Ropeway, or the package says nothing: as before
            r = send([[["Box", 3, null]]], { Box: { owner: undefined } });
            assert.deepEqual([r.summary, r.warnings.length, scene.nodes.length], [[["Box (2)", null, false, false]], 1, 2]);
        } finally {
            globalThis.App = app;
            Scene.removeNode = removeNode;
        }
    },

    "the view the user sees goes as a camera of its own, never as a node of the scene"() {
        const perspective = camera("PerspectiveView", true, { "Focal Length": 40 }), top = camera("TopView", true, { Perspective: 0 });
        const own = camera("Camera 1"), lamp = node("Lamp", { cls: "DzPointLight" }), shirt = node("Shirt");
        const shown = (what, options) => {
            scene.view = { shown: what, perspective: perspective };
            const r = send([shirt], Object.assign({ view: true }, options));
            return JSON.parse(fs.readFileSync(r.folder + "/manifest.json", "utf8")).cameras || [];
        };
        const row = (c) => [c.name, c.label, c.active, c.perspective, c.focal_length, c.parent];
        const view = ["Daz View", "Daz View", true, true, 40, null];
        assert.deepEqual(shown(perspective).map(row), [view]);
        assert.deepEqual(shown(top).map(row), [view]); // a view from the side shows no perspective: the perspective view then
        assert.deepEqual(shown(lamp).map(row), [view]); // nor does what a light sees
        assert.deepEqual(shown(own).map(row), [["Camera_1", "Camera 1", true, true, 65, null]]); // a camera of the scene is one already
        assert.deepEqual(shown(perspective, { allCameras: true }).map((c) => [c.name, c.active]), [["Camera_1", false], ["Daz View", true]]);
        assert.deepEqual(shown(perspective, { view: false }), []);
        const figure = node("Figure", { cls: "DzFigure" });
        assert.deepEqual(shown(perspective, { nodes: [figure], poseOnly: true }), []);
        scene.view = null; // no viewport: nothing to see, and the rest goes
        assert.ok(send([shirt], { view: true }).ok);
        assert.equal(scene.nodes.length, 4);
    },

    "it says when an animation stays here"() {
        const moves = (values) => keyed("YRotate", values);
        const of = (n, ...props) => Object.assign(n, { getNumProperties: () => props.length, getProperty: (i) => props[i] });
        const still = (n, options) => { scene.selected = [n]; const r = send([n], options); assert.ok(r.ok); return r.still; };
        assert.equal(still(node("Shirt")), false);
        assert.equal(still(of(node("Chair"), moves([0, 45, 90]))), true);
        assert.equal(still(of(node("Stool"), moves([45, 45, 45]))), false);
        assert.equal(still(of(node("Table"), moves([0, 45, 90])), { animation: true }), false); // it goes
        // what holds it does not go as animation, so nothing is said of it either: the light goes as it is either way
        assert.equal(still(node("Lamp", { cls: "DzPointLight", keyed: [moves([0, 45, 90])] })), false);
        assert.equal(still(of(camera("Camera 1"), moves([0, 45, 90]))), true);
        // a bone and a pose control of a figure, whole or its pose alone; not when only controls are added to it
        const hand = node("Hand", { cls: "DzBone" });
        const figure = person("Genesis 9");
        figure.o.bones.push(hand);
        assert.equal(still(figure), false);
        hand.o.keyed.push(moves([0, 0, 5]));
        assert.deepEqual([still(figure), still(figure, { poseOnly: true }), still(figure, { slidersOnly: true, sliders: [ARMS] })],
            [true, true, false]);
        hand.o.keyed.pop();
        figure.o.modifiers[1].o.keys = { 0: 0, [STEP]: 1, [2 * STEP]: 0 };
        assert.equal(still(figure), true);
    },
    // one-click sends say it, those from the dialog do not: its tick was seen there
    "a one-click send says that only this frame went"() {
        const group = appSettings["DazBlenderBridge/SendToBlender"];
        const [sends, root, build] = [link.sendPackage, link.root, dialog.build];
        const said = "Only this frame went. For the animation: File > Send To > Send to Blender..., Export the animation of the "
            + "play range";
        const chair = node("Chair");
        const turn = keyed("YRotate", [0, 45, 90]);
        scene.selected = [chair];
        link.root = () => "";
        const click = (args, answer) => {
            scene.status.length = scene.shown.length = 0;
            link.sendPackage = () => answer || IMPORTED;
            run("Send to Blender.dsa", args);
            return scene.status.concat(scene.shown).join("\n");
        };
        try {
            appSettings["DazBlenderBridge/SendToBlender"] = { folderParent: folder("exports") };
            const quick = [{ quick: true, contentDirs: [] }];
            assert.ok(!click(quick).includes("Only this frame"));
            Object.assign(chair, { getNumProperties: () => 1, getProperty: () => turn });
            const quiet = click(quick);
            assert.ok(quiet.startsWith("Send to Blender: Blender imported it. ") && quiet.endsWith(". " + said), quiet);
            const report = click(quick, { state: "not_listening" });
            assert.ok(report.endsWith("\n\n" + said), report);
            appSettings["DazBlenderBridge/SendToBlender"] = {}; // the dialog was never seen: both
            assert.ok(click(quick).includes(". " + said + ". This went with the standard settings."));
            appSettings["DazBlenderBridge/SendToBlender"] = { folderParent: folder("exports"), animation: true };
            assert.ok(!click(quick).includes("Only this frame"));
            dialog.build = () => ({ dlg: { exec: () => true }, accept: () => ({ folder: folder("package"), send: true }) });
            assert.ok(!click([]).includes("Only this frame"));
        } finally {
            [link.sendPackage, link.root, dialog.build] = [sends, root, build];
            appSettings["DazBlenderBridge/SendToBlender"] = group;
            fs.rmSync(TMP + "/documents/Ropeway", { recursive: true, force: true });
        }
    },
    "what did not reach Blender: one way to take it in by hand"() {
        const [sends, root, build] = [link.sendPackage, link.root, dialog.build];
        const click = "When Blender is ready, click Import Sent Package there (3D View sidebar > Ropeway).";
        const pick = "In Blender: File > Import > From Daz Studio, then pick manifest.json.";
        link.root = () => "";
        scene.selected = [node("Shirt")];
        const after = (answer, options) => { // what the report says between the list of objects and the time
            link.sendPackage = () => answer;
            dialog.build = () => ({ dlg: { exec: () => true }, accept: () => Object.assign({ folder: folder("package"), send: true }, options) });
            scene.shown.length = 0;
            run("Send to Blender.dsa");
            return scene.shown[0].split("\n\n")[2].split("\nTime: ")[0].split("\n").slice(1);
        };
        try {
            for (const options of [{}, { updateFigure: true }, { updateMaterials: true }, { updateFigure: true, updateMaterials: true }]) {
                assert.deepEqual(after({ state: "error", message: "no folder" }, options), [pick]);
            }
            assert.deepEqual(after({ state: "cancelled" }), [pick]);
            assert.deepEqual(after({ state: "not_listening", kept: true }), [click]);
            assert.deepEqual(after({ state: "not_listening", kept: false }), [pick]);
            // Blender would refuse the same package again
            assert.deepEqual(after({ state: "replied", reply: { ok: false, error: { message: "It has no figure." } }, otherVersions: [] }), []);
            assert.ok(scene.shown[0].includes("\n\nIt has no figure.\nTime: "), scene.shown[0]);
        } finally {
            [link.sendPackage, link.root, dialog.build] = [sends, root, build];
        }
    },

    // ---- the dialog
    "for an update the lists show what the figure was last sent with"() {
        const figure = person("Genesis 9");
        scene.selected = [figure];
        const settings = new DzAppSettings("test" + (++made));
        settings.setStringValue("folderParent", "D:/Out");
        settings.setStringValue("slidersOff", POSES);
        settings.setStringValue("morphs", "Tall");
        const kept = () => ["slidersOff", "shapesOn", "morphs"].map((k) => settings.getStringValue(k, ""))
            .concat(settings.getBoolValue("activeMorphs", false));
        const lists = (w) => [w.poseGroups.concat(w.shapeGroups).filter((g) => g.box.checked).map((g) => g.key), w.morphs.text,
            w.poseGroups.map((g) => g.box.enabled)];
        const pick = (d, k) => {
            ["whole", "pose", "sliders", "shape"].forEach((n) => { d.widgets[n].checked = n === k; });
            d.follow();
            return lists(d.widgets);
        };
        const mine = [[ARMS], "Tall", [true, true]];
        // not known: the user's own choice, as before, and each figure's note if it has one after all
        const before = dialog.build(dbb, settings);
        assert.deepEqual(["whole", "pose", "shape"].map((k) => pick(before, k)), [mine, mine, mine]);
        assert.deepEqual([before.accept().asSent, pick(before, "whole"), before.accept().asSent], [true, mine, false]);

        lastSends.remember(Object.assign(send([figure], { sliders: [POSES, FACE], morphs: ["Fat"] }), { link: IMPORTED }), {});
        const d = dialog.build(dbb, settings);
        const last = [[POSES, FACE], "Fat", [true, true]];
        assert.deepEqual(pick(d, "whole"), mine);
        assert.deepEqual(pick(d, "pose"), last);
        assert.match(d.widgets.whatText.text, /last sent with/);
        const pose = d.accept();
        assert.deepEqual([pose.asSent, pose.sliders, pose.morphs, pose.activeMorphs], [true, [POSES, FACE], ["Fat"], false]);
        assert.deepEqual(kept(), [POSES, "", "Tall", false]); // the choice for the next whole send stays
        assert.deepEqual(pick(d, "shape"), last);
        assert.equal(d.accept().asSent, true);
        d.widgets.shapeGroups[0].box.checked = false; // the user knows better
        const changed = d.accept();
        assert.deepEqual([changed.asSent, changed.sliders, kept()], [false, [POSES], [POSES, "", "Tall", false]]);
        // more pose controls: what it has is grey, nothing is ticked at first
        const more = pick(d, "sliders");
        assert.deepEqual([more[0], d.widgets.poseGroups.map((g) => [g.key, g.box.enabled])], [[], [[ARMS, true], [POSES, false]]]);
        d.widgets.poseGroups[0].box.checked = true;
        assert.deepEqual([d.accept().sliders, d.accept().asSent], [[ARMS], false]);
        assert.deepEqual(pick(d, "whole"), mine);
        d.widgets.poseGroups[1].box.checked = true;
        d.accept();
        assert.deepEqual(kept(), ["", "", "Tall", false]);
        assert.equal(dialog.saved(dbb, settings, true).asSent, true); // the one-click pose
        assert.equal(dialog.saved(dbb, settings, false).asSent, false);
    },
    "a one-click send always sends, and says what goes along unseen"() {
        scene.selected = [node("Shirt")];
        const groups = { sliderGroups: () => [], shapeGroups: () => [], sceneCameras: () => [{}], sceneLights: () => [],
            dforceItems: () => [], lastSent: () => null };
        const settings = new DzAppSettings("DazBlenderBridge/SendToBlender");
        const d = dialog.build(groups, settings);
        d.widgets.folder.text = folder("exports") + "/Shirt";
        // nothing asks whether to send any more (root plan item 147), and what was said to that before counts no more
        settings.setBoolValue("send", false);
        assert.deepEqual([d.widgets.send, d.widgets.advanced.checked, d.accept().send], [undefined, false, true]);
        assert.equal(dialog.build(groups, settings).widgets.advanced.checked, false);
        assert.equal(dialog.saved(groups, settings, false).send, true);
        const along = (options) => dialog.along(Object.assign({ morphs: [] }, options));
        assert.equal(along({}), "");
        assert.equal(along({ animation: true, hd: true, morphs: ["Fat", "Tall"] }), "the animation; HD detail; the shape keys Fat, Tall");
        assert.equal(along({ activeMorphs: true, morphs: ["Fat"] }), "every morph in use as a shape key");
        assert.equal(along({ animation: true, hd: true, poseOnly: true }), "the animation");

        settings.setBoolValue("animation", true);
        const [sends, root, prompts] = [link.sendPackage, link.root, App.showPrompts];
        link.root = () => "";
        link.sendPackage = () => IMPORTED;
        App.showPrompts = () => true;
        const shown = [];
        Object.assign(globalThis, { startProgress: (t) => { shown.push(t); }, setProgressInfo: (t) => { shown.push(t); },
            updateProgress: () => {}, progressIsCancelled: () => false, finishProgress: () => {} });
        try {
            run("Send to Blender.dsa", [{ quick: true, contentDirs: [] }]);
        } finally {
            [link.sendPackage, link.root, App.showPrompts] = [sends, root, prompts];
        }
        assert.ok(shown.length > 3 && shown.every((t) => t.endsWith(" (with the animation)")), shown.join("\n"));
        assert.deepEqual(scene.shown, []);
        assert.match(scene.status.join("\n"), /^Send to Blender \(with the animation\): Blender imported it\. Exported in /);
        assert.doesNotMatch(scene.status.join("\n"), /standard settings/);
    },
    "one click without ever having seen the dialog: with what it starts with, and that is said"() {
        const group = appSettings["DazBlenderBridge/SendToBlender"];
        const [sends, root, build] = [link.sendPackage, link.root, dialog.build];
        const to = [];
        link.root = () => "";
        dialog.build = () => { throw new Error("the dialog opened"); };
        scene.selected = [node("Shirt")];
        try {
            appSettings["DazBlenderBridge/SendToBlender"] = {};
            for (const answer of [IMPORTED, { state: "not_listening" }]) {
                link.sendPackage = (_root, _to, manifest) => { to.push(manifest); return answer; };
                run("Send to Blender.dsa", [{ quick: true, contentDirs: [] }]);
            }
            assert.deepEqual(appSettings["DazBlenderBridge/SendToBlender"], {}); // nobody chose anything yet
        } finally {
            [link.sendPackage, link.root, dialog.build] = [sends, root, build];
            appSettings["DazBlenderBridge/SendToBlender"] = group;
            fs.rmSync(TMP + "/documents/Ropeway", { recursive: true, force: true });
        }
        const documents = TMP + "/documents/Ropeway/Exports";
        assert.deepEqual(to, [documents + "/Shirt/manifest.json", documents + "/Shirt (2)/manifest.json"]);
        const said = "This went with the standard settings. To change them: File > Send To > Send to Blender...";
        assert.ok(scene.status.join("\n").endsWith(". " + said), scene.status.join("\n"));
        assert.equal(scene.shown.length, 1); // Blender was not listening: the report, with the same line
        assert.ok(scene.shown[0].endsWith("\n\n" + said), scene.shown[0]);
        // the same choices as the dialog's OK gives when it is opened for the first time
        const groups = { sliderGroups: () => [{ key: "Pose Controls/Head" }], shapeGroups: () => [{ key: "Actor", morphs: 2 }],
            sceneCameras: () => [{}], sceneLights: () => [{}], dforceItems: () => [], lastSent: () => null };
        const once = new DzAppSettings("test" + (++made));
        const quick = dialog.saved(groups, once, false);
        const asked = dialog.build(groups, new DzAppSettings("test" + (++made))).accept();
        assert.deepEqual(Object.keys(asked).filter((k) => JSON.stringify(asked[k]) !== JSON.stringify(quick[k])), []);
    },
    "one tick for the same picture in Blender"() {
        scene.selected = [node("Shirt")];
        const groups = { sliderGroups: () => [], shapeGroups: () => [], sceneCameras: () => [{}], sceneLights: () => [{}],
            dforceItems: () => [], lastSent: () => null };
        const settings = new DzAppSettings("test" + (++made));
        settings.setStringValue("folderParent", "D:/Out");
        const got = (d) => { const r = d.accept(); return [r.samePicture, r.allCameras, r.allLights, r.replaceLook]; };
        const d = dialog.build(groups, settings), w = d.widgets;
        assert.deepEqual([w.picture.checked, w.picture.enabled, w.more.visible], [false, true, false]);
        assert.deepEqual(got(d), [false, false, false, false]);
        w.picture.checked = true;
        d.follow();
        assert.deepEqual(got(d), [true, true, true, true]);
        // never remembered, and the one-click send does not take it over
        assert.equal(dialog.build(groups, settings).widgets.picture.checked, false);
        assert.deepEqual(["samePicture", "allCameras", "allLights", "replaceLook"].map((k) => !!dialog.saved(groups, settings, false)[k]),
            [false, false, false, false]);
        w.pose.checked = true;
        d.follow();
        assert.deepEqual([w.picture.enabled].concat(got(d)), [false, false, false, false, false]); // an update has no picture
        w.pose.checked = false;
        // it is the only one for them; what the ticks for each remembered before root plan item 150 counts no more
        assert.deepEqual(["cameras", "lights", "look"].filter((k) => k in w), []);
        assert.match(String(w.advanced.text), /^Advanced options \(HD detail, morphs, folder\)$/);
        ["allCameras", "allLights"].forEach((k) => settings.setBoolValue(k, true));
        const again = dialog.build(groups, settings);
        assert.deepEqual([again.widgets.advanced.checked, got(again)], [false, [false, false, false, false]]);
        const quick = dialog.saved(groups, settings, false);
        assert.deepEqual([quick.allCameras, quick.allLights], [false, false]);
    },
    "nothing selected: the dialog can still send the whole picture, one click asks for a selection"() {
        const [ask, group] = [dialog.build, appSettings["DazBlenderBridge/SendToBlender"]];
        let asked = 0;
        mailbox(); // where a package would go that should not be sent
        camera("Camera 1");
        scene.selected = [];
        dialog.build = () => { asked++; return { dlg: { exec: () => false } }; };
        try {
            appSettings["DazBlenderBridge/SendToBlender"] = { folderParent: TMP, allCameras: true, allLights: true };
            run("Send to Blender.dsa", [{ quick: true, contentDirs: [] }]);
            assert.deepEqual([asked, scene.shown], [0, ["Select a figure, a prop, a group, a camera or a light first."]]);
            run("Send to Blender.dsa");
            assert.deepEqual([asked, scene.shown.length], [1, 1]);
        } finally {
            dialog.build = ask;
            appSettings["DazBlenderBridge/SendToBlender"] = group;
        }
    },
    "the tick reaches Blender: its cameras and lights give way to these"() {
        const asked = [];
        const [ask, sends, root] = [dialog.build, link.sendPackage, link.root];
        link.root = () => "";
        link.sendPackage = (_root, _to, _manifest, options) => { asked.push(options); return { state: "not_listening" }; };
        const perspective = camera("PerspectiveView", true);
        scene.view = { shown: perspective, perspective: perspective };
        scene.selected = [node("Shirt")];
        try {
            for (const samePicture of [true, false]) {
                dialog.build = () => ({ dlg: { exec: () => true }, accept: () => ({ folder: folder("package"), samePicture: samePicture,
                    replaceLook: samePicture, send: true }) });
                run("Send to Blender.dsa");
            }
        } finally {
            [dialog.build, link.sendPackage, link.root] = [ask, sends, root];
        }
        assert.deepEqual(asked, [{ set_world: true, set_camera: true, replace_scene: true }, {}]);
        assert.deepEqual(scene.shown.map((t) => /Daz View \(camera\)/.test(t)), [true, false]);
    },
    "an emptied or relative package folder: the suggested one"() {
        scene.selected = [node("Shirt")];
        const groups = { sliderGroups: () => [], shapeGroups: () => [], sceneCameras: () => [], sceneLights: () => [{}],
            dforceItems: () => [{}], lastSent: () => null };
        for (const name of Object.keys(groups)) { assert.equal(typeof dbb[name], "function", name); }
        const open = (parent) => {
            const settings = new DzAppSettings("test" + (++made));
            if (parent !== undefined) { settings.setStringValue("folderParent", parent); }
            return { settings: settings, d: dialog.build(groups, settings) };
        };
        const documents = TMP + "/documents/Ropeway/Exports";
        for (const [parent, text, chosen] of [
            [undefined, "", documents + "/Shirt"], ["D:/Out", "", "D:/Out/Shirt"], ["D:/Out", "  ", "D:/Out/Shirt"],
            ["D:/Out", "Shirt", "D:/Out/Shirt"], ["D:/Out", "sub/Shirt", "D:/Out/Shirt"], ["D:/Out", "C:\\", "D:/Out/Shirt"],
            [".", "", documents + "/Shirt"], // what an emptied field left in the settings before
            ["D:/Out", " C:\\Else\\Mine\\ ", "C:/Else/Mine"], ["D:/Out", "//server/share/Mine", "//server/share/Mine"],
        ]) {
            const o = open(parent);
            o.d.widgets.folder.text = text;
            assert.equal(o.d.accept().folder, chosen, JSON.stringify([parent, text]));
            assert.equal(o.settings.getStringValue("folderParent", ""), chosen.replace(/\/[^\/]*$/, ""));
        }
        // root plan item 109: one list for dForce; what the settings of before say goes on meaning the same
        const [FOLLOW, KEEP, RUN] = [0, 1, 2];
        const o = open("D:/Out");
        const w = o.d.widgets;
        const now = () => {
            o.d.follow();
            const r = o.d.accept();
            return [w.dforce.currentItem, w.dforceBox.enabled, r.simulation, r.simulate, o.settings.getBoolValue("simulation", null)];
        };
        const pick = (which, d) => { // as the list's signal says it
            (d || w).dforce.currentItem = which;
            signals.filter((s) => s.from === (d || w).dforce).forEach((s) => s.then(which));
        };
        assert.equal(w.dforceBox.visible, true);
        assert.deepEqual(now(), [FOLLOW, true, false, false, null]); // as before: a pose goes without its drape...
        w.animation.checked = true;
        assert.deepEqual(now(), [KEEP, true, true, false, true]); // ... and the animation with every frame's
        w.animation.checked = false;
        assert.deepEqual(now(), [FOLLOW, true, false, false, true]);
        pick(KEEP); // plan item 99: as it is draped now, asked for each time
        assert.deepEqual(now(), [KEEP, true, true, false, true]);
        assert.equal(dialog.saved(groups, o.settings, false).simulation, false); // the one-click send keeps to the pose
        assert.equal(dialog.build(groups, o.settings).widgets.dforce.currentItem, FOLLOW);
        pick(RUN); // root plan item 84: never remembered
        assert.deepEqual(now(), [RUN, true, false, true, true]);
        w.animation.checked = true;
        assert.deepEqual(now(), [RUN, true, false, true, true]); // what was picked stays
        pick(FOLLOW);
        assert.deepEqual(now(), [FOLLOW, true, false, false, false]);
        assert.equal(dialog.saved(groups, o.settings, false).simulation, false);
        assert.equal(dialog.build(groups, o.settings).widgets.dforce.currentItem, FOLLOW); // animation, simulation off
        w.pose.checked = true;
        pick(KEEP);
        assert.deepEqual(now(), [KEEP, false, false, false, false]); // not for a pose, and not kept from there
        w.pose.checked = false;
        // nothing dForce moves: no list, and the setting stays as it was
        const none = open("D:/Out");
        none.settings.setBoolValue("simulation", false);
        const bare = dialog.build(Object.assign({}, groups, { dforceItems: () => [] }), none.settings);
        bare.widgets.animation.checked = true;
        bare.follow();
        assert.deepEqual([bare.widgets.dforceBox.visible, bare.accept().simulation, none.settings.getBoolValue("simulation", null)],
            [false, false, false]);
        // the line under the choices changes with them
        const words = () => { o.d.follow(); return w.whatText.text; };
        const all = [words()].concat(["pose", "sliders", "shape"].map((k) => {
            w[k].checked = true;
            const said = words();
            w[k].checked = false;
            return said;
        }));
        assert.ok(all.every((t, i) => t.length > 20 && t.length < 160 && all.indexOf(t) === i), all.join("\n"));
        assert.deepEqual([dialog.hasSaved(open(".").settings), dialog.hasSaved(open("").settings),
            dialog.hasSaved(open("D:/Out").settings)], [false, false, true]);
    },
};

let bad = 0;
for (const [name, check] of Object.entries(cases)) {
    start();
    try {
        check();
        console.log("ok " + name);
    } catch (e) {
        bad++;
        console.log("FAILED " + name + "\n" + (e && e.stack ? e.stack : e));
    }
}
fs.rmSync(TMP, { recursive: true, force: true });
process.exitCode = bad ? 1 : 0;
