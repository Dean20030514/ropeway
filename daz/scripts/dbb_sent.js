// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// What Blender has of each figure (root plan item 125): the slider groups and the morphs it was last sent with, noted on
// the figure and saved with the scene. Blender knows a figure by its rest shape, which depends on them: an update that
// goes with others finds none, so it takes them from here (dbb_export.js exportPackage's `asSent`), not from what was
// ticked last, perhaps for another figure.
// CommonJS module: const sent = require("./dbb_sent.js");
// - sent.of(node): { sliders: [group key], morphs: [name], activeMorphs }, as exportPackage's options; { unreadable: true }
//   for a note this version cannot read; null without one, and for a copy of a figure
// - sent.remember(result, options): after Send to Blender, with exportPackage's `result` and `result.link`: notes what
//   Blender has now that it said it imported the package
//
// Measured in Daz Studio 6.26 (docs/ai/agents/platform-facts.md): Edit > Duplicate and merging a saved scene copy the
// note along with the figure, and a figure's label can be another one after the scene is opened again. Each note has an
// id of its own: of several figures with the same one, only the one that has the noted label is meant.
"use strict";

const NAME = "RopewaySent"; // the data item: "version", "id", "label", "sliders" and "morphs" (one a line), "active"
const VERSION = "1";

function lines(text) {
    return String(text).split("\n").filter(function (s) { return s.length > 0; });
}

function read(node) {
    const item = node.findDataItem ? node.findDataItem(NAME) : null;
    if (!item) {
        return null;
    }
    const s = item.getSettings();
    if (String(s.getStringValue("version", "")) !== VERSION) {
        return { unreadable: true };
    }
    const id = String(s.getStringValue("id", ""));
    return id ? { id: id, label: String(s.getStringValue("label", "")), sliders: lines(s.getStringValue("sliders", "")),
        morphs: lines(s.getStringValue("morphs", "")), activeMorphs: String(s.getStringValue("active", "")) === "yes" }
        : null; // no id: what Blender has is not known any more
}

function figures() {
    const list = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        const n = Scene.getNode(i);
        if (n.inherits("DzFigure")) {
            list.push(n);
        }
    }
    return list;
}

function of(node) {
    const own = read(node);
    if (!own || own.unreadable) {
        return own;
    }
    const alike = figures().filter(function (n) {
        const other = read(n);
        return !!other && other.id === own.id;
    });
    const meant = alike.length < 2 ? alike : alike.filter(function (n) { return String(n.getLabel()) === own.label; });
    return meant.length === 1 && meant[0].elementID === node.elementID
        ? { sliders: own.sliders, morphs: own.morphs, activeMorphs: own.activeMorphs } : null;
}

// what: as of() gives it, null when it is not known
function put(node, what) {
    let item = node.findDataItem(NAME);
    if (!item) {
        if (!what) {
            return;
        }
        item = new DzSimpleElementData(NAME, true);
        node.addDataItem(item);
    }
    const s = item.getSettings();
    s.setStringValue("version", VERSION);
    s.setStringValue("id", what ? Date.now().toString(36) + "-" + Math.floor(Math.random() * 0x7fffffff).toString(36) : "");
    s.setStringValue("label", String(node.getLabel()));
    s.setStringValue("sliders", (what ? what.sliders : []).join("\n"));
    s.setStringValue("morphs", (what ? what.morphs : []).join("\n"));
    s.setStringValue("active", what && what.activeMorphs ? "yes" : "");
}

function remember(result, options) {
    const link = result.link;
    if (!link || options.poseOnly || (options.updateMaterials && !options.updateFigure)) {
        return; // the figure in Blender keeps its rest shape and its sliders
    }
    const imported = link.state === "replied" && link.reply.ok;
    // Blender may still import it, and does not say so then
    const open = link.state === "not_listening" || link.state === "withdrawn" || link.state === "no_reply";
    if (!imported && !open) {
        return;
    }
    const byKey = {};
    figures().forEach(function (n) { byKey[String(n.elementID)] = n; });
    result.figures.forEach(function (f) {
        const node = byKey[f.key];
        if (!node) {
            return;
        }
        if (open) {
            put(node, null);
        } else if (!options.slidersOnly) {
            put(node, f);
        } else {
            const had = of(node); // the groups join those it has; without a note it is not known which those are
            if (had && !had.unreadable) {
                put(node, { sliders: had.sliders.concat(f.sliders.filter(function (k) { return had.sliders.indexOf(k) < 0; })),
                    morphs: had.morphs, activeMorphs: had.activeMorphs });
            }
        }
    });
}

module.exports = { of: of, remember: remember };
