// Runs daz/plugin/scripts/dbmcp_tools.dsa under Node with stand-ins for the Daz Studio objects it uses, so the tools'
// logic is tested without Daz Studio (tests/test_daz_tools.py). The stand-ins follow the DAZ Script reference of the
// DS 6.26 SDK (class names, inheritance, method names); what they cannot show is checked live (tests/daz/).
//
// usage: node tests/daz_stub.js <script.dsa> <case.json>
//   case: {job: {...}, scene: {nodes: [<node>], file, needsSave}, viewport: {width, height, color, isNull, camera}}
//   <node>: {name, label, id, cls, children, hidden, selected, editor, pos, box, asset, follow, props, object}
// Prints {"out": <what the script wrote to job.outFile>, "undo": [<captions>], "saved": [<files>], "printed": [...]}.
"use strict";
const fs = require("fs");
const vm = require("vm");

const [scriptPath, casePath] = process.argv.slice(2);
const spec = JSON.parse(fs.readFileSync(casePath, "utf8"));

const ANCESTORS = {
    DzNode: [], DzBone: ["DzNode"], DzSkeleton: ["DzNode"], DzFigure: ["DzSkeleton", "DzNode"],
    DzLegacyFigure: ["DzSkeleton", "DzNode"], DzGroupNode: ["DzNode"], DzCamera: ["DzNode"],
    DzBasicCamera: ["DzCamera", "DzNode"], DzLight: ["DzCamera", "DzNode"],
    DzDistantLight: ["DzLight", "DzCamera", "DzNode"], DzSpotLight: ["DzDistantLight", "DzLight", "DzCamera", "DzNode"],
    DzProperty: [], DzNumericProperty: ["DzProperty"], DzFloatProperty: ["DzNumericProperty", "DzProperty"],
    DzIntProperty: ["DzNumericProperty", "DzProperty"],
    DzEnumProperty: ["DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzBoolProperty: ["DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzColorProperty: ["DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzFloatColorProperty: ["DzColorProperty", "DzIntProperty", "DzNumericProperty", "DzProperty"],
    DzStringProperty: ["DzProperty"],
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

function control(value) {
    return {getValue: () => value};
}

function makeProp(p) {
    const cls = p.cls || "DzFloatProperty";
    const value = p.value === undefined ? 0 : p.value;
    return {
        className: () => cls, inherits: (c) => inheritsFrom(cls, c),
        getName: () => p.name, getLabel: () => (p.label === undefined ? p.name : p.label), getPath: () => p.path || "",
        getValue: () => value, getRawValue: () => (p.raw === undefined ? value : p.raw),
        getDefaultValue: () => p.def || 0, getMin: () => p.min || 0, getMax: () => (p.max === undefined ? 1 : p.max),
        getStringValue: () => (p.items || [])[value], getBoolValue: () => !!value,
        getColorValue: () => ({red: p.color[0], green: p.color[1], blue: p.color[2]}),
        isMappable: () => p.map !== undefined,
        getMapValue: () => (p.map ? {getFilename: () => p.map} : null),
        isHidden: () => !!p.hidden, isLocked: () => !!p.locked, isAlias: () => !!p.alias,
    };
}

const all = [];

function makeNode(s, parent) {
    const cls = s.cls || "DzNode";
    const children = [];
    const props = (s.props || []).map(makeProp);
    let object = null;
    if (s.object) {
        const o = s.object;
        const modifiers = (o.modifiers || []).map((m) => ({
            getName: () => m.name, getPropertyList: () => (m.props || []).map(makeProp),
        }));
        object = {
            getNumShapes: () => 1, getNumModifiers: () => modifiers.length, getModifier: (i) => modifiers[i],
            getCurrentShape: () => ({
                getNumMaterials: () => o.materials || 0,
                getGeometry: () => ({getNumVertices: () => o.vertices || 0}),
            }),
        };
    }
    const node = {
        _spec: s, elementID: s.id,
        className: () => cls, inherits: (c) => inheritsFrom(cls, c),
        getName: () => s.name, getLabel: () => (s.label === undefined ? s.name : s.label),
        getNodeParent: () => parent,
        getNodeChildren: (recurse) => (recurse ? descendants(node) : children.slice()),
        isEditorNode: () => !!s.editor, isVisible: () => !s.hidden, isVisibleInRender: () => !s.hidden,
        isSelected: () => !!s.selected, getObject: () => object,
        getAllBones: () => descendants(node).filter((n) => n.inherits("DzBone")),
        getFollowTarget: () => (s.follow ? all.find((n) => n.getName() === s.follow) : null),
        getWSPos: () => vec(s.pos || [0, 0, 0]),
        getWSBoundingBox: () => ({min: vec((s.box || [[0, 0, 0]])[0]), max: vec((s.box || [0, [1, 1, 1]])[1])}),
        getXPosControl: () => control((s.pos || [0])[0]), getYPosControl: () => control((s.pos || [0, 0])[1]),
        getZPosControl: () => control((s.pos || [0, 0, 0])[2]),
        getXRotControl: () => control(0), getYRotControl: () => control(0), getZRotControl: () => control(0),
        getScaleControl: () => control(1), getXScaleControl: () => control(1), getYScaleControl: () => control(1),
        getZScaleControl: () => control(1),
        getPropertyList: () => props.slice(),
    };
    all.push(node);
    for (const c of s.children || []) {
        children.push(makeNode(c, node));
    }
    return node;
}

function descendants(node) {
    const out = [];
    for (const c of node.getNodeChildren(false)) {
        out.push(c, ...descendants(c));
    }
    return out;
}

((spec.scene || {}).nodes || []).forEach((n) => makeNode(n, null));
// getNodeList() gives the roots in scene order but not necessarily children after their parents: list the roots
// first and the other nodes reversed, so the script must build the tree from parent and child links
const nodeList = all.filter((n) => !n.getNodeParent()).concat(all.filter((n) => n.getNodeParent()).reverse());

const undo = [];
const saved = [];
const printed = [];
const view = spec.viewport || {};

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
        save: (path, format, quality) => {
            fs.writeFileSync(path, "stub image");
            saved.push({path: path, format: format, quality: quality === undefined ? null : quality, width, height});
            return true;
        },
    };
}

class DzFile {
    constructor(path) {
        this.path = path;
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

const sandbox = {
    getArguments: () => [spec.job],
    print: (...a) => printed.push(a.join(" ")),
    DzFile: DzFile,
    UndoStack: {beginHold: () => undo.push("hold"), accept: (caption) => undo.push(caption), cancel: () => undo.push("cancel")},
    App: {getAssetMgr: () => ({getAssetUriForNode: (n) => n._spec.asset || ""})},
    Scene: {
        getNodeList: () => nodeList.slice(),
        findNodeByElementID: (id) => all.find((n) => n.elementID === id) || null,
        getSelectedNodeList: () => all.filter((n) => n.isSelected()),
        getPrimarySelection: () => all.find((n) => n.isSelected()) || null,
        getFilename: () => (spec.scene || {}).file || "",
        needsSave: () => !!(spec.scene || {}).needsSave,
        getFrame: () => 0,
    },
    MainWindow: {
        getViewportMgr: () => ({
            getActiveViewport: () => ({
                get3DViewport: () => ({
                    captureImage: () => makeImage(view.width || 0, view.height || 0, view.color || [0, 0, 0], view.isNull),
                    getCamera: () => ({getName: () => view.camera || "Perspective View",
                                       getLabel: () => view.camera || "Perspective View"}),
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
process.stdout.write(JSON.stringify({out: JSON.parse(written.toString("latin1")), undo, saved, printed}));
