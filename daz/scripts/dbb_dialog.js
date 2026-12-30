// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The options dialog of Send to Blender and the settings it keeps (root plan item 80). CommonJS module:
// const dialog = require("./dbb_dialog.js");
// - dialog.saved(dbb, settings, poseOnly): the options the one-click items send with: the dialog's last ones, or
//   those it starts with
// - dialog.hasSaved(settings): whether it was accepted before
// - dialog.build(dbb, settings): { dlg, widgets, accept() }: show dlg.exec(); accept() keeps the
//   settings and gives the options (tests set `widgets` and call accept() without showing anything)
// - dialog.along(dbb, options): what a one-click send takes along that was ticked in the dialog some time ago, "" when
//   nothing of that kind: "the animation; every camera"
// - dialog.openProgress(along): Daz's progress window with its Cancel button: { at(text, part), cancelled(), close() };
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

// Where the package of `kind` goes in the folder `parent` unless the user names a folder: a whole package beside the ones
// that are there ("Genesis 9 (2)"), whose textures and caches a Blender scene may still use (root plan item 118); an
// update of the pose or the controls has none of its own to lose, and writes over the last one.
function freeFolder(parent, kind) {
    const first = parent + "/" + selectedName(kind);
    let folder = first;
    for (let n = 2; kind !== "pose" && kind !== "sliders" && new DzFile(folder + "/manifest.json").exists(); n++) {
        folder = first + " (" + n + ")";
    }
    return folder;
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

// the folder the packages go into
function exportsFolder(settings) {
    return savedParent(settings) || App.getDocumentsPath() + "/Ropeway/Exports";
}

// What the one-click send goes with: what the dialog was accepted with last, before that what it starts with (root plan
// item 134; until then the dialog opened).
function saved(dbb, settings, poseOnly) {
    const off = savedKeys(settings, "slidersOff");
    const animation = settings.getBoolValue("animation", false);
    return { folder: freeFolder(exportsFolder(settings), poseOnly ? "pose" : ""),
        morphs: parseList(settings.getStringValue("morphs", "")), activeMorphs: settings.getBoolValue("activeMorphs", false),
        hd: settings.getBoolValue("hd", false),
        sliders: dbb.sliderGroups(null).map(function (g) { return g.key; }).filter(function (k) { return !off[k]; })
            .concat(Object.keys(savedKeys(settings, "shapesOn"))), // one the figures do not have is left out
        animation: animation, simulation: animation && settings.getBoolValue("simulation", true), simulate: false,
        allCameras: !poseOnly && settings.getBoolValue("allCameras", false),
        allLights: !poseOnly && settings.getBoolValue("allLights", false),
        poseOnly: poseOnly, slidersOnly: false, asSent: poseOnly, updateFigure: false, updateMaterials: false,
        samePicture: false, replaceLook: false, send: true }; // whatever the dialog was told: it is what the item is for
}

function along(dbb, options) {
    const list = [];
    if (options.animation) { list.push("the animation"); }
    if (!options.poseOnly) {
        if (options.allCameras && dbb.sceneCameras().length) { list.push("every camera"); }
        if (options.allLights && dbb.sceneLights().length) { list.push("every light"); }
        if (options.hd) { list.push("HD detail"); }
        if (options.activeMorphs) {
            list.push("every morph in use as a shape key");
        } else if (options.morphs.length) {
            list.push("the shape keys " + options.morphs.join(", "));
        }
    }
    return list.join("; "); // the Chinese pack translates what "; " separates piece by piece
}

function build(dbb, settings) {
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
    const poseStart = settings.getBoolValue("poseOnly", false);
    const whatBox = new DzGroupBox(dlg);
    whatBox.title = "What to send";
    const whatGrid = new DzGridLayout(whatBox);
    function radio(row, column, span, text, checked) {
        const b = new DzRadioButton(whatBox);
        b.text = text;
        b.checked = checked;
        whatGrid.addWidget(b, row, column, 1, span);
        return b;
    }
    const wholeButton = radio(0, 0, 5, "Everything", !poseStart);
    const updateLabel = new DzLabel(whatBox);
    updateLabel.text = "To the figure already in Blender:";
    whatGrid.addWidget(updateLabel, 1, 0, 1, 5);
    // plan item 14.2: the figure is in Blender already, only its pose and animation go (spec/FORMAT.md "Pose
    // updates"); its morphs and sliders still name the rest shape Blender knows it by
    const poseButton = radio(2, 1, 4, "Pose and animation", poseStart);
    // plan item 14.3: the ticked pose control groups added to the figure in Blender (spec/FORMAT.md "Slider updates");
    // not remembered: each top-up is chosen anew
    const slidersButton = radio(3, 1, 4, "More pose controls", false);
    // root plan item 83 and plan item 100: a whole package whose shape, materials or both the figure in Blender takes
    // (its import options update_figure and update_materials); not remembered either
    const shapeButton = radio(4, 1, 1, "New shape or materials:", false);
    const updateShape = checkBox(whatBox, "Its shape", true);
    const updateMaterials = checkBox(whatBox, "Its materials", true);
    [updateShape, updateMaterials].forEach(function (b, i) { whatGrid.addWidget(b, 4, 2 + i); });
    // what the choice does, and what to mind: one line that changes with it (root plan item 109)
    const whatText = new DzLabel(whatBox);
    whatGrid.addWidget(whatText, 5, 0, 1, 5);
    // root plan item 125: what the figure was last sent with, null when that is not known; the lists below then show it for
    // an update, and the user's own choice for a whole send
    const had = dbb.lastSent(null);
    const WHAT = {
        "": "Its shape, materials and pose, and what is fitted to it.",
        pose: had ? "The morphs and controls below are those it was last sent with."
            : "Keep the morphs and controls below as they were when the figure was sent.",
        sliders: had ? "Tick the groups to add (it has the grey ones); they must have been at 0 when it was sent."
            : "Tick only the groups the figure does not have yet; they must have been at 0 when it was sent.",
        shape: "What was done to it in Blender stays, a material edited there too. " + (had
            ? "The morphs and controls below are those it was last sent with."
            : "Keep the morphs and controls below as they were when the figure was sent."),
    };
    whatGrid.setColSpacing(0, 24); // the three are part of the line above them
    whatGrid.setColStretch(4, 1);
    dlg.addWidget(whatBox);
    function kindNow() {
        return slidersButton.checked ? "sliders" : (poseButton.checked ? "pose" : (shapeButton.checked ? "shape" : ""));
    }

    // ---- the usual options
    const animBox = checkBox(dlg, "Export the animation of the play range (every frame)",
        settings.getBoolValue("animation", false));
    dlg.addWidget(animBox);
    // root plan items 84, 99 and 109: how dForce clothing goes. The first and the second are remembered as they are chosen
    // with the animation; without it the first is chosen each time (in the second the clothing stops following the pose),
    // and running dForce is never remembered: it takes long and replaces the simulation in the scene
    const FOLLOW = 0;
    const KEEP = 1;
    const RUN = 2;
    const hasDforce = dbb.dforceItems(null).length > 0;
    const remembersKeep = settings.getBoolValue("simulation", true);
    const dforceBox = new DzGroupBox(dlg);
    dforceBox.title = "Clothing and props with dForce";
    const dforceGrid = new DzGridLayout(dforceBox);
    const dforceList = new DzComboBox(dforceBox);
    dforceList.addItem("Follow the pose in Blender");
    dforceList.addItem("Keep the shape simulated in Daz Studio");
    dforceList.addItem("Run dForce first, then keep its shape");
    dforceGrid.addWidget(dforceList, 0, 0);
    const dforceText = new DzLabel(dforceBox);
    dforceGrid.addWidget(dforceText, 0, 1);
    dforceGrid.setColStretch(1, 1);
    dforceBox.visible = hasDforce;
    dlg.addWidget(dforceBox);
    function dforceWords(chosen, animated) {
        if (chosen === FOLLOW) {
            return "Like any other clothing.";
        }
        if (chosen === KEEP) {
            return animated ? "Its shape at every frame goes along." : "As it is draped now; it does not follow the pose there.";
        }
        return animated ? "Often takes minutes, and replaces its earlier simulation."
            : "Takes seconds, and replaces its earlier simulation; it does not follow the pose there.";
    }
    // root plan item 122: every camera and light, the view, the environment and the exposure with one tick; asked for each
    // time, since the user goes on working on them in Blender
    const pictureBox = checkBox(dlg, "Same picture in Blender: this scene's lights, cameras, view, environment and exposure", false);
    dlg.addWidget(pictureBox);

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

    // ---- Advanced: hidden until asked for, or while something in it is not as it is at first
    const hd = settings.getBoolValue("hd", false);
    const activeMorphs = settings.getBoolValue("activeMorphs", false);
    const morphNames = String(settings.getStringValue("morphs", ""));
    const allCameras = settings.getBoolValue("allCameras", false);
    const allLights = settings.getBoolValue("allLights", false);
    const sends = settings.getBoolValue("send", true);
    const advanced = checkBox(dlg, "Advanced options (HD detail, cameras, lights, morphs, folder)",
        settings.getBoolValue("advanced", false) || hd || allCameras || allLights || activeMorphs || !sends
            || !!parseList(morphNames).length);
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
    // plan items 19.1 and 19.2: the scene's cameras and lights besides those selected (none in an update); Iray's
    // environment and tone mapper always go
    const camBox = put(checkBox(more, "Export every camera in the scene, not only the selected ones", allCameras));
    camBox.visible = dbb.sceneCameras().length > 0;
    const lightBox = put(checkBox(more, "Export every light in the scene, not only the selected ones", allLights));
    lightBox.visible = dbb.sceneLights().length > 0;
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
    const parent = exportsFolder(settings);
    function suggested(kind) {
        return freeFolder(parent, kind);
    }
    folderEdit.text = suggested(kindNow());
    const browse = put(new DzPushButton(more));
    browse.text = "Browse...";
    connect(browse, "clicked()", function () {
        const picked = FileDialog.doDirectoryDialog("Package folder", "", folderEdit.text, dlg);
        if (picked) { folderEdit.text = picked; }
    });
    // the one-click items import right away whatever this says
    const sendBox = put(checkBox(more, "Import in Blender right away when Blender is listening", sends));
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
    const groupBoxes = poseGroups.concat(shapeGroups);
    function chosenNow() {
        return { ticks: groupBoxes.map(function (g) { return g.box.checked; }), active: activeBox.checked,
            morphs: String(morphEdit.text) };
    }
    function choose(c) {
        groupBoxes.forEach(function (g, i) { g.box.checked = c.ticks[i]; });
        activeBox.checked = c.active;
        morphEdit.text = c.morphs;
    }
    function hasGroup(g) { return !!had && had.sliders.indexOf(g.key) >= 0; }
    const lastTime = had ? { ticks: groupBoxes.map(hasGroup), active: had.activeMorphs, morphs: had.morphs.join(", ") } : null;
    let lists = ""; // whose choice they show: "" the user's own, "last" the figure's last send, "more" the groups to add
    let own = null; // the user's own, while they show another
    function showLists(kind) {
        const now = !had || kind === "" ? "" : (kind === "sliders" ? "more" : "last");
        if (now !== lists) {
            if (lists === "") { own = chosenNow(); }
            choose(now === "" ? own : (now === "last" ? lastTime
                : { ticks: groupBoxes.map(function () { return false; }), active: own.active, morphs: own.morphs }));
            lists = now;
        }
        poseGroups.forEach(function (g) { g.box.enabled = !(now === "more" && hasGroup(g)); });
    }
    let folderKind = kindNow();
    let dforceChosen = false; // until the user picks one, the list goes with the animation
    let choosing = false;
    function follow() {
        const kind = kindNow();
        const whole = kind === "";
        whatText.text = WHAT[kind];
        showLists(kind);
        if (!dforceChosen) {
            choosing = true;
            dforceList.currentItem = animBox.checked && remembersKeep ? KEEP : FOLLOW;
            choosing = false;
        }
        dforceText.text = dforceWords(dforceList.currentItem, animBox.checked);
        [dforceBox, pictureBox, hdBox].forEach(function (b) { b.enabled = whole; });
        [camBox, lightBox, lookBox].forEach(function (b) { b.enabled = whole && !pictureBox.checked; }); // it says all three
        [updateShape, updateMaterials].forEach(function (b) { b.enabled = kind === "shape"; });
        animBox.enabled = whole || kind === "pose";
        // a slider update adds pose controls only (spec/FORMAT.md "Slider updates")
        [activeBox, morphEdit].forEach(function (w) { w.enabled = kind !== "sliders"; });
        shapeGroups.forEach(function (g) { g.box.enabled = kind !== "sliders"; });
        // the suggested folder follows; one the user typed stays
        if (String(folderEdit.text) === suggested(folderKind)) { folderEdit.text = suggested(kind); }
        folderKind = kind;
    }
    [wholeButton, poseButton, slidersButton, shapeButton, animBox, pictureBox].forEach(function (b) {
        connect(b, "toggled(bool)", follow);
    });
    connect(dforceList, "currentIndexChanged(int)", function () {
        if (!choosing) {
            dforceChosen = true;
            follow();
        }
    });
    follow();

    function accept() {
        const kind = kindNow();
        const slidersOnly = kind === "sliders";
        const whole = kind === "";
        const picture = pictureBox.checked && whole;
        const drape = dforceList.currentItem; // FOLLOW, KEEP or RUN
        const typed = String(folderEdit.text).replace(/\\/g, "/").replace(/^\s+|[\s\/]+$/g, "");
        const folder = isFullPath(typed) ? typed : suggested(kind); // emptied, or a name alone: no place to write to
        settings.setStringValue("folderParent", new DzFileInfo(folder).path());
        const mine = lists === "" ? chosenNow() : own;
        settings.setBoolValue("activeMorphs", mine.active);
        settings.setStringValue("morphs", mine.morphs);
        settings.setBoolValue("send", sendBox.checked);
        settings.setBoolValue("hd", hdBox.checked);
        settings.setBoolValue("allCameras", camBox.checked);
        settings.setBoolValue("allLights", lightBox.checked);
        settings.setBoolValue("poseOnly", kind === "pose");
        settings.setBoolValue("advanced", advanced.checked);
        // a top-up's groups join those the figure has: later pose sends measure the figure with them all at 0
        poseGroups.forEach(function (g, i) { off[g.key] = slidersOnly ? off[g.key] && !g.box.checked : !mine.ticks[i]; });
        saveKeys(settings, "slidersOff", off);
        if (!slidersOnly) {
            settings.setBoolValue("animation", animBox.checked);
            if (whole && hasDforce && animBox.checked && drape !== RUN) {
                settings.setBoolValue("simulation", drape === KEEP);
            }
            // groups the figures do not have now stay remembered for those that have them
            shapeGroups.forEach(function (g, i) { on[g.key] = mine.ticks[poseGroups.length + i]; });
            saveKeys(settings, "shapesOn", on);
        }
        function ticked(boxes) {
            return boxes.filter(function (g) { return g.box.checked; }).map(function (g) { return g.key; });
        }
        // an update goes with what each figure was last sent with, unless the user changed the lists that show it
        const asSent = (kind === "pose" || kind === "shape")
            && (lists === "" || JSON.stringify(chosenNow()) === JSON.stringify(lastTime));
        return { folder: folder, morphs: parseList(morphEdit.text), activeMorphs: activeBox.checked, asSent: asSent,
            hd: hdBox.checked && whole, sliders: ticked(poseGroups).concat(slidersOnly ? [] : ticked(shapeGroups)),
            animation: animBox.checked && (whole || kind === "pose"), simulation: drape === KEEP && whole,
            simulate: drape === RUN && whole,
            samePicture: picture, allCameras: picture || (camBox.checked && whole), allLights: picture || (lightBox.checked && whole),
            poseOnly: kind === "pose", slidersOnly: slidersOnly, updateFigure: kind === "shape" && updateShape.checked,
            updateMaterials: kind === "shape" && updateMaterials.checked,
            replaceLook: picture || (lookBox.checked && whole), send: sendBox.checked };
    }

    return { dlg: dlg, accept: accept, follow: follow, widgets: { whole: wholeButton, pose: poseButton, sliders: slidersButton,
        shape: shapeButton, updateShape: updateShape, updateMaterials: updateMaterials, whatText: whatText,
        animation: animBox, dforceBox: dforceBox, dforce: dforceList, dforceText: dforceText, picture: pictureBox, cameras: camBox, lights: lightBox,
        poseGroups: poseGroups, shapeGroups: shapeGroups, send: sendBox, advanced: advanced, more: more, hd: hdBox,
        look: lookBox, active: activeBox, morphs: morphEdit, folder: folderEdit } };
}

function openProgress(also) {
    const more = also ? " (with " + also + ")" : "";
    let shown = "";
    startProgress("Reading the scene" + more, 100, true, true);
    return {
        at: function (text, part) {
            if (text !== shown) { setProgressInfo(text + more); }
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
    along: along,
    openProgress: openProgress,
};
