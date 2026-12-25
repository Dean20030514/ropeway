// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Daz Studio's dForce simulation, run before an export (root plan item 84). CommonJS module for dbb_export.js:
// const dforce = require("./dbb_simulate.js");
// - dforce.moves(node): a simulation moves the node's object (it has a dForce modifier that is not a static surface)
// - dforce.run(nodes, { animation, limitCm, settle }): simulates `nodes` as Daz Studio's own Simulate button does, with
//   the user's settings, for the current frame or (animation) every frame of the play range. That button simulates the
//   whole scene and replaces every earlier simulation, so the other visible objects dForce would move are frozen
//   meanwhile and keep theirs (root plan item 88). Returns { state: "done" | "none" | "failed", message, objects:
//   [label], seconds }: "none" when nothing among nodes can be simulated (Daz Studio is then not asked to), "failed" with
//   the reason when Daz Studio says so, when the user cancelled it in Daz Studio's own progress window, or when the
//   simulation blew up: something a figure wears ended up more than limitCm (LIMIT_CM) from the shape its pose gives it
//   (a prop may fall as far as it likes), or a vertex has no place any more. What was simulated stays in the scene; the
//   earlier simulation of nodes is gone as soon as it starts, which `message` (a sentence a line) then says.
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

function frozen(modifier) {
    return !!(modifier.getFreezeSimulation && modifier.getFreezeSimulation());
}

// what a simulation of the scene would move besides `items`, with how its "Freeze Simulation" is now
function othersOf(items) {
    const sent = {};
    items.forEach(function (item) { sent[String(item.node.elementID)] = true; });
    const out = [];
    for (let i = 0; i < Scene.getNumNodes(); i++) {
        const n = Scene.getNode(i);
        const m = sent[String(n.elementID)] || !n.isVisible() ? null : modifierOf(n);
        if (m && !frozen(m)) {
            const control = m.getFreezeSimulationControl();
            const keys = {};
            for (let k = 0; k < control.getNumKeys(); k++) { keys[String(control.getKeyTime(k))] = true; }
            out.push({ label: String(n.getLabel()), modifier: m, control: control, keys: keys, locked: control.isLocked() });
        }
    }
    return out;
}

// whether `other` takes no part in a simulation now
function freeze(other) {
    if (other.locked) { other.control.lock(false); }
    other.modifier.setFreezeSimulation(true);
    return frozen(other.modifier);
}

function unfreeze(other) {
    other.modifier.setFreezeSimulation(false); // which leaves a key when there was none, and one at another time than 0
    if (!Object.keys(other.keys).length) {
        other.control.deleteAllKeys(); // the only way to remove the last one; the property is at its default then, off
    }
    for (let k = other.control.getNumKeys() - 1; k >= 0; k--) {
        const t = other.control.getKeyTime(k);
        if (!other.keys[String(t)]) { other.control.deleteKeys(new DzTimeRange(t, t)); }
    }
    if (other.locked) { other.control.lock(true); }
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
        return item.modifier && !frozen(item.modifier) && item.node.isVisible();
    });
    function answer(state, message) {
        return { state: state, message: message, objects: items.map(function (item) { return item.label; }),
            seconds: Math.round((Date.now() - started) / 100) / 10 };
    }
    const none = "nothing to simulate: no exported object has a dForce modifier that can move it now";
    if (!items.length) {
        return answer("none", nodes.some(moves)
            ? "nothing to simulate: the dForce clothing is frozen or hidden, and goes as it looks now" : none);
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
    const gone = "Any earlier simulation of " + items.slice(0, 6).map(function (item) { return item.label; }).join(", ")
        + (items.length > 6 ? ", ..." : "") + " was cleared";
    function failed(why) {
        return answer("failed", why + "\n" + gone + "\n" + CLEAR
            + " in Daz Studio gives the posed shape back; Simulate makes a new simulation");
    }
    const others = othersOf(items);
    let cleared = false;
    let code = 0;
    let posed = null;
    let draped = null;
    connect(mgr, "simulationFinished(bool)", onEnd);
    connect(mgr, "simulationError(QString)", onError);
    try {
        const loose = others.filter(function (other) { return !freeze(other); })[0];
        if (loose) {
            return answer("failed", loose.label
                + " is not being sent and could not be kept out of the simulation, so nothing was simulated");
        }
        cleared = true;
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
    } catch (e) {
        if (!cleared) { throw e; }
        return failed("the simulation failed: " + (e && e.message ? e.message : e));
    } finally {
        disconnect(mgr, "simulationFinished(bool)", onEnd);
        disconnect(mgr, "simulationError(QString)", onError);
        if (was !== wanted) { frames.setValue(was); }
        if (Scene.getTime() !== now) { Scene.setTime(now); }
        others.forEach(unfreeze); // at the time they were frozen at
    }
    if (code === NO_ITEMS) {
        return answer("none", none + "\n" + gone);
    }
    if (!draped) {
        return failed(said.error ? "dForce did not finish: " + said.error
            : "dForce did not finish (it was cancelled, or it failed)");
    }
    const limit = opts.limitCm || LIMIT_CM;
    let worst = { cm: 0, label: "", time: now };
    times.forEach(function (t, k) {
        items.forEach(function (item, i) {
            const cm = farthest(posed[k][i], draped[k][i]);
            const worn = item.node.getFollowTarget && item.node.getFollowTarget();
            if (cm > worst.cm && (worn || cm === Infinity)) { worst = { cm: cm, label: item.label, time: t }; }
        });
    });
    if (worst.cm > limit) {
        const frame = Math.round(worst.time / Scene.getTimeStep());
        return failed(worst.cm === Infinity
            ? "the dForce simulation blew up: " + worst.label + " has lost its shape at frame " + frame
            : "the dForce simulation blew up: " + worst.label + " is " + Math.round(worst.cm) + " cm from its pose at frame "
                + frame + " (more than " + limit + " cm)");
    }
    return answer("done", "");
}

module.exports = {
    LIMIT_CM: LIMIT_CM,
    CLEAR: CLEAR,
    moves: moves,
    run: run,
};
