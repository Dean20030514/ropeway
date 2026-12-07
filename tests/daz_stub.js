// Runs daz/plugin/scripts/dbmcp_tools.dsa under Node with stand-ins for the Daz Studio objects it uses, so the tools'
// logic is tested without Daz Studio (tests/test_daz_tools.py). The stand-ins follow the DAZ Script reference of the
// DS 6.26 SDK (class names, inheritance, method names) and what was measured live (tests/daz/); what they cannot show
// is checked live.
//
// usage: node tests/daz_stub.js <script.dsa> <case.json>
//   case: {job: {...}, scene: {nodes: [<node>], file, needsSave}, viewport: {width, height, color, isNull, camera},
//          content: {dirs: [...], loads: {<absolute path>: <load>}}, settings: {key: value}, documents,
//          render: {renderer, maxTime, options: {...}, fail}}
//   <node>: {name, label, id, cls, children, hidden, selected, editor, pos, rot, box, asset, follow, props, object}
//   <prop>: {name, label, cls, value, raw, def, min, max, clamped, erc, items, color, path, map, hidden, locked, alias,
//            broken (setValue throws)}
//   <load>: {ok, nodes: [<node>], parent: "selection" (fitted to the primary selection), apply: {prop: value},
//            remove: [names of nodes the load removes]}
// Prints {"out": <what the script wrote to job.outFile>, "undo": [...], "saved": [...], "printed": [...],
//         "state": <the scene afterwards>, "settings": {...}, "loads": [...], "renders": [...], "events": n,
//         "viewportCamera": name, "maxTime": n}.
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
function makeProp(p) {
    const cls = p.cls || "DzFloatProperty";
    const state = {raw: p.raw === undefined ? (p.value === undefined ? 0 : p.value) : p.raw,
                   color: p.color ? p.color.slice() : null};
    const extra = () => (p.erc === undefined ? (p.value === undefined || p.raw === undefined ? 0 : p.value - p.raw) : p.erc);
    const min = () => p.min || 0;
    const max = () => (p.max === undefined ? 1 : p.max);
    const prop = {
        _spec: p, _state: state,
        className: () => cls, inherits: (c) => inheritsFrom(cls, c),
        getName: () => p.name, getLabel: () => (p.label === undefined ? p.name : p.label), getPath: () => p.path || "",
        getValue: () => (typeof state.raw !== "number" ? state.raw
                         : p.clamped ? Math.min(max(), Math.max(min(), state.raw + extra())) : state.raw + extra()),
        getRawValue: () => state.raw,
        getDefaultValue: () => p.def || 0, getMin: min, getMax: max, isClamped: () => !!p.clamped,
        getStringValue: () => (p.items || [])[state.raw], getBoolValue: () => !!state.raw,
        getNumItems: () => (p.items || []).length, getItem: (i) => (p.items || [])[i],
        getColorValue: () => ({red: state.color[0], green: state.color[1], blue: state.color[2]}),
        isMappable: () => p.map !== undefined,
        getMapValue: () => (p.map ? {getFilename: () => p.map} : null),
        isHidden: () => !!p.hidden, isLocked: () => !!p.locked, isAlias: () => !!p.alias,
        setValue: (v) => {
            if (p.broken) {
                throw new Error("stub: this property fails when set");
            }
            if (typeof v !== "number") {
                throw new Error("stub: setValue(" + JSON.stringify(v) + ") on " + p.name);
            }
            state.raw = v;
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
            state.color = [c.red, c.green, c.blue];
        },
    };
    return prop;
}

function propValue(prop) {
    if (prop.inherits("DzColorProperty")) {
        return prop._state.color;
    }
    return prop._state.raw;
}

// A transform channel: a property named like Daz Studio's own
function channel(name, value) {
    return makeProp({name: name, value: value, min: -100000, max: 100000});
}

const all = [];
let nextId = 1000;
let primary = null;

