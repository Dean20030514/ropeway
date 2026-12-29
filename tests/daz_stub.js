// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Runs daz/plugin/scripts/dbmcp_tools.dsa under Node with stand-ins for the Daz Studio objects it uses, so the tools'
// logic is tested without Daz Studio (crates/ropeway/tests/daz_tools.rs). The stand-ins follow the DAZ Script reference of the
// DS 6.26 SDK (class names, inheritance, method names) and what was measured live (tests/daz/); what they cannot show
// is checked live.
//
// usage: node tests/daz_stub.js <script.dsa> <case.json>
//   case: {job: {...}, scene: {nodes: [<node>], file, needsSave}, viewport: {width, height, color, isNull, camera},
//          content: {dirs: [...], loads: {<absolute path>: <load>}}, settings: {key: value}, documents,
//          render: {renderer, maxTime, options: {...}, fail, ticks, stopAt, stopFile, killedNoFile}}
//   <node>: {name, label, id, cls, children, hidden, selected, editor, pos, rot, box, asset, follow, props, object,
//            origin, locked (names of its own channels), keyed (the same: {name: [[ticks, value]]}), stuck (it takes no
//            child), limits ({name: [min, max]} of its own channels), slips ([x, y, z] it moves by when it gets a parent)}
//   object: {vertices, materials (a count), modifiers: [{name, props}], surfaces: [{name, label, cls, shader, props}]}
//   <prop>: {name, label, cls, value, raw, def, min, max, clamped, erc, items, color, path, map, hidden, locked, alias,
//            broken (setValue throws), keys ([[ticks, value, interpolation]]), fixed (cannot be animated),
//            fcolor (a DzFloatColorProperty's linear [r, g, b]), fdef (its default, [0, 0, 0] when not given),
//            ignores (colour setters do nothing), type (its presentation's, such as "Modifier/Pose")}
//   <load>: {ok, nodes: [<node>], parent: "selection" (fitted to the primary selection), apply: {prop: value},
//            remove: [names of nodes the load removes]}
// Prints {"out": <what the script wrote to job.outFile>, "undo": [...], "saved": [...], "printed": [...],
//         "state": <the scene afterwards>, "settings": {...}, "loads": [...], "renders": [...], "events": n,
//         "viewportCamera": name, "maxTime": n, "maps": [<setMap and image setValue calls>],
//         "timers": {made, started, stopped, kills}}.
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [scriptPath, casePath] = process.argv.slice(2);
const spec = JSON.parse(fs.readFileSync(casePath, "utf8"));

