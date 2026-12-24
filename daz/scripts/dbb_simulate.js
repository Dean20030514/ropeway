// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Daz Studio's dForce simulation, run before an export (root plan item 84). CommonJS module for dbb_export.js:
// const dforce = require("./dbb_simulate.js");
// - dforce.moves(node): a simulation moves the node's object (it has a dForce modifier that is not a static surface)
// - dforce.run(nodes, { animation, limitCm, settle }): simulates the scene as Daz Studio's own Simulate button
//   does, with the user's settings, for the current frame or (animation) every frame of the play range. Returns
//   { state: "done" | "none" | "failed", message, objects: [label], seconds }: "none" when nothing among nodes can be
//   simulated (Daz Studio is then not asked to), "failed" with the reason when Daz Studio says so, when the user
//   cancelled it in Daz Studio's own progress window, or when an object ended up more than limitCm (LIMIT_CM) from the
//   shape its pose gives it: the simulation blew up. What was simulated stays in the scene.
// settle(): dbb_export.js's.
// A script cannot stop a simulation, and nothing of it runs meanwhile but handlers of the scene's time (DS 6.26,
// docs/ai/agents/platform-facts.md "Daz: dForce simulation").
"use strict";

const LIMIT_CM = 30; // draped clothing was up to 16 cm from the posed shape, a blown up one hundreds
const MOST_FRAMES = 40; // frames of the play range looked at for that, the last always
// dForce's simulation modifier (DSON "studio/modifier/dynamic_simulation"); its Simulation Object Type is Static Surface
// (0: collides, never moves), Dynamic Surface (1) or Dynamic Surface Add-On (2)
const MODIFIER = "DzDForceModifier";
const SETTINGS = "DzDForceEngineSettings";
const FRAMES = "Frames To Simulate"; // of the settings: the two of its choices used here
const CURRENT_FRAME = 0;
const PLAY_RANGE = 1;
const NO_ITEMS = 98; // simulate()'s error when the scene has nothing to simulate
const CLEAR = "Clear Simulation Data"; // Daz Studio's own command

function modifierOf(node) {
    const obj = node.getObject ? node.getObject() : null;
    for (let i = 0; obj && i < obj.getNumModifiers(); i++) {
        const m = obj.getModifier(i);
        if (m.inherits(MODIFIER) && (!m.getSimulationObjectType || m.getSimulationObjectType() !== 0)) {
            return m;
        }
    }
    return null;
}

function moves(node) {
    return modifierOf(node) !== null;
}

// dForce's settings, or null. Never by the engine's getPropertyHolder() or a property's getOwner() (dbb_export.js's
// change() asks for it): the script engine owns what those give, and its garbage collector deletes it, the user's
// settings with it (docs/ai/agents/platform-facts.md "Daz: dForce simulation")
function settingsOf(mgr) {
    return mgr.getSimulationElementObjects().filter(function (el) { return el && el.inherits(SETTINGS); })[0] || null;
}

// the object's vertices as Daz shows them now, in the world (cm)
function shapeOf(item) {
    item.obj.forceCacheUpdate(item.node, false);
    const g = item.obj.getCachedGeom();
    const n = g ? g.getNumVertices() : 0;
    const out = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
        const v = g.getVertex(i);
        out[i * 3] = v.x;
        out[i * 3 + 1] = v.y;
        out[i * 3 + 2] = v.z;
    }
    return out;
}

// the largest distance between the same vertices of two shapes; Infinity when they cannot be compared
function farthest(a, b) {
    let most = a.length === b.length ? 0 : Infinity;
    for (let i = 0; i < a.length && most !== Infinity; i += 3) {
        const d = Math.hypot(a[i] - b[i], a[i + 1] - b[i + 1], a[i + 2] - b[i + 2]);
        most = d >= 0 ? Math.max(most, d) : Infinity; // not a number: a vertex Daz has no place for
    }
    return most;
}

// the times to look at: the current one, or up to MOST_FRAMES of the play range
function timesOf(animation) {
    if (!animation) {
        return [Scene.getTime()];
    }
    const step = Scene.getTimeStep();
    const range = Scene.getPlayRange();
    const first = Math.round(range.start / step);
    const count = Math.max(1, Math.round(range.end / step) - first + 1);
    const looks = Math.min(count, MOST_FRAMES);
    const out = [];
    for (let i = 0; i < looks; i++) {
        out.push((first + (looks > 1 ? Math.round(i * (count - 1) / (looks - 1)) : 0)) * step);
    }
    return out;
}

