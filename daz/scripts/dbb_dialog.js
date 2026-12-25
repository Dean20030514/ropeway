// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The options dialog of Send to Blender and the settings it keeps (root plan item 80). CommonJS module:
// const dialog = require("./dbb_dialog.js");
// - dialog.saved(dbb, settings, poseOnly): the options the one-click items send with, null before the first OK
// - dialog.build(dbb, settings, startPoseOnly): { dlg, widgets, accept() }: show dlg.exec(); accept() keeps the
//   settings and gives the options (tests set `widgets` and call accept() without showing anything)
// - dialog.openProgress(): Daz's progress window with its Cancel button: { at(text, part), cancelled(), close() };
//   at() gives false once Cancel was pressed (dbb_export.js exportPackage's `progress`)
// dbb: the module dbb_export.js; settings: the DzAppSettings they are kept in.
"use strict";

const POSE_SUFFIX = " Pose";
const SLIDERS_SUFFIX = " Sliders";
const UPDATE_SUFFIX = " Update";
const MOST_ROWS = 9; // a longer list of groups scrolls

// kind: "" the whole object, "pose" a pose update, "sliders" a slider update, "shape" the whole object for the figure
// already in Blender (root plan item 83)
function cleanName(text, kind) {
    const s = String(text).replace(/[\\\/:*?"<>|]+/g, "_").replace(/^\s+|\s+$/g, "");
    return (s || "Scene") + (kind === "sliders" ? SLIDERS_SUFFIX : (kind === "pose" ? POSE_SUFFIX
        : (kind === "shape" ? UPDATE_SUFFIX : "")));
}

function selectedName(kind) {
    const node = Scene.getPrimarySelection();
    return cleanName(node ? node.getLabel() : "Scene", kind);
}

function parseList(text) {
    return String(text).split(/[,;\n]/).map(function (s) { return s.replace(/^\s+|\s+$/g, ""); })
        .filter(function (s) { return s.length > 0; });
}

// {key: true} for the group keys saved one per line under `name`: "slidersOff" the pose control groups unticked last
// time (a group seen for the first time starts ticked), "shapesOn" the shape groups ticked last time (plan item 21.1: a
// shape group starts unticked)
function savedKeys(settings, name) {
    const keys = {};
    String(settings.getStringValue(name, "")).split("\n").forEach(function (k) {
        if (k) { keys[k] = true; }
    });
    return keys;
}

function saveKeys(settings, name, keys) {
    settings.setStringValue(name, Object.keys(keys).filter(function (k) { return keys[k]; }).join("\n"));
}

// a full path, below a drive or a network share
function isFullPath(path) {
    return /^([A-Za-z]:\/|\/\/[^\/]+\/)[^\/]/.test(path);
}

// the folder the packages went into last time, "" before the first OK
function savedParent(settings) {
    const parent = String(settings.getStringValue("folderParent", ""));
    return isFullPath(parent) ? parent : "";
}

// the dialog was accepted at least once (it saves every setting then)
function hasSaved(settings) {
    return savedParent(settings) !== "";
}

function saved(dbb, settings, poseOnly) {
    if (!hasSaved(settings)) {
        return null;
    }
    const off = savedKeys(settings, "slidersOff");
    const animation = settings.getBoolValue("animation", false);
    return { folder: savedParent(settings) + "/" + selectedName(poseOnly ? "pose" : ""),
        morphs: parseList(settings.getStringValue("morphs", "")), activeMorphs: settings.getBoolValue("activeMorphs", false),
        hd: settings.getBoolValue("hd", false),
        sliders: dbb.sliderGroups(null).map(function (g) { return g.key; }).filter(function (k) { return !off[k]; })
            .concat(Object.keys(savedKeys(settings, "shapesOn"))), // one the figures do not have is left out
        animation: animation, simulation: animation && settings.getBoolValue("simulation", true), simulate: false,
        allCameras: !poseOnly && settings.getBoolValue("allCameras", false),
        allLights: !poseOnly && settings.getBoolValue("allLights", false),
        poseOnly: poseOnly, slidersOnly: false, updateFigure: false, updateMaterials: false,
        replaceLook: false, send: settings.getBoolValue("send", true) };
}

function build(dbb, settings, startPoseOnly) {
    const dlg = new DzBasicDialog();
    dlg.caption = "Send to Blender";
    const outer = dlg.getWidget ? dlg.getWidget() : null;
    if (outer) {
        outer.objectName = "RopewaySendToBlender"; // Daz keeps size and place by name; dialogs without one share them
    }

    function checkBox(parent, text, checked) {
        const b = new DzCheckBox(parent);
        b.text = text;
        b.checked = checked;
        return b;
    }

    // ---- what to send
    const poseStart = startPoseOnly === undefined ? settings.getBoolValue("poseOnly", false) : startPoseOnly;
    const whatBox = new DzGroupBox(dlg);
    whatBox.title = "What to send";
    const whatGrid = new DzGridLayout(whatBox);
    function radio(row, text, checked) {
        const b = new DzRadioButton(whatBox);
        b.text = text;
        b.checked = checked;
        whatGrid.addWidget(b, row, 0, 1, 2);
        return b;
    }
    const wholeButton = radio(0, "Everything (shape, materials, pose, and what is fitted to it)", !poseStart);
    // plan item 14.2: the figure is in Blender already, only its pose and animation go (spec/FORMAT.md "Pose
    // updates"); its morphs and sliders still name the rest shape Blender knows it by
    const poseButton = radio(1, "Pose and animation only (the figure is already in Blender; keep the morphs and controls "
        + "below as they were for it)", poseStart);
    // plan item 14.3: the ticked pose control groups added to the figure in Blender (spec/FORMAT.md "Slider updates");
    // not remembered: each top-up is chosen anew
    const slidersButton = radio(2, "Add the ticked pose controls to the figure already in Blender (tick only the groups "
        + "it does not have yet; they must have been at 0 when it was sent)", false);
    // root plan item 83 and plan item 100: a whole package whose shape, materials or both the figure in Blender takes
    // (its import options update_figure and update_materials); not remembered either
    const shapeButton = radio(3, "Update the figure already in Blender (what was done to it there stays; keep the morphs "
        + "and controls below as they were for it)", false);
    const updateShape = checkBox(whatBox, "Its shape", true);
    const updateMaterials = checkBox(whatBox, "Its materials (one you edited in Blender stays as it is)", true);
    [updateShape, updateMaterials].forEach(function (b, i) { whatGrid.addWidget(b, 4 + i, 1); });
    whatGrid.setColSpacing(0, 24); // they are part of the choice above them
    whatGrid.setColStretch(1, 1);
    dlg.addWidget(whatBox);
    function kindNow() {
        return slidersButton.checked ? "sliders" : (poseButton.checked ? "pose" : (shapeButton.checked ? "shape" : ""));
    }

    // ---- the usual options
    const animBox = checkBox(dlg, "Export the animation of the play range (every frame)",
        settings.getBoolValue("animation", false));
    dlg.addWidget(animBox);
    // root plan item 84 (dbb_simulate.js); not remembered: it takes long and replaces the simulation in the scene
    const dforceBox = checkBox(dlg, "Run dForce first and send the clothing as it drapes (replaces its earlier simulation; "
        + "seconds for a pose, often minutes for an animation)", false);
    dlg.addWidget(dforceBox);
    // plan item 99; not remembered: what it is asked for is this drape, and the clothing stops following the pose
    const drapeBox = checkBox(dlg, "Send dForce clothing as it is draped now (in Blender it keeps that shape and does not "
        + "follow the pose)", false);
    dlg.addWidget(drapeBox);
    // plan items 19.1 and 19.2: the scene's cameras and lights besides those selected (none in an update); Iray's
    // environment and tone mapper always go
    const camBox = checkBox(dlg, "Export every camera in the scene, not only the selected ones",
        settings.getBoolValue("allCameras", false));
    dlg.addWidget(camBox);
    const lightBox = checkBox(dlg, "Export every light in the scene, not only the selected ones",
        settings.getBoolValue("allLights", false));
    dlg.addWidget(lightBox);

    // ---- the control groups kept adjustable in Blender; [{ key, box }]
    function groupList(title, groups, columns, textOf, ticked) {
        if (!groups.length) {
            return [];
        }
        const scrolls = Math.ceil(groups.length / columns) > MOST_ROWS;
        const area = scrolls ? new DzScrollArea(dlg) : null;
        const box = new DzGroupBox(area || dlg);
        box.title = title;
        const grid = new DzGridLayout(box);
        const boxes = groups.map(function (g, i) {
            const cb = checkBox(box, textOf(g), ticked(g.key));
            grid.addWidget(cb, Math.floor(i / columns), i % columns);
            return { key: g.key, box: cb };
        });
        if (area) {
            area.setWidget(box);
            area.minHeight = 260;
        }
        dlg.addWidget(area || box);
        return boxes;
    }
    const off = savedKeys(settings, "slidersOff");
    const on = savedKeys(settings, "shapesOn");
    const poseGroups = groupList("Pose controls to keep adjustable in Blender (the others are baked at their current value)",
        dbb.sliderGroups(null), 3, function (g) {
            return g.key.replace(/^\/Pose Controls\//, "") + " (" + g.count + ")";
        }, function (key) { return !off[key]; });
    // plan item 21.1: shape (/Actor) groups kept adjustable on the figure's own skeleton, with what each costs in
    // Blender (dbb_export.js shapeGroups())
    const shapeGroups = groupList("Shape controls to keep adjustable in Blender (the others are baked at their current "
        + "value)", dbb.shapeGroups(null), 2, function (g) {
            return g.key.replace(/^\/Actor\//, "") + " (" + g.count + "): " + g.morphs + " shape keys, "
                + (g.bytes / 1048576).toFixed(1) + " MB, " + g.helpers + " helper bones";
        }, function (key) { return !!on[key]; });

    const sendBox = checkBox(dlg, "Import in Blender right away when Blender is listening",
        settings.getBoolValue("send", true));
    dlg.addWidget(sendBox);

    // ---- Advanced: hidden until asked for, or while something in it is not as it is at first
    const hd = settings.getBoolValue("hd", false);
    const activeMorphs = settings.getBoolValue("activeMorphs", false);
    const morphNames = String(settings.getStringValue("morphs", ""));
    const simulation = settings.getBoolValue("simulation", true);
    const advanced = checkBox(dlg, "Advanced options (HD detail, morphs, dForce, folder)",
        settings.getBoolValue("advanced", false) || hd || activeMorphs || !!parseList(morphNames).length || !simulation);
    dlg.addWidget(advanced);
    const more = new DzGroupBox(dlg);
    more.title = "Advanced";
    const moreGrid = new DzGridLayout(more);
    let row = 0;
    function put(widget) {
        moreGrid.addWidget(widget, row++, 0);
        return widget;
    }
    const hdBox = put(checkBox(more, "Export HD detail (the subdivided shape of HD morphs that are on; large files)", hd));
    // dForce results: the shape of every simulated object at every frame (spec/FORMAT.md "Vertex caches")
    const simBox = put(checkBox(more, "With the animation, export dForce simulation results (the shape at every frame)",
        simulation));
    const lookBox = put(checkBox(more, "Use this scene's lighting, exposure and camera in Blender (without this, only the "
        + "first package in a Blender scene sets them)", false));
    const activeBox = put(checkBox(more, "Export every morph that is not at 0 as a shape key", activeMorphs));
    const morphLabel = put(new DzLabel(more));
    morphLabel.text = "More morphs to export as shape keys (names or labels, comma separated).\n"
        + "Every other morph is baked into the shape at its current value.";
    const morphEdit = put(new DzLineEdit(more));
    morphEdit.text = morphNames;
    const folderLabel = put(new DzLabel(more));
    folderLabel.text = "Package folder (overwritten if it already holds a package):";
    const folderEdit = put(new DzLineEdit(more));
    const remembered = savedParent(settings);
    function suggested(kind) {
        return (remembered || App.getDocumentsPath() + "/Ropeway/Exports") + "/" + selectedName(kind);
    }
    folderEdit.text = suggested(kindNow());
    const browse = put(new DzPushButton(more));
    browse.text = "Browse...";
    connect(browse, "clicked()", function () {
        const picked = FileDialog.doDirectoryDialog("Package folder", "", folderEdit.text, dlg);
        if (picked) { folderEdit.text = picked; }
    });
    more.visible = advanced.checked;
    dlg.addWidget(more);
    connect(advanced, "toggled(bool)", function (shown) {
        more.visible = shown;
        processEvents(); // the layouts take it in first: without this the dialog kept the larger size (measured)
        dlg.adjustSize();
    });

    // ---- what goes together
    // one of the two at least: taking the tick off the last one ticks the other
    connect(updateShape, "toggled(bool)", function (on) { if (!on) { updateMaterials.checked = true; } });
    connect(updateMaterials, "toggled(bool)", function (on) { if (!on) { updateShape.checked = true; } });
    let folderKind = kindNow();
    function follow() {
        const kind = kindNow();
        const whole = kind === "";
        [dforceBox, camBox, lightBox, hdBox, lookBox].forEach(function (b) { b.enabled = whole; });
        [updateShape, updateMaterials].forEach(function (b) { b.enabled = kind === "shape"; });
        animBox.enabled = whole || kind === "pose";
        // a slider update adds pose controls only (spec/FORMAT.md "Slider updates")
        [activeBox, morphEdit].forEach(function (w) { w.enabled = kind !== "sliders"; });
        shapeGroups.forEach(function (g) { g.box.enabled = kind !== "sliders"; });
        simBox.enabled = whole && animBox.checked && !dforceBox.checked; // after dForce its result always goes
        drapeBox.enabled = whole && !animBox.checked && !dforceBox.checked;
        // the suggested folder follows; one the user typed stays
        if (String(folderEdit.text) === suggested(folderKind)) { folderEdit.text = suggested(kind); }
        folderKind = kind;
    }
    [wholeButton, poseButton, slidersButton, shapeButton, animBox, dforceBox].forEach(function (b) {
        connect(b, "toggled(bool)", follow);
    });
    follow();

    function accept() {
        const kind = kindNow();
        const slidersOnly = kind === "sliders";
        const whole = kind === "";
        const typed = String(folderEdit.text).replace(/\\/g, "/").replace(/^\s+|[\s\/]+$/g, "");
        const folder = isFullPath(typed) ? typed : suggested(kind); // emptied, or a name alone: no place to write to
        settings.setStringValue("folderParent", new DzFileInfo(folder).path());
        settings.setBoolValue("activeMorphs", activeBox.checked);
        settings.setStringValue("morphs", morphEdit.text);
        settings.setBoolValue("send", sendBox.checked);
        settings.setBoolValue("hd", hdBox.checked);
        settings.setBoolValue("allCameras", camBox.checked);
        settings.setBoolValue("allLights", lightBox.checked);
        settings.setBoolValue("poseOnly", kind === "pose");
        settings.setBoolValue("advanced", advanced.checked);
        // a top-up's groups join those the figure has: later pose sends measure the figure with them all at 0
        poseGroups.forEach(function (g) { off[g.key] = slidersOnly ? off[g.key] && !g.box.checked : !g.box.checked; });
        saveKeys(settings, "slidersOff", off);
        if (!slidersOnly) {
            settings.setBoolValue("animation", animBox.checked);
            settings.setBoolValue("simulation", simBox.checked);
            // groups the figures do not have now stay remembered for those that have them
            shapeGroups.forEach(function (g) { on[g.key] = g.box.checked; });
            saveKeys(settings, "shapesOn", on);
        }
        function ticked(boxes) {
            return boxes.filter(function (g) { return g.box.checked; }).map(function (g) { return g.key; });
        }
        return { folder: folder, morphs: parseList(morphEdit.text), activeMorphs: activeBox.checked,
            hd: hdBox.checked && whole, sliders: ticked(poseGroups).concat(slidersOnly ? [] : ticked(shapeGroups)),
            animation: animBox.checked && (whole || kind === "pose"), simulation: (animBox.checked ? simBox : drapeBox).checked && whole,
            simulate: dforceBox.checked && whole,
            allCameras: camBox.checked && whole, allLights: lightBox.checked && whole,
            poseOnly: kind === "pose", slidersOnly: slidersOnly, updateFigure: kind === "shape" && updateShape.checked,
            updateMaterials: kind === "shape" && updateMaterials.checked,
            replaceLook: lookBox.checked && whole, send: sendBox.checked };
    }

    return { dlg: dlg, accept: accept, follow: follow, widgets: { whole: wholeButton, pose: poseButton, sliders: slidersButton,
        shape: shapeButton, updateShape: updateShape, updateMaterials: updateMaterials, animation: animBox, dforce: dforceBox, drape: drapeBox, cameras: camBox, lights: lightBox,
        poseGroups: poseGroups, shapeGroups: shapeGroups, send: sendBox, advanced: advanced, more: more, hd: hdBox,
        simulation: simBox, look: lookBox, active: activeBox, morphs: morphEdit, folder: folderEdit } };
}

function openProgress() {
    let shown = "";
    startProgress("Reading the scene", 100, true, true);
    return {
        at: function (text, part) {
            if (text !== shown) { setProgressInfo(text); }
            shown = text;
            updateProgress(Math.round(part * 100));
            processEvents();
            return !progressIsCancelled();
        },
        cancelled: function () { return !!progressIsCancelled(); },
        close: function () { finishProgress(); },
    };
}

module.exports = {
    hasSaved: hasSaved,
    saved: saved,
    build: build,
    openProgress: openProgress,
};