function makeNode(s, parent) {
    const cls = s.cls || "DzNode";
    const children = [];
    const pos = (s.pos || [0, 0, 0]).slice();
    const rot = (s.rot || [0, 0, 0]).slice();
    const tx = ["XTranslate", "YTranslate", "ZTranslate"].map((n, i) => channel(n, pos[i]));
    const rx = ["XRotate", "YRotate", "ZRotate"].map((n, i) => channel(n, rot[i]));
    const props = (s.props || []).map(makeProp);
    let object = null;
    if (s.object) {
        const o = s.object;
        const modifiers = (o.modifiers || []).map((m) => {
            const mprops = (m.props || []).map(makeProp);
            return {getName: () => m.name, getPropertyList: () => mprops.slice()};
        });
        object = {
            getNumShapes: () => 1, getNumModifiers: () => modifiers.length, getModifier: (i) => modifiers[i],
            getCurrentShape: () => ({
                getNumMaterials: () => o.materials || 0,
                getGeometry: () => ({getNumVertices: () => o.vertices || 0}),
            }),
        };
    }
    const state = {name: s.name === undefined ? "" : s.name, label: s.label, selected: !!s.selected,
                   parent: parent, aim: null, frame: null};
    const where = () => [tx[0]._state.raw, tx[1]._state.raw, tx[2]._state.raw];
    const node = {
        _spec: s, _state: state, _props: props, _children: children, elementID: s.id === undefined ? nextId++ : s.id,
        className: () => cls, inherits: (c) => inheritsFrom(cls, c),
        getName: () => state.name, getLabel: () => (state.label === undefined ? state.name : state.label),
        setName: (n) => { state.name = n; }, setLabel: (l) => { state.label = l; },
        getNodeParent: () => state.parent,
        getNodeChildren: (recurse) => (recurse ? descendants(node) : children.slice()),
        isEditorNode: () => !!s.editor, isVisible: () => !s.hidden, isVisibleInRender: () => !s.hidden,
        isSelected: () => state.selected, select: (on) => { state.selected = !!on; },
        getObject: () => object,
        getAllBones: () => descendants(node).filter((n) => n.inherits("DzBone")),
        getFollowTarget: () => (s.follow ? all.find((n) => n.getName() === s.follow) : null),
        getWSPos: () => vec(where()),
        setWSPos: (v) => { tx[0]._state.raw = v.x; tx[1]._state.raw = v.y; tx[2]._state.raw = v.z; },
        getWSRot: () => ({_rot: [rx[0]._state.raw, rx[1]._state.raw, rx[2]._state.raw]}),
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

function slash(p) {
    return String(p).replace(/\\/g, "/");
}

// the viewport looks through a scene camera named in the case, else through its own view camera
const viewCamera = makeNode({name: "PerspectiveView", label: "Perspective View", cls: "DzBasicCamera", view: true,
                             pos: [0, 150, 400], rot: [-10, 0, 0]}, null);
let viewportCamera = view.camera ? all.find((n) => n.getName() === view.camera) : viewCamera;

function makeImage(width, height, color, isNull) {
    return {
        width: width, height: height, isNull: () => !!isNull,
        pixelColor: (x, y) => {
            if (x < 0 || y < 0 || x >= width || y >= height) {
                throw new Error("stub: pixel " + x + "," + y + " outside " + width + "x" + height);
            }
            return {red: color[0], green: color[1], blue: color[2]};
        },
        smoothScale: (w, h) => makeImage(w, h, color, false),
        save: (file, format, quality) => {
            fs.writeFileSync(file, "stub image");
            saved.push({path: file, format: format, quality: quality === undefined ? null : quality, width, height});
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

class DzFile {
    constructor(file) {
        this.path = file;
    }
    open() {
        fs.writeFileSync(this.path, "");
        return true;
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
}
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
}

class DzDir {
    constructor(dir) {
        this.dir = slash(dir);
    }
    exists() {
        return fs.existsSync(this.dir) && fs.statSync(this.dir).isDirectory();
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

// DazBlenderBridge's dbb_export.js (plan item 5a), as the case's `bridge` says: {groups: [{key, count}], result:
// {ok, objects, warnings}, throws: "message"}. exportPackage writes a manifest and one object file per object.
const bridgeSpec = spec.bridge || {};
const bridgeCalls = [];
const finds = [];
const cursor = [];
let busyCursor = false;
const bridgeModule = {
    FORMAT_VERSION: bridgeSpec.format || "0.10", PLUGIN_VERSION: "0.1.0",
    sliderGroups: (nodes) => {
        bridgeCalls.push({call: "sliderGroups", nodes: nodes.map((n) => n.getName())});
        return (bridgeSpec.groups || []).map((g) => Object.assign({}, g));
    },
    exportPackage: (opts) => {
        bridgeCalls.push({call: "exportPackage", folder: opts.folder, nodes: opts.nodes.map((n) => n.getName()),
                          morphs: opts.morphs, activeMorphs: opts.activeMorphs, hd: opts.hd, sliders: opts.sliders,
                          animation: "animation" in opts ? opts.animation : "absent", busyCursor: busyCursor});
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
        }), warnings: r.warnings || [], timings: {total: 1}, animation: r.animation || null};
    },
};

// DazBlenderBridge's dbb_import.js (plan item 5b), as the case's `bridge.load` says: {result: <loadPackage's result>,
// readError: "message" (readManifest throws it), throws: "message"}. readManifest returns the file's JSON; loadPackage
// returns `result` (default: ok with nothing loaded) and records the undo stack it found.
const loadSpec = bridgeSpec.load || {};
// Daz Studio's timeline in ticks (spec.timeline; a new scene's: 30 fps, frames 0-30, time 0). `load.timeline` makes the
// stub loader set it as DazBlenderBridge's plan item 10.2 does ({step, anim: [start, end], play, time}).
const timeline = Object.assign({step: 160, anim: [0, 4800], play: [0, 4800], time: 0}, spec.timeline || {});
class DzTimeRange {
    constructor(start, end) {
        this.start = start;
        this.end = end;
    }
}
const importModule = {
    FORMAT_VERSION: "0.9",
    readManifest: (file) => {
        bridgeCalls.push({call: "readManifest", file: file});
        if (loadSpec.readError) {
            throw new Error(loadSpec.readError);
        }
        return JSON.parse(fs.readFileSync(file, "utf8"));
    },
    loadPackage: (opts) => {
        bridgeCalls.push({call: "loadPackage", manifest: opts.manifest, figure: opts.figure ? opts.figure.getName() : null,
                          morphs: opts.morphs, pose: opts.pose, maps: opts.maps, clothing: opts.clothing,
                          busyCursor: busyCursor, undo: undo.slice()});
        if (loadSpec.timeline) {
            Object.assign(timeline, JSON.parse(JSON.stringify(loadSpec.timeline)));
        }
        if (loadSpec.throws) {
            throw new Error(loadSpec.throws);
        }
        return JSON.parse(JSON.stringify(loadSpec.result ||
                                         {ok: true, morphs: [], poses: [], maps: [], clothing: [], warnings: []}));
    },
};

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

function created(cls) {
    // photometric lights: measured property names (DS 6.26)
    const props = cls === "DzSpotLight" || cls === "DzPointLight"
        ? [{name: "Photometric Mode", cls: "DzBoolProperty", value: 0}, {name: "Flux", value: 1500, max: 1e9}]
        : cls === "DzDistantLight" ? [{name: "Intensity", value: 1}]
        : cls === "DzNode" ? [] : [{name: "Focal Length", value: 65, max: 1e4}];
    return makeNode({cls: cls, props: props}, null);  // a node made by script has no name (measured)
}

const options = Object.assign({renderImgToId: 1, renderImgFilename: "C:/Render Library/.png", renderViewport: true,
                               isAspectConstrained: true, isCurrentFrameRender: true},
                              render.options || {});
options.imageSize = new Size(...(render.size || [1920, 1080]));
const optionsBefore = JSON.stringify(options);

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
    // DAZ Script's CommonJS require(): only DazBlenderBridge's exporter and loader, and only from a file that exists
    require: (file) => {
        const which = /\/(dbb_export|dbb_import)\.js$/.exec(file);
        if (!which || !fs.existsSync(file)) {
            throw new Error("stub: require " + file);
        }
        bridgeCalls.push({call: "require", file: file});
        return which[1] === "dbb_export" ? bridgeModule : importModule;
    },
    // a static slot in Daz Studio: "NAME=value" strings
    DzProcess: function () {
        return {systemEnvironment: () => Object.entries(spec.env || {}).map(([k, v]) => k + "=" + v)};
    },
    DzFile, DzFileInfo, DzDir, DzAppSettings, DzRenderOptions, Image, Color, Size,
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
            findFile: (rel, dirTypes) => {
                finds.push({path: rel, dirTypes: dirTypes === undefined ? null : dirTypes});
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
        getRenderMgr: () => ({
            getActiveRenderer: () => (render.renderer === null ? null
                : {getName: () => render.renderer || "NVIDIA Iray", className: () => "DzIrayRenderer"}),
            isRendering: () => !!render.rendering,
            getRenderElementObjects: () => [{getPropertyList: () => []}, holder],
            getRenderOptions: () => options,
            doRender: (o) => {
                const size = o.renderViewport ? [view.width || 0, view.height || 0] : [o.imageSize.width, o.imageSize.height];
                renders.push({to: o.renderImgToId, file: o.renderImgFilename, current: o.isCurrentFrameRender,
                              viewport: o.renderViewport, size: size, maxTime: maxTime.getValue(),
                              camera: viewportCamera.getName(), live: o === options});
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
        getFilename: () => (spec.scene || {}).file || "",
        needsSave: () => !!(spec.scene || {}).needsSave,
        getFrame: () => 0,
        getTimeStep: () => timeline.step,
        setTimeStep: (s) => { timeline.step = s; },
        getAnimRange: () => new DzTimeRange(timeline.anim[0], timeline.anim[1]),
        setAnimRange: (r) => { timeline.anim = [r.start, r.end]; },
        getPlayRange: () => new DzTimeRange(timeline.play[0], timeline.play[1]),
        setPlayRange: (r) => { timeline.play = [r.start, r.end]; },
        getTime: () => timeline.time,
        setTime: (t) => { timeline.time = t; },
    },
    DzTimeRange: DzTimeRange,
    MainWindow: {
        getViewportMgr: () => ({
            getActiveViewport: () => (view.none ? null : {
                get3DViewport: () => ({
                    width: view.width || 0, height: view.height || 0,
                    captureImage: () => makeImage(view.width || 0, view.height || 0, view.color || [0, 0, 0], view.isNull),
                    getCamera: () => viewportCamera,
                    setCamera: (c) => { viewportCamera = c; },
                    getUserDrawStyle: () => "Texture Shaded",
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
    for (let i = 0; object && i < object.getNumModifiers(); i++) {
        for (const p of object.getModifier(i).getPropertyList()) {
            props[p.getName()] = propValue(p);
        }
    }
    const row = {id: n.elementID, path: pathOf(n), label: n.getLabel(), cls: n.className(), selected: n.isSelected(),
                 pos: [0, 1, 2].map((i) => [n.getXPosControl(), n.getYPosControl(), n.getZPosControl()][i]._state.raw),
                 rot: [0, 1, 2].map((i) => [n.getXRotControl(), n.getYRotControl(), n.getZRotControl()][i]._state.raw),
                 props: props};
    if (n._state.aim) {
        row.aim = n._state.aim;
    }
    if (n._state.frame) {
        row.frame = n._state.frame;
    }
    return row;
});
process.stdout.write(JSON.stringify({
    out: JSON.parse(written.toString("latin1")), undo, saved, printed, state, settings, loads, renders, events,
    viewportCamera: viewportCamera.getName(), maxTime: maxTime.getValue(),
    optionsChanged: JSON.stringify(options) !== optionsBefore, bridge: bridgeCalls, finds, cursor, timeline,
}));