function run(nodes, opts) {
    const started = Date.now();
    const items = nodes.map(function (n) {
        return { node: n, label: String(n.getLabel()), obj: n.getObject ? n.getObject() : null, modifier: modifierOf(n) };
    }).filter(function (item) {
        // a frozen one keeps the shape it has; a hidden one is not simulated
        return item.modifier && !(item.modifier.getFreezeSimulation && item.modifier.getFreezeSimulation())
            && item.node.isVisible();
    });
    function answer(state, message) {
        return { state: state, message: message, objects: items.map(function (item) { return item.label; }),
            seconds: Math.round((Date.now() - started) / 100) / 10 };
    }
    const none = "nothing to simulate: no exported object has a dForce modifier that can move it now";
    if (!items.length) {
        return answer("none", none);
    }
    const mgr = App.getSimulationMgr();
    const engine = mgr ? mgr.getActiveSimulationEngine() : null;
    if (!engine || !engine.inherits("DzDForceEngine")) {
        return answer("failed", "dForce is not Daz Studio's active simulation engine");
    }
    const settings = settingsOf(mgr);
    const frames = settings ? settings.findProperty(FRAMES) : null;
    if (!frames) { // another script lost them
        return answer("failed", "dForce's settings are gone in this Daz Studio: save the scene and start it again");
    }

    const now = Scene.getTime();
    const times = timesOf(opts.animation);
    function shapes() {
        return times.map(function (t) {
            if (opts.animation) { Scene.setTime(t); }
            return items.map(shapeOf);
        });
    }
    const wanted = opts.animation ? PLAY_RANGE : CURRENT_FRAME;
    const was = frames.getValue();
    const said = { ended: null, error: "" };
    function onEnd(ok) { said.ended = !!ok; }
    function onError(text) { said.error = String(text).split("\n")[0]; }
    let code = 0;
    let posed = null;
    let draped = null;
    connect(mgr, "simulationFinished(bool)", onEnd);
    connect(mgr, "simulationError(QString)", onError);
    try {
        // the shape the pose gives, without an earlier simulation's (this one replaces it anyway)
        items.forEach(function (item) { item.modifier.clearSimulationData(); });
        opts.settle();
        posed = shapes();
        if (opts.animation) { Scene.setTime(now); }
        if (was !== wanted) { frames.setValue(wanted); }
        const r = mgr.simulate(); // comes back when it is over
        code = Number(r && r.valueOf ? r.valueOf() : r);
        opts.settle();
        if (code === 0 && said.ended === true) {
            draped = shapes();
        }
    } finally {
        disconnect(mgr, "simulationFinished(bool)", onEnd);
        disconnect(mgr, "simulationError(QString)", onError);
        if (was !== wanted) { frames.setValue(was); }
        if (Scene.getTime() !== now) { Scene.setTime(now); }
    }
    if (code === NO_ITEMS) {
        return answer("none", none);
    }
    if (!draped) {
        return answer("failed", "dForce did not finish"
            + (said.error ? ": " + said.error : " (it was cancelled, or it failed)"));
    }
    const limit = opts.limitCm || LIMIT_CM;
    let worst = { cm: 0, label: "", time: now };
    times.forEach(function (t, k) {
        items.forEach(function (item, i) {
            const cm = farthest(posed[k][i], draped[k][i]);
            if (cm > worst.cm) { worst = { cm: cm, label: item.label, time: t }; }
        });
    });
    if (worst.cm > limit) {
        return answer("failed", "the dForce simulation blew up: " + worst.label + " is "
            + (worst.cm === Infinity ? "far" : Math.round(worst.cm) + " cm") + " from its pose"
            + (opts.animation ? " at frame " + Math.round(worst.time / Scene.getTimeStep()) : "") + " (more than " + limit
            + " cm). " + CLEAR + " in Daz Studio gives the posed clothing back");
    }
    return answer("done", "");
}

module.exports = {
    LIMIT_CM: LIMIT_CM,
    CLEAR: CLEAR,
    moves: moves,
    run: run,
};