const ANCESTORS = {
    DzNode: [], DzBone: ["DzNode"], DzSkeleton: ["DzNode"], DzFigure: ["DzSkeleton", "DzNode"],
    DzLegacyFigure: ["DzSkeleton", "DzNode"], DzGroupNode: ["DzNode"], DzCamera: ["DzNode"],
    DzBasicCamera: ["DzCamera", "DzNode"], DzLight: ["DzCamera", "DzNode"],
    // measured in DS 6.26: spot and point lights are distant lights, and every light is a camera
    DzDistantLight: ["DzLight", "DzCamera", "DzNode"], DzSpotLight: ["DzDistantLight", "DzLight", "DzCamera", "DzNode"],
    DzPointLight: ["DzDistantLight", "DzLight", "DzCamera", "DzNode"],
    DzProperty: [], DzNumericProperty: ["DzProperty"], DzFloatProperty: ["DzNumericProperty", "DzProperty"],
    DzIntProperty: ["DzNumericProperty", "DzProperty"],
    DzEnumProperty: ["DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzBoolProperty: ["DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzColorProperty: ["DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzFloatColorProperty: ["DzColorProperty", "DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzStringProperty: ["DzProperty"], DzNumericNodeProperty: ["DzNumericProperty", "DzProperty"],
    DzNodeProperty: ["DzProperty"], DzEnvironmentNode: ["DzNode"], DzImageProperty: ["DzProperty"],
    DzTonemapperNode: ["DzNode"],
    // surfaces: Genesis 9's are all "Iray Uber" (DzUberIrayMaterial, platform-facts.md)
    DzMaterial: [], DzUberIrayMaterial: ["DzMaterial"], DzDefaultMaterial: ["DzMaterial"],
};

function inheritsFrom(cls, name) {
    if (!(cls in ANCESTORS)) {
        throw new Error("stub: unknown class " + cls);
    }
    return name === cls || ANCESTORS[cls].includes(name) || ["QObject", "DzBase", "DzElement"].includes(name);
}

function vec(a) {
    return {x: a[0], y: a[1], z: a[2]};
}

// DzBox3: a value; include() grows it, getCenter() is its middle. A node without a size has an invalid box.
function makeBox(min, max, valid) {
    const box = {
        min: vec(min), max: vec(max),
        isValid: () => valid,
        getCenter: () => vec([(box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2, (box.min.z + box.max.z) / 2]),
        include: (other) => {
            const lo = other.min || other;
            const hi = other.max || other;
            if (!valid) {
                box.min = {x: lo.x, y: lo.y, z: lo.z};
                box.max = {x: hi.x, y: hi.y, z: hi.z};
                valid = true;
                return;
            }
            for (const k of ["x", "y", "z"]) {
                box.min[k] = Math.min(box.min[k], lo[k]);
                box.max[k] = Math.max(box.max[k], hi[k]);
            }
        },
    };
    return box;
}

// A property with state: setValue() sets the raw value as given, getValue() adds `erc` and applies the limits of a
// clamped property (measured 2026-12-06: setValue(-200) on G9 l_forearm YRotate, -135 to 20, gave getValue() -135 and
// getRawValue() -200).
// Keys (`keys`: [[ticks, value, interpolation]]), as measured in DS 6.26 (live-testing.md): a
// property without animation has one key (getNumKeys() 1), its value; setValue(t, v) keys time t, and setValue(v)
// keys the current time on a keyed property, or on any when the time is not 0; the first key at another time keeps
// the old value as a key at 0. Default interpolation 2 (TCB). Values between keys are linear here (Daz Studio's TCB
// curve differs: tests read keys, not values between them). Deleting every key leaves none (getNumKeys() 0) and the
// value 0 (measured by plan item 13's Daz check, 2026-12-07: Genesis 9's XTranslate keyed 0 at
// frame 0 and 50 at 12, read at 12; 0 was its default and its first key's value alike); here the default.
const INTERP = {InterpLinear: 0, InterpConstant: 1, InterpTCB: 2};
const allProps = [];
const mapCalls = [];  // setMap() and DzImageProperty.setValue() in order: {property, file}

// DzFloatColor, a value: getFloatColorValue() gives a copy, setValue(r, g, b[, a]) changes it. There is no
// DzFloatColor constructor here: the script must not need one (`new DzVec3(x, y, z)` is broken in DS 6.26, AGENTS.md).
class FloatColor {
    constructor(rgb) {
        Object.assign(this, {red: rgb[0], green: rgb[1], blue: rgb[2], alpha: 1});
    }
    setValue(r, g, b, a) {
        if (![r, g, b].every((x) => typeof x === "number")) {
            throw new Error("stub: DzFloatColor.setValue(r, g, b[, a])");
        }
        Object.assign(this, {red: r, green: g, blue: b, alpha: a === undefined ? 1 : a});
    }
}

function gamma255(x) {  // measured 2026-12-08: a float colour's getColorValue() is its linear value with gamma 2.2
    return Math.round(Math.pow(Math.min(1, Math.max(0, x)), 1 / 2.2) * 255);
}

// a missing image makes Daz Studio show a modal message (D13): the script must check before it sets one
function takeMap(p, file) {
    if (file !== null && typeof file !== "string") {
        throw new Error("stub: a map is a path or null");
    }
    mapCalls.push({property: p.name, file: file});
    if (file && !fs.existsSync(file)) {
        throw new Error("stub: Daz Studio shows a modal message for the missing image " + file);
    }
    return file && !p.refuses ? file : null;
}
// Daz Studio's timeline in ticks (spec.timeline; a new scene's: 30 fps, frames 0-30, time 0)
const timeline = Object.assign({step: 160, anim: [0, 4800], play: [0, 4800], time: 0}, spec.timeline || {});
const timelineCalls = [];  // setAnimRange and setPlayRange in order, to check what one undo would take back

function makeProp(p) {
    const cls = p.cls || "DzFloatProperty";
    const state = {raw: p.raw === undefined ? (p.value === undefined ? 0 : p.value) : p.raw,
                   color: p.color ? p.color.slice() : null, map: p.map || null, fcolor: p.fcolor ? p.fcolor.slice() : null,
                   keys: p.keys ? p.keys.map((k) => ({time: k[0], value: k[1], interp: k[2] === undefined ? 2 : k[2]}))
                       : null,
                   interp: 2};  // the interpolation of the one key a property without animation has
    const extra = () => (p.erc === undefined ? (p.value === undefined || p.raw === undefined ? 0 : p.value - p.raw) : p.erc);
    const min = () => p.min || 0;
    const max = () => (p.max === undefined ? 1 : p.max);
    const valueAt = (t) => {
        const keys = state.keys;
        if (!keys || !keys.length || t === undefined) {
            return state.raw;
        }
        if (t <= keys[0].time) {
            return keys[0].value;
        }
        for (let i = 0; i < keys.length - 1; i++) {
            const [a, b] = [keys[i], keys[i + 1]];
            if (t < b.time) {
                return a.interp === INTERP.InterpConstant ? a.value
                    : a.value + (b.value - a.value) * (t - a.time) / (b.time - a.time);
            }
        }
        return keys[keys.length - 1].value;
    };
    if (state.keys) {
        state.raw = valueAt(timeline.time);  // a keyed property's value is the one at the current time
    }
    const keyAt = (time, v) => {
        if (!state.keys) {
            if (time === 0) {
                state.raw = v;
                return;
            }
            state.keys = [{time: 0, value: state.raw, interp: state.interp}];
        }
        const at = state.keys.find((k) => k.time === time);
        if (at) {
            at.value = v;
        } else {
            state.keys.push({time: time, value: v, interp: 2});
            state.keys.sort((a, b) => a.time - b.time);
        }
        state.raw = valueAt(timeline.time);
    };
    const shown = (raw) => (p.clamped ? Math.min(max(), Math.max(min(), raw + extra())) : raw + extra());
    const prop = {
        _spec: p, _state: state, _sync: () => { if (state.keys) { state.raw = valueAt(timeline.time); } },
        className: () => cls, inherits: (c) => inheritsFrom(cls, c),
        getName: () => p.name, getLabel: () => (p.label === undefined ? p.name : p.label), getPath: () => p.path || "",
        getValue: (t) => (cls === "DzNodeProperty" ? prop.getNode()
                          : cls === "DzImageProperty" ? (state.map ? {getFilename: () => state.map} : null)  // a DzTexture
                          : typeof state.raw !== "number" ? state.raw : shown(valueAt(t))),
        getRawValue: (t) => valueAt(t),
        canAnimate: () => !p.fixed,
        getNumKeys: () => (state.keys ? state.keys.length : 1),
        getKeyTime: (i) => (state.keys ? state.keys[i].time : 0),
        getKeyValue: (i) => (state.keys ? state.keys[i].value : state.raw),
        setKeyInterpolationType: (i, type) => {
            if (i < 0 || i >= prop.getNumKeys() || !Object.values(INTERP).includes(type)) {
                throw new Error("stub: setKeyInterpolationType(" + i + ", " + type + ") on " + p.name);
            }
            if (state.keys) {
                state.keys[i].interp = type;
            } else {
                state.interp = type;
            }
        },
        deleteKeys: (range) => {
            if (!(range instanceof DzTimeRange)) {
                throw new Error("stub: deleteKeys takes a DzTimeRange");
            }
            if (!state.keys) {
                return;
            }
            state.keys = state.keys.filter((k) => k.time < range.start || k.time > range.end);
            if (!state.keys.length) {
                state.raw = p.def || 0;  // no key at all (getNumKeys() 0)
            } else if (state.keys.length === 1) {
                state.raw = state.keys[0].value;
                state.keys = null;
            } else {
                state.raw = valueAt(timeline.time);
            }
        },
        deleteAllKeys: () => { state.keys = null; state.raw = p.def || 0; },
        // the limits a value goes beyond, off for a moment
        setIsClamped: (on) => { p.clamped = on; },
        getDefaultValue: () => p.def || 0, getMin: min, getMax: max, isClamped: () => !!p.clamped,
        getStringValue: () => (p.items || [])[state.raw], getBoolValue: () => !!state.raw,
        getNumItems: () => (p.items || []).length, getItem: (i) => (p.items || [])[i],
        getColorValue: () => (state.fcolor ? {red: gamma255(state.fcolor[0]), green: gamma255(state.fcolor[1]),
                                               blue: gamma255(state.fcolor[2])}
            : {red: state.color[0], green: state.color[1], blue: state.color[2]}),
        isMappable: () => p.map !== undefined,
        getMapValue: () => (state.map ? {getFilename: () => state.map} : null),
        // measured: setMap(null) and setMap("") remove the map; `refuses` stands for an image Daz Studio cannot read
        setMap: (file) => { state.map = takeMap(p, file); },
        // a node property's node (`target`: its name), as DzNodeProperty.getValue() and DzNumericNodeProperty.getNode()
        getNode: () => (p.target ? all.find((n) => n.getName() === p.target) || null : null),
        isHidden: () => !!p.hidden, isLocked: () => !!p.locked, isAlias: () => !!p.alias,
        getPresentation: () => (p.type ? {type: p.type} : null),  // DzPresentation: "Modifier/Pose" for a pose control
        setValue: (a, b) => {
            if (cls === "DzImageProperty") {  // setValue(imgFile) (SDK), a path or null here
                state.map = takeMap(p, a);
                return true;
            }
            const [time, v] = b === undefined ? [timeline.time, a] : [a, b];
            if (p.broken) {
                throw new Error("stub: this property fails when set");
            }
            if (typeof v !== "number" || typeof time !== "number") {
                throw new Error("stub: setValue(" + JSON.stringify(a) + ", " + JSON.stringify(b) + ") on " + p.name);
            }
            if (b === undefined && !state.keys && time === 0) {
                state.raw = v;
            } else {
                keyAt(time, v);
            }
        },
        setBoolValue: (b) => {
            if (typeof b !== "boolean") {
                throw new Error("stub: setBoolValue(" + JSON.stringify(b) + ")");
            }
            state.raw = b ? 1 : 0;
        },
        setColorValue: (c) => {
            if (!c || c._color !== true) {
                throw new Error("stub: setColorValue takes a Color");
            }
            if (!p.ignores) {
                state.color = [c.red, c.green, c.blue];
            }
        },
    };
    if (inheritsFrom(cls, "DzFloatColorProperty")) {
        prop.getFloatColorValue = () => new FloatColor(state.fcolor || [0, 0, 0]);
        prop.getDefaultFloatColorValue = () => new FloatColor(p.fdef || [0, 0, 0]);
        prop.setFloatColorValue = (c) => {
            if (!(c instanceof FloatColor)) {
                throw new Error("stub: setFloatColorValue takes a DzFloatColor");
            }
            if (!p.ignores) {
                state.fcolor = [c.red, c.green, c.blue];
            }
        };
    }
    Object.assign(prop, INTERP);
    allProps.push(prop);
    return prop;
}

function propValue(prop) {
    if (prop._state.fcolor) {
        return prop._state.fcolor;
    }
    if (prop.inherits("DzColorProperty")) {
        return prop._state.color;
    }
    return prop.inherits("DzImageProperty") ? prop._state.map : prop._state.raw;
}

// A transform channel: a property named like Daz Studio's own
function channel(name, value, more) {
    return makeProp(Object.assign({name: name, value: value, min: -100000, max: 100000}, more));
}

const all = [];
let nextId = 1000;
let primary = null;

function makeNode(s, parent) {
    const cls = s.cls || "DzNode";
    const children = [];
    const pos = (s.pos || [0, 0, 0]).slice();
    const rot = (s.rot || [0, 0, 0]).slice();
    const own = (n, value) => {
        const limits = (s.limits || {})[n];
        return channel(n, value, Object.assign({locked: (s.locked || []).includes(n), keys: (s.keyed || {})[n]},
                                               limits ? {min: limits[0], max: limits[1], clamped: true} : {}));
    };
    const tx = ["XTranslate", "YTranslate", "ZTranslate"].map((n, i) => own(n, pos[i]));
    const rx = ["XRotate", "YRotate", "ZRotate"].map((n, i) => own(n, rot[i]));
    const props = (s.props || (cls === "DzEnvironmentNode" ? environmentProps(s) : [])).map(makeProp);
    let object = null;
    if (s.object) {
        const o = s.object;
        const modifiers = (o.modifiers || []).map((m) => {
            const mprops = (m.props || []).map(makeProp);
            return {getName: () => m.name, getPropertyList: () => mprops.slice()};
        });
        // surfaces: the shape's materials, named after their face groups; getMaterialName() is the shader
        const surfaces = (o.surfaces || []).map((m) => {
            const sprops = (m.props || []).map(makeProp);
            const mcls = m.cls || "DzUberIrayMaterial";
            return {_spec: m, _props: sprops, className: () => mcls, inherits: (c) => inheritsFrom(mcls, c),
                    getName: () => m.name, getLabel: () => (m.label === undefined ? m.name : m.label),
                    getMaterialName: () => m.shader || "Iray Uber", getPropertyList: () => sprops.slice()};
        });
        object = {
            _surfaces: surfaces,
            getNumShapes: () => 1, getNumModifiers: () => modifiers.length, getModifier: (i) => modifiers[i],
            getCurrentShape: () => ({
                getNumMaterials: () => (o.surfaces ? surfaces.length : o.materials || 0),
                getMaterial: (i) => surfaces[i] || null,
                getGeometry: () => ({getNumVertices: () => o.vertices || 0}),
            }),
        };
    }
    const state = {name: s.name === undefined ? "" : s.name, label: s.label, selected: !!s.selected,
                   parent: parent, aim: null, frame: null, hidden: !!s.hidden};
    const where = () => [tx[0]._state.raw, tx[1]._state.raw, tx[2]._state.raw];
    const node = {
        _spec: s, _state: state, _props: props, _children: children, elementID: s.id === undefined ? nextId++ : s.id,
        className: () => cls, inherits: (c) => inheritsFrom(cls, c),
        getName: () => state.name, getLabel: () => (state.label === undefined ? state.name : state.label),
        setName: (n) => { state.name = n; }, setLabel: (l) => { state.label = l; },
        getNodeParent: () => state.parent,
        getOrigin: () => vec(s.origin || [0, 0, 0]),
        // measured in DS 6.26 (root plan item 104): 0 when done, 96 for a node on itself or below. In place (the second
        // argument): its world place stays, which this stand-in has nodes without turns for: a node's place is its
        // translation and its parents'. A child of another node comes straight over, but keeps its channels, not its place
        // (item 121: 104 cm off)
        addNodeChild: (child, inPlace) => {
            parentCalls.push(["add", node.getName(), child.getName(), inPlace]);
            if (child === node || descendants(child).includes(node)) {
                return 96;
            }
            if (s.stuck) {
                return 1;
            }
            const slips = child.getNodeParent() && child.getNodeParent() !== node ? [104, 0, 0] : child._spec.slips || [];
            hang(child, node);
            slips.forEach((x, i) => {
                [child.getXPosControl(), child.getYPosControl(), child.getZPosControl()][i]._state.raw += x;
            });
            return 0;
        },
        removeNodeChild: (child, inPlace) => {
            parentCalls.push(["remove", node.getName(), child.getName(), inPlace]);
            hang(child, null);
            return 0;
        },
        getNodeChildren: (recurse) => (recurse ? descendants(node) : children.slice()),
        isEditorNode: () => !!s.editor, isVisible: () => !state.hidden, isVisibleInRender: () => !state.hidden,
        isSelected: () => state.selected, select: (on) => { state.selected = !!on; },
        getObject: () => object,
        getAllBones: () => descendants(node).filter((n) => n.inherits("DzBone")),
        getSkeleton: () => {  // DzBone's: the figure it belongs to
            let p = state.parent;
            while (p && !p.inherits("DzSkeleton")) {
                p = p.getNodeParent();
            }
            return p || null;
        },
        getFollowTarget: () => (s.follow ? all.find((n) => n.getName() === s.follow) : null),
        getWSPos: () => vec(where()),
        setWSPos: (v) => { tx[0]._state.raw = v.x; tx[1]._state.raw = v.y; tx[2]._state.raw = v.z; },
        getWSRot: () => ({_rot: [rx[0]._state.raw, rx[1]._state.raw, rx[2]._state.raw]}),
        getWSScale: () => null,
        // only that turns differ: its own three on the diagonal
        getWSTransform: () => ({m11: rx[0]._state.raw, m12: 0, m13: 0, m21: 0, m22: rx[1]._state.raw, m23: 0, m31: 0, m32: 0,
                                m33: rx[2]._state.raw}),
        setWSTransform: (v, q) => {  // keys the current time, as setValue(value) does
            parentCalls.push(["place", node.getName()]);
            [v.x, v.y, v.z].forEach((x, i) => { tx[i].setValue(x); });
            q._rot.forEach((x, i) => { rx[i].setValue(x); });
        },
        setWSRot: (q) => { [0, 1, 2].forEach((i) => { rx[i]._state.raw = q._rot[i]; }); },
        getWSBoundingBox: () => (s.box ? makeBox(s.box[0], s.box[1], true)
                                       : object ? makeBox([0, 0, 0], [1, 1, 1], true) : makeBox(where(), where(), false)),
        getXPosControl: () => tx[0], getYPosControl: () => tx[1], getZPosControl: () => tx[2],
        getXRotControl: () => rx[0], getYRotControl: () => rx[1], getZRotControl: () => rx[2],
        getScaleControl: () => channel("Scale", 1), getXScaleControl: () => channel("XScale", 1),
        getYScaleControl: () => channel("YScale", 1), getZScaleControl: () => channel("ZScale", 1),
        getPropertyList: () => props.slice(),
        findProperty: (n) => props.find((p) => p.getName() === n) || null,
    };
    if (inheritsFrom(cls, "DzCamera")) {
        node.isViewCamera = () => !!s.view;
        node.aimAt = (v) => { state.aim = [v.x, v.y, v.z]; };
        node.frame = (box, aspect) => {
            const c = box.getCenter();
            state.frame = {min: [box.min.x, box.min.y, box.min.z], max: [box.max.x, box.max.y, box.max.z], aspect};
            node.setWSPos(vec([c.x, c.y, c.z + 100]));
        };
    }
    for (const c of s.children || []) {
        children.push(makeNode(c, node));
    }
    return node;
}

const parentCalls = [];
function hang(child, parent) {
    const old = child._state.parent;
    if (old) {
        old._children.splice(old._children.indexOf(child), 1);
    }
    child._state.parent = parent;
    if (parent) {
        parent._children.push(child);
    }
}

function addTree(node) {
    all.push(node);
    node._children.forEach(addTree);
}

function descendants(node) {
    const out = [];
    for (const c of node.getNodeChildren(false)) {
        out.push(c, ...descendants(c));
    }
    return out;
}

((spec.scene || {}).nodes || []).forEach((n) => addTree(makeNode(n, null)));
primary = all.find((n) => n.isSelected()) || null;
// getNodeList() gives the roots in scene order but not necessarily children after their parents: list the roots
// first and the other nodes reversed, so the script must build the tree from parent and child links
const nodeList = all.filter((n) => !n.getNodeParent()).concat(all.filter((n) => n.getNodeParent()).reverse());

const undo = [];
const saved = [];
const printed = [];
const loads = [];
const renders = [];
let events = 0;
const view = spec.viewport || {};
const settings = Object.assign({}, spec.settings || {});
const content = spec.content || {dirs: [], loads: {}};
const render = spec.render || {};

// rule M17: a DzTimer fires during doRender() (Daz Studio's nested event loop; measured in DS 6.26,
// tests/daz/probe_render_stop.dsa): the render runs `render.ticks` rounds of the running timers; round `render.stopAt`
// first writes `render.stopFile`, as the server would. A render killed while it runs returns false and, as Iray does,
// still writes its file unless `render.killedNoFile`.
const timers = [];
const timerLog = {made: 0, started: 0, stopped: 0, kills: 0};
let renderingNow = false;
let killAsked = false;
class DzTimer {
    constructor() {
        this.interval = 0;
        this.active = false;
        this._handlers = [];
        timers.push(this);
        timerLog.made++;
    }
    start(msec) {
        if (msec !== undefined) {
            this.interval = msec;
        }
        this.active = true;
        timerLog.started++;
    }
    stop() {
        this.active = false;
        timerLog.stopped++;
    }
}
// DzApp's infoMessage signal (rule M21): during a render the stub sends `render.says`, one list of lines per round
const listening = [];
const progress = [];  // what progress.json held after each round
function connect(sender, signal, fn) {
    if (typeof fn === "function" && sender === sandbox.App && signal === "infoMessage(QString)") {
        if (render.noSignal) {
            throw new TypeError("connect requires a signal");
        }
        listening.push(fn);
        return;
    }
    if (!(sender instanceof DzTimer) || signal !== "timeout()" || typeof fn !== "function") {
        throw new Error("stub: connect(<DzTimer>, \"timeout()\", <function>) or connect(App, \"infoMessage(QString)\", " +
                        "<function>) only");
    }
    sender._handlers.push(fn);
}
function disconnect(sender, signal, fn) {
    const at = listening.indexOf(fn);
    if (sender !== sandbox.App || signal !== "infoMessage(QString)" || at < 0) {
        throw new Error("stub: disconnect(App, \"infoMessage(QString)\", <a connected function>) only");
    }
    listening.splice(at, 1);
}

function slash(p) {
    return String(p).replace(/\\/g, "/");
}

// the viewport looks through a scene camera named in the case, else through its own view camera
const viewCamera = makeNode({name: "PerspectiveView", label: "Perspective View", cls: "DzBasicCamera", view: true,
                             pos: [0, 150, 400], rot: [-10, 0, 0]}, null);
let viewportCamera = view.camera ? all.find((n) => n.getName() === view.camera) : viewCamera;

// format: Qt's number of the pixel format; 4 is RGB32
function makeImage(width, height, color, isNull, format = 4) {
    return {
        width: width, height: height, isNull: () => !!isNull, format: format,
        copy: () => makeImage(width, height, color, isNull, format),
        reinterpretAsFormat(other) {
            this.format = format = other;
            return true;
        },
        pixelColor: (x, y) => {
            if (x < 0 || y < 0 || x >= width || y >= height) {
                throw new Error("stub: pixel " + x + "," + y + " outside " + width + "x" + height);
            }
            return {red: color[0], green: color[1], blue: color[2]};
        },
        smoothScale: (w, h) => makeImage(w, h, color, false, format),
        save: (file, type, quality) => {
            fs.writeFileSync(file, "stub image");
            saved.push({path: file, format: type, quality: quality === undefined ? null : quality, width, height,
                        pixels: format});
            return true;
        },
    };
}

class Image {
    load(file) {
        // a "render" the stub wrote: {"width": w, "height": h}
        try {
            const size = JSON.parse(fs.readFileSync(file, "utf8"));
            Object.assign(this, makeImage(size.width, size.height, [128, 128, 128], false));
            return true;
        } catch (e) {
            return false;
        }
    }
}

class Color {
    constructor(r, g, b) {
        Object.assign(this, {red: r, green: g, blue: b, _color: true});
    }
}

class Size {
    constructor(w, h) {
        this.width = w;
        this.height = h;
    }
}

// a file another program has open (the case's `held`: paths), and one with the read-only mark
function isHeld(file) {
    return (spec.held || []).some((h) => path.resolve(h) === path.resolve(file));
}
function writable(file) {
    try {
        fs.accessSync(file, fs.constants.W_OK);
        return true;
    } catch (e) {
        return false;
    }
}

class DzFile {
    constructor(file) {
        this.path = file;
    }
    open(mode) {
        if (mode === DzFile.WriteOnly) {
            fs.writeFileSync(this.path, "");
        }
        return fs.existsSync(this.path);
    }
    read() {
        const text = fs.readFileSync(this.path, "latin1");
        return spec.diskFull ? text.slice(0, -10) : text;  // `diskFull`: a write that did not go through
    }
    write(text) {
        for (let i = 0; i < text.length; i++) {
            if (text.charCodeAt(i) > 0xff) {
                throw new Error("stub: DzFile writes Latin-1, got U+" + text.charCodeAt(i).toString(16));
            }
        }
        fs.appendFileSync(this.path, Buffer.from(text, "latin1"));
    }
    close() {}
    remove() {
        if (!fs.existsSync(this.path) || isHeld(this.path) || !writable(this.path)) {
            return false;
        }
        fs.unlinkSync(this.path);
        return true;
    }
}
DzFile.ReadOnly = 1;
DzFile.WriteOnly = 2;

class DzFileInfo {
    constructor(file) {
        this.file = slash(file);
    }
    exists() {
        return fs.existsSync(this.file);
    }
    path() {
        return slash(path.dirname(this.file));
    }
    size() {
        return fs.existsSync(this.file) ? fs.statSync(this.file).size : 0;
    }
    isWritable() {
        return writable(this.file);
    }
    lastModified() {  // a Date, as QFileInfo's QDateTime arrives in DAZ Script
        return new Date(fs.existsSync(this.file) ? fs.statSync(this.file).mtimeMs : 0);
    }
}

class DzDir {
    constructor(dir) {
        this.dir = slash(dir);
    }
    exists() {
        return fs.existsSync(this.dir) && fs.statSync(this.dir).isDirectory();
    }
    rename(from, to) {  // QDir::rename: names in this folder; an existing file is not replaced
        if (fs.existsSync(path.join(this.dir, to)) || isHeld(path.join(this.dir, from)) ||
            (spec.noRename || []).includes(from)) {
            return false;
        }
        fs.renameSync(path.join(this.dir, from), path.join(this.dir, to));
        return true;
    }
    mkpath(dir) {
        fs.mkdirSync(dir, {recursive: true});
        return true;
    }
    // QDir::entryList(nameFilters, filters): names only; "." and ".." only without NoDotAndDotDot (Qt's flags)
    entryList(filters, flags) {
        if (!Array.isArray(filters) || typeof flags !== "number") {
            throw new Error("stub: entryList(nameFilters, filters)");
        }
        const match = (n) => filters.some((f) => new RegExp("^" + f.replace(/[.+^${}()|[\]\\]/g, "\\$&")
            .replace(/\*/g, ".*").replace(/\?/g, ".") + "$", "i").test(n));
        const out = (flags & DzDir.Dirs) && !(flags & DzDir.NoDotAndDotDot) ? [".", ".."] : [];
        for (const n of fs.existsSync(this.dir) ? fs.readdirSync(this.dir) : []) {
            const isDir = fs.statSync(path.join(this.dir, n)).isDirectory();
            if (match(n) && ((isDir && flags & DzDir.Dirs) || (!isDir && flags & DzDir.Files))) {
                out.push(n);
            }
        }
        return out;
    }
}
Object.assign(DzDir, {Dirs: 0x001, Files: 0x002, NoDotAndDotDot: 0x1000});

// the transfer's dbb_export.js (plan item 5a), as the case's `bridge` says: {groups: [{key, count}], shapes:
// [{key, count, morphs, bytes, helpers}], result: {ok, objects, warnings}, throws: "message", version: both modules'
// PLUGIN_VERSION (default: the plugin's, null: none)}.
// exportPackage writes a manifest and one object file per object.
const bridgeSpec = spec.bridge || {};
const bridgeCalls = [];
const cursor = [];
let busyCursor = false;
// the transfer's modules both have PLUGIN_VERSION (dbb_export.js and dbb_import.js)
function withVersion(module) {
    const version = "version" in bridgeSpec ? bridgeSpec.version : spec.job.pluginVersion;
    if (version !== null) {
        module.PLUGIN_VERSION = version;
    }
    return module;
}
const bridgeModule = withVersion({
    FORMAT_VERSION: "0.11",
    sliderGroups: (nodes) => {
        bridgeCalls.push({call: "sliderGroups", nodes: nodes.map((n) => n.getName())});
        return (bridgeSpec.groups || []).map((g) => Object.assign({}, g));
    },
    // keys like "/Actor/Head/Face"
    shapeGroups: (nodes) => {
        bridgeCalls.push({call: "shapeGroups", nodes: nodes.map((n) => n.getName())});
        return (bridgeSpec.shapes || []).map((g) => Object.assign({}, g));
    },
    exportPackage: (opts) => {
        bridgeCalls.push({call: "exportPackage", folder: opts.folder, nodes: opts.nodes.map((n) => n.getName()),
                          morphs: opts.morphs, activeMorphs: opts.activeMorphs, hd: opts.hd, sliders: opts.sliders,
                          animation: "animation" in opts ? opts.animation : "absent",
                          simulation: "simulation" in opts ? opts.simulation : "absent",
                          simulate: "simulate" in opts ? opts.simulate : "absent", busyCursor: busyCursor,
                          poseOnly: "poseOnly" in opts ? opts.poseOnly : "absent",
                          slidersOnly: "slidersOnly" in opts ? opts.slidersOnly : "absent",
                          allCameras: "allCameras" in opts ? opts.allCameras : "absent",
                          allLights: "allLights" in opts ? opts.allLights : "absent"});
        if (bridgeSpec.throws) {
            throw new Error(bridgeSpec.throws);
        }
        const r = bridgeSpec.result || {ok: true, objects: [], warnings: []};
        if (r.ok) {
            fs.mkdirSync(path.join(opts.folder, "objects"), {recursive: true});
            fs.writeFileSync(path.join(opts.folder, "manifest.json"), "x".repeat(1000));
            for (const o of r.objects) {
                fs.writeFileSync(path.join(opts.folder, "objects", o.id + ".json"), "x".repeat(o.bytes || 0));
            }
        }
        return {ok: r.ok, folder: opts.folder, objects: r.objects.map((o) => {
            const {bytes, ...row} = o;
            return row;
        }), warnings: r.warnings || [], timings: {total: 1}, animation: r.animation || null,
                simulation: r.simulation || null, cameras: r.cameras || [], lights: r.lights || [],
                groups: r.groups || [], instances: r.instances || []};
    },
});

// the transfer's dbb_import.js (plan item 5b), as the case's `bridge.load` says: {result: <what loadOrPutBack loaded,
// laid over a load of nothing>, readError: "message" (readManifest throws it)}. readManifest returns the file's JSON;
// loadOrPutBack returns `result` with put_back and records the undo stack it found. What the real one puts back after
// a failure is checked in Daz Studio (tests/daz/failed_load.dsa).
const loadSpec = bridgeSpec.load || {};
// Daz Studio's timeline (`timeline`, above). `load.timeline` makes the stub loader set it as the transfer's plan
// item 10.2 does ({step, anim: [start, end], play, time}).
class DzTimeRange {
    constructor(start, end) {
        this.start = start;
        this.end = end;
    }
}
const importModule = withVersion({
    FORMAT_VERSION: "0.11",
    readManifest: (file) => {
        bridgeCalls.push({call: "readManifest", file: file});
        if (loadSpec.readError) {
            throw new Error(loadSpec.readError);
        }
        return JSON.parse(fs.readFileSync(file, "utf8"));
    },
    loadOrPutBack: (opts) => {
        undo.push("hold");
        bridgeCalls.push({call: "loadOrPutBack", manifest: opts.manifest, figure: opts.figure ? opts.figure.getName() : null,
                          morphs: opts.morphs, shape: "shape" in opts ? opts.shape : "absent", pose: opts.pose,
                          maps: opts.maps, clothing: opts.clothing,
                          cameras: "cameras" in opts ? opts.cameras : "absent",
                          camera: "camera" in opts ? opts.camera : "absent", busyCursor: busyCursor, undo: undo.slice()});
        if (loadSpec.timeline) {
            Object.assign(timeline, JSON.parse(JSON.stringify(loadSpec.timeline)));
        }
        // what the loader's showCamera changes outside the undo history (its plan item 19.3), as `load.show`
        // says: {camera: <node name>, size: [w, h], aspect: [w, h]}
        const show = loadSpec.show;
        if (show && opts.camera !== false) {
            if (show.camera) {
                viewportCamera = all.find((n) => n.getName() === show.camera);
            }
            constrainProp.setBoolValue(false);
            options.isAspectConstrained = false;
            if (show.size) {
                options.imageSize = new Size(show.size[0], show.size[1]);
            }
            if (show.aspect) {
                options.setAspectRatio(show.aspect[0], show.aspect[1]);
            }
        }
        const r = Object.assign({ok: true, morphs: [], shapes: [], poses: [], maps: [], clothing: [], cameras: [],
                                 warnings: [], failures: [], timeline: null, scene: {}, put_back: null},
                                JSON.parse(JSON.stringify(loadSpec.result || {})));
        if (r.ok) {
            undo.push(opts.undo || "Load from Blender");
        } else {
            undo.push("cancel");
            r.put_back = {problems: []};
        }
        return r;
    },
    failureText: (r) => "the loader says: " + r.failures.join("; "),
});

// DzFileIOSettings: keys in order with a value type (measured in DS 6.26: 0 text, 1 integer, 2 boolean, 3 number);
// a setter of another type changes the key's type, as DzSettings does
class DzFileIOSettings {
    constructor() {
        this._values = new Map();
    }
    _set(key, type, value) {
        this._values.set(key, [type, value]);
    }
    getNumValues() { return this._values.size; }
    getKey(i) { return [...this._values.keys()][i]; }
    getValueType(i) { return [...this._values.values()][i][0]; }
    setStringValue(k, v) {
        if (typeof v !== "string") { throw new Error("stub: setStringValue(" + k + ") takes a string"); }
        this._set(k, 0, v);
    }
    setIntValue(k, v) {
        if (typeof v !== "number" || v % 1 !== 0) { throw new Error("stub: setIntValue(" + k + ") takes an integer"); }
        this._set(k, 1, v);
    }
    setBoolValue(k, v) {
        if (typeof v !== "boolean") { throw new Error("stub: setBoolValue(" + k + ") takes a boolean"); }
        this._set(k, 2, v);
    }
    setFloatValue(k, v) {
        if (typeof v !== "number") { throw new Error("stub: setFloatValue(" + k + ") takes a number"); }
        this._set(k, 3, v);
    }
    toObject() {
        return Object.fromEntries([...this._values].map(([k, [, v]]) => [k, v]));
    }
}

// Part of the exporters' default options measured in DS 6.26 (2026-12-07), with their types
const EXPORT_DEFAULTS = {
    DzObjExporter: [["Preset", 0, "Bryce (1 unit = 8ft)"], ["Scale", 3, 1], ["LatAxis", 0, "X"], ["VertAxis", 0, "Y"],
                    ["DepthAxis", 0, "Z"], ["IgnoreInvisible", 2, true], ["WriteVN", 2, false],
                    ["CollectMaps", 2, false], ["WriteMtllib", 2, true], ["SelectedOnly", 2, false],
                    ["PrimaryRootOnly", 2, false], ["SelectedRootsOnly", 2, true], ["IncludeParented", 2, false],
                    ["FloatPrecision", 1, 8], ["RunSilent", 1, 0]],
    DzFbxExporter: [["Format", 0, "FBX 2012 -- Binary"], ["Author", 0, "someone"], ["IncludeSelectedOnly", 2, false],
                    ["IncludeVisibleOnly", 2, false], ["IncludeFigures", 2, true], ["IncludeProps", 2, false],
                    ["IncludeMorphs", 2, false], ["EmbedTextures", 2, true], ["CollectTextures", 2, true],
                    ["GenerateMayaHelperScript", 2, false], ["RunSilent", 1, 0]],
};
const exportSpec = spec.export || {};
const saveSpec = spec.save || {};
const saves = [];
const removed = [];
let sceneFile = (spec.scene || {}).file || "";
let dirty = !!(spec.scene || {}).needsSave;
const exported = [];

function makeExporter(cls) {
    return {
        className: () => cls,
        getDefaultOptions: (s) => {
            if (!(s instanceof DzFileIOSettings)) { throw new Error("stub: getDefaultOptions takes DzFileIOSettings"); }
            for (const [k, t, v] of EXPORT_DEFAULTS[cls]) { s._set(k, t, v); }
        },
        // writes the file (and an OBJ's .mtl), records what it was given; exportSpec.error: the error it returns
        writeFile: (file, s) => {
            const values = s.toObject();
            exported.push({cls, file, options: values, selected: all.filter((n) => n.isSelected()).map((n) => n.getName()),
                          primary: primary ? primary.getName() : null});
            if (exportSpec.error) { return exportSpec.error; }
            if (values.RunSilent !== 1) { throw new Error("stub: an exporter without RunSilent shows a dialog"); }
            fs.writeFileSync(file, cls + " " + exported.length);
            if (cls === "DzObjExporter" && values.WriteMtllib !== false) {
                fs.writeFileSync(file.replace(/\.[^./]+$/, ".mtl"), "mtl " + exported.length);
            }
            return 0;
        },
    };
}

class DzAppSettings {
    getStringValue(key, def) {
        return key in settings ? settings[key] : def;
    }
    setStringValue(key, value) {
        if (typeof value !== "string") {
            throw new Error("stub: setStringValue takes a string");
        }
        settings[key] = value;
    }
    removeValue(key) {
        delete settings[key];
    }
}

// Iray's environment node as DS 6.26 makes it (measured 2026-12-07): it names itself, and its map is a float property
// with a map (setValue(path) would break it)
function environmentProps(s) {
    return [{name: "Environment Mode", cls: "DzEnumProperty", value: 0,
             items: ["Dome and Scene", "Dome Only", "Sun-Sky Only", "Scene Only"]},
            {name: "Environment Map", value: 2, max: 10000, map: s.map || null, refuses: !!s.refuses},
            {name: "Environment Intensity", value: 1, max: 10000},
            {name: "Dome Rotation", value: 0, max: 360, clamped: true},
            {name: "Draw Dome", cls: "DzBoolProperty", value: 0},
            {name: "SS Sun Direction", cls: "DzNodeProperty", target: s.sun}];
}

function created(cls) {
    if (cls === "DzEnvironmentNode") {
        return makeNode({cls: cls, name: "Environment Options", props: environmentProps(spec.environment || {})}, null);
    }
    if (cls === "DzTonemapperNode") {
        return makeNode({cls: cls, name: "Tonemapper Options", props: []}, null);
    }
    // photometric lights: measured property names (DS 6.26)
    const props = cls === "DzSpotLight" || cls === "DzPointLight"
        ? [{name: "Photometric Mode", cls: "DzBoolProperty", value: 0}, {name: "Flux", value: 1500, max: 1e9}]
        : cls === "DzDistantLight" ? [{name: "Intensity", value: 1}]
        : cls === "DzNode" ? [] : [{name: "Focal Length", value: 65, max: 1e4}];
    return makeNode({cls: cls, props: props}, null);  // a node made by script has no name (measured)
}

const options = Object.assign({renderImgToId: 1, renderImgFilename: "C:/Render Library/.png", renderViewport: true,
                               isAspectConstrained: true, isCurrentFrameRender: true, aspectWidth: 16, aspectHeight: 9,
                               renderType: 2},
                              render.options || {});
options.imageSize = new Size(...(render.size || [1920, 1080]));
// DzRenderOptions: aspectWidth and aspectHeight are read-only, set with setAspectRatio (SDK)
Object.defineProperty(options, "setAspectRatio", {enumerable: false, value: (w, h) => {
    if (typeof w !== "number" || typeof h !== "number") {
        throw new Error("stub: setAspectRatio(" + w + ", " + h + ")");
    }
    options.aspectWidth = w;
    options.aspectHeight = h;
}});
const optionsBefore = JSON.stringify(options);
// General Render's Constrain Proportions (the loader's showCamera turns it off); `render.constrain`
const constrainProp = makeProp({name: "Constrain Proportions", cls: "DzBoolProperty",
                                value: render.constrain === false ? 0 : 1});
const generalRender = {getName: () => "General Render", getPropertyList: () => [constrainProp],
                       findProperty: (n) => (n === "Constrain Proportions" ? constrainProp : null)};
const rendererLog = [];  // setActiveRenderer calls, by name

class DzRenderOptions {
    copyFrom(o) {
        for (const k of Object.keys(o)) {
            this[k] = k === "imageSize" ? new Size(o.imageSize.width, o.imageSize.height) : o[k];
        }
    }
}
DzRenderOptions.DirectToFile = 2;

const maxTime = makeProp({name: "Max Time", label: "Max Time (secs)", cls: "DzIntProperty",
                          value: render.maxTime === undefined ? 7200 : render.maxTime, max: 1e9});
const holder = {getPropertyList: () => (render.noMaxTime ? [] : [maxTime])};

const sandbox = {
    getArguments: () => [spec.job],
    print: (...a) => printed.push(a.join(" ")),
    processEvents: () => { events++; },
    setBusyCursor: () => { cursor.push("set"); busyCursor = true; },
    clearBusyCursor: () => { cursor.push("clear"); busyCursor = false; },
    // DAZ Script's CommonJS require(): only the exporter and loader, and only from a file that exists
    require: (file) => {
        const which = /\/(dbb_export|dbb_import)\.js$/.exec(file);
        if (!which || !fs.existsSync(file)) {
            throw new Error("stub: require " + file);
        }
        bridgeCalls.push({call: "require", file: file});
        return which[1] === "dbb_export" ? bridgeModule : importModule;
    },
    DzFile, DzFileInfo, DzDir, DzAppSettings, DzRenderOptions, DzFileIOSettings, Image, Color, Size, DzTimer, connect, disconnect,
    // `environment.noClass`: a Daz Studio whose scripts cannot make the node
    DzEnvironmentNode: (spec.environment || {}).noClass ? undefined : function () { return created("DzEnvironmentNode"); },
    // `tonemapper.noClass`: a Daz Studio whose scripts cannot make Iray's Tonemapper Options node
    DzTonemapperNode: (spec.tonemapper || {}).noClass ? undefined : function () { return created("DzTonemapperNode"); },
    DzNode: function () { return created("DzNode"); },
    DzBasicCamera: function () { return created("DzBasicCamera"); },
    DzSpotLight: function () { return created("DzSpotLight"); },
    DzPointLight: function () { return created("DzPointLight"); },
    DzDistantLight: function () { return created("DzDistantLight"); },
    UndoStack: {beginHold: () => undo.push("hold"), accept: (caption) => undo.push(caption),
                cancel: () => undo.push("cancel"), drop: () => undo.push("drop")},
    App: {
        getAssetMgr: () => ({getAssetUriForNode: (n) => n._spec.asset || ""}),
        getDocumentsPath: () => spec.documents || "C:/Users/u/Documents/DAZ 3D/Studio6",
        getContentMgr: () => ({
            getNumContentDirectories: () => content.dirs.length,
            getContentDirectoryPath: (i) => content.dirs[i],
            findFile: (rel) => {
                for (const d of content.dirs) {
                    if (fs.existsSync(d + rel)) {
                        return slash(path.resolve(d + rel));  // Daz Studio resolves "..", as measured
                    }
                }
                return "";
            },
            getRelativePaths: (abs, useImport) => content.dirs.filter((d) => slash(abs).startsWith(slash(d) + "/"))
                .map((d) => slash(abs).slice(slash(d).length)),
            openNativeFile: (file, merge) => {
                const load = (content.loads || {})[file] || {ok: false};
                loads.push({file: file, merge: merge, selection: primary ? primary.getName() : null,
                            selected: all.filter((n) => n.isSelected()).map((n) => n.getName()),
                            settings: Object.assign({}, settings), hold: undo[undo.length - 1] === "hold"});
                for (const s of load.nodes || []) {
                    const parent = load.parent === "selection" ? primary : null;
                    const node = makeNode(s, parent);
                    if (parent) {
                        parent._children.push(node);
                    }
                    addTree(node);
                    nodeList.push(...[node].concat(descendants(node)));
                }
                for (const [name, value] of Object.entries(load.apply || {})) {
                    primary._props.find((p) => p.getName() === name).setValue(value);
                }
                // a character preset may swap add-ons (seen live: Ty for Genesis 9 replaces the eyebrows)
                for (const name of load.remove || []) {
                    const gone = nodeList.find((n) => n.getName() === name);
                    const drop = new Set([gone].concat(descendants(gone)));
                    const parent = gone.getNodeParent();
                    if (parent) {
                        parent._children.splice(parent._children.indexOf(gone), 1);
                    }
                    nodeList.splice(0, nodeList.length, ...nodeList.filter((n) => !drop.has(n)));
                }
                return !!load.ok;
            },
        }),
        getExportMgr: () => ({
            findExporterByClassName: (cls) => (exportSpec.missing === cls || !EXPORT_DEFAULTS[cls] ? null : makeExporter(cls)),
        }),
        getRenderMgr: () => ({
            // a renderer keeps its name: what a script holds is the renderer, not "the active one"
            getActiveRenderer: () => (render.renderer === null ? null
                : {getName: ((name) => () => name)(render.renderer || "NVIDIA Iray"),
                   className: () => render.rendererClass || "DzIrayRenderer",
                   inherits: (c) => c === (render.rendererClass || "DzIrayRenderer"),
                   isRendering: () => renderingNow,
                   killRender: () => {  // measured: harmless when nothing renders
                       timerLog.kills++;
                       killAsked = killAsked || renderingNow;
                   }}),
            setActiveRenderer: (r) => {
                rendererLog.push(r.getName());
                render.renderer = r.getName();
            },
            isRendering: () => !!render.rendering,
            getRenderElementObjects: () => [{getPropertyList: () => []}, holder, generalRender],
            getRenderOptions: () => options,
            doRender: (o) => {
                const size = o.renderViewport ? [view.width || 0, view.height || 0] : [o.imageSize.width, o.imageSize.height];
                renders.push({to: o.renderImgToId, file: o.renderImgFilename, current: o.isCurrentFrameRender,
                              viewport: o.renderViewport, size: size, maxTime: maxTime.getValue(),
                              camera: viewportCamera.getName(), live: o === options});
                renderingNow = true;
                for (let i = 0; i < (render.ticks || 0) && !killAsked; i++) {
                    if (render.stopAt === i) {
                        fs.writeFileSync(render.stopFile, "");
                    }
                    timers.filter((t) => t.active).forEach((t) => t._handlers.forEach((fn) => fn()));
                    ((render.says || [])[i] || []).forEach((line) => listening.forEach((fn) => fn(line)));
                    const told = spec.job.resultsDir + "/progress.json";
                    progress.push(fs.existsSync(told) ? JSON.parse(fs.readFileSync(told, "utf8")) : null);
                }
                renderingNow = false;
                if (killAsked) {
                    if (!render.killedNoFile) {
                        fs.writeFileSync(o.renderImgFilename, JSON.stringify({width: size[0], height: size[1]}));
                    }
                    return false;
                }
                if (render.fail) {
                    return false;
                }
                fs.writeFileSync(o.renderImgFilename, JSON.stringify({width: size[0], height: size[1]}));
                return true;
            },
        }),
    },
    Scene: {
        getNodeList: () => nodeList.slice(),
        findNodeByElementID: (id) => all.find((n) => n.elementID === id) || null,
        getSelectedNodeList: () => all.filter((n) => n.isSelected()),
        getPrimarySelection: () => primary,
        setPrimarySelection: (n) => { primary = n; },
        selectAllNodes: (on) => { all.forEach((n) => n.select(on)); primary = on ? primary : null; },
        addNode: (n) => { addTree(n); nodeList.push(n); },
        getFilename: () => sceneFile,
        needsSave: () => dirty,
        // Save As (SDK): writes the scene with its thumbnail and tooltip pictures (measured), `file` is the scene's file
        saveScene: (file) => {
            if (typeof file !== "string" || !file) { throw new Error("stub: saveScene without a file shows a dialog"); }
            saves.push(file);
            if (saveSpec.error) { return saveSpec.error; }
            for (const f of [file, file + ".png", file.replace(/\.duf$/i, "") + ".tip.png"]) {
                fs.writeFileSync(f, "saved " + saves.length);
            }
            sceneFile = file;
            dirty = false;
            return 0;
        },
        // removes the node with everything parented to it (measured); `remove.fail`: it reports a failure
        removeNode: (n) => {
            removed.push(pathOf(n));
            if ((spec.remove || {}).fail) { return false; }
            const drop = new Set([n].concat(descendants(n)));
            const parent = n.getNodeParent();
            if (parent) { parent._children.splice(parent._children.indexOf(n), 1); }
            nodeList.splice(0, nodeList.length, ...nodeList.filter((x) => !drop.has(x)));
            all.splice(0, all.length, ...all.filter((x) => !drop.has(x)));
            if (primary && drop.has(primary)) { primary = null; }
            return true;
        },
        getFrame: () => timeline.time / timeline.step,
        getTimeStep: () => timeline.step,
        setTimeStep: (s) => { timeline.step = s; },
        getAnimRange: () => new DzTimeRange(timeline.anim[0], timeline.anim[1]),
        setAnimRange: (r) => { timeline.anim = [r.start, r.end]; timelineCalls.push(["anim", r.start, r.end]); },
        getPlayRange: () => new DzTimeRange(timeline.play[0], timeline.play[1]),
        // measured: the play range stays within the animation range (setPlayRange(0-89) alone gave 0-30)
        setPlayRange: (r) => {
            timeline.play = [Math.max(r.start, timeline.anim[0]), Math.min(r.end, timeline.anim[1])];
            timelineCalls.push(["play", r.start, r.end]);
        },
        getTime: () => timeline.time,
        setTime: (t) => { timeline.time = t; allProps.forEach((p) => p._sync()); },
    },
    DzTimeRange: DzTimeRange,
    MainWindow: {
        getViewportMgr: () => ({
            getActiveViewport: () => (view.none ? null : {
                get3DViewport: () => ({
                    width: view.width || 0, height: view.height || 0,
                    captureImage: () => makeImage(view.width || 0, view.height || 0, view.color || [0, 0, 0], view.isNull,
                                                   view.pixels),
                    getCamera: () => viewportCamera,
                    setCamera: (c) => { viewportCamera = c; },
                    getUserDrawStyle: () => view.style || "Texture Shaded",
                }),
            }),
        }),
    },
};
vm.createContext(sandbox);
// DAZ Script 6.25+ gives every object className() and inherits(), plain ones too (SDK docs, class Object); DS 6.26
// also has getter-only accessors named after Qt signals on Object.prototype ("selected" seen live, 2026-12-05), so
// assigning those keys to a plain object does nothing; "code" and "message" stand in for names that other plugins'
// classes may add
vm.runInContext(`for (const [name, value] of [
    ["className", function () { return Array.isArray(this) ? "Array" : "Object"; }],
    ["inherits", function (c) { return c === "Object"; }]]) {
    Object.defineProperty(Object.prototype, name, {value, writable: true, configurable: true});
}
for (const name of ["selected", "code", "message"]) {
    Object.defineProperty(Object.prototype, name, {get() { return undefined; }, configurable: true});
}`, sandbox);
vm.runInContext(fs.readFileSync(scriptPath, "latin1"), sandbox, {filename: scriptPath});
const written = fs.readFileSync(spec.job.outFile);
for (const byte of written) {
    if (byte > 0x7e || (byte < 0x20 && byte !== 0x0a)) {
        throw new Error("stub: the result file is not printable ASCII");
    }
}

function pathOf(n) {
    const names = [];
    for (let x = n; x; x = x.getNodeParent()) {
        names.unshift(x.getName());
    }
    return names.join("/");
}

const state = all.filter((n) => !n.inherits("DzBone")).map((n) => {
    const props = {};
    for (const p of n._props) {
        props[p.getName()] = propValue(p);
    }
    const object = n.getObject();
    const mods = {};  // modifier properties by "<modifier>/<name>" (Genesis 9's morph dials are all "Value")
    const keys = {};
    for (let i = 0; object && i < object.getNumModifiers(); i++) {
        const owner = object.getModifier(i).getName();
        for (const p of object.getModifier(i).getPropertyList()) {
            props[p.getName()] = propValue(p);
            mods[owner + "/" + p.getName()] = propValue(p);
            if (p._state.keys) {
                keys[owner + "/" + p.getName()] = p._state.keys.map((k) => [k.time, k.value, k.interp]);
            }
        }
    }
    const maps = {};
    for (const p of n._props.filter((x) => x._spec.map !== undefined)) {
        maps[p.getName()] = p._state.map;
    }
    const channels = [n.getXPosControl(), n.getYPosControl(), n.getZPosControl(),
                      n.getXRotControl(), n.getYRotControl(), n.getZRotControl()];
    for (const p of n._props.concat(channels, ...(object ? [...Array(object.getNumModifiers()).keys()].map(
        (i) => object.getModifier(i).getPropertyList()) : []))) {
        if (p._state.keys) {
            keys[p.getName()] = p._state.keys.map((k) => [k.time, k.value, k.interp]);
        }
    }
    const surfaces = {};  // surface: {property: value (a map: its file)}
    for (const m of object ? object._surfaces : []) {
        surfaces[m.getName()] = {};
        for (const p of m._props) {
            surfaces[m.getName()][p.getName()] = p._spec.map !== undefined || p.inherits("DzImageProperty")
                ? {value: propValue(p), map: p._state.map} : propValue(p);
        }
    }
    const row = {id: n.elementID, path: pathOf(n), label: n.getLabel(), cls: n.className(), selected: n.isSelected(),
                 pos: [0, 1, 2].map((i) => [n.getXPosControl(), n.getYPosControl(), n.getZPosControl()][i]._state.raw),
                 rot: [0, 1, 2].map((i) => [n.getXRotControl(), n.getYRotControl(), n.getZRotControl()][i]._state.raw),
                 props: props, maps: maps, hidden: !n.isVisible()};
    if (n._state.aim) {
        row.aim = n._state.aim;
    }
    if (n._state.frame) {
        row.frame = n._state.frame;
    }
    if (Object.keys(keys).length) {
        row.keys = keys;
    }
    if (Object.keys(mods).length) {
        row.mods = mods;
    }
    if (Object.keys(surfaces).length) {
        row.surfaces = surfaces;
    }
    return row;
});
process.stdout.write(JSON.stringify({
    out: JSON.parse(written.toString("latin1")), undo, saved, printed, state, settings, loads, renders, events,
    viewportCamera: viewportCamera.getName(), maxTime: maxTime.getValue(),
    renderState: {size: [options.imageSize.width, options.imageSize.height],
                  aspect: [options.aspectWidth, options.aspectHeight], constrained: options.isAspectConstrained,
                  constrain: constrainProp.getBoolValue(), type: options.renderType,
                  renderer: render.renderer === undefined ? "NVIDIA Iray" : render.renderer, set: rendererLog},
    optionsChanged: JSON.stringify(options) !== optionsBefore, bridge: bridgeCalls, parentCalls, cursor, timeline, timelineCalls,
    exports: exported, saves, removed, sceneFile, needsSave: dirty, primary: primary ? primary.getName() : null,
    maps: mapCalls, timers: timerLog, progress, listening: listening.length,
}));
