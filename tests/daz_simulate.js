// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// daz/scripts/dbb_simulate.js (root plan items 84 and 88) under Node with stand-ins for Daz Studio's objects: what cannot
// be made to happen in a live run (the user cancels, dForce fails, a vertex without a place), that only what is sent is
// simulated, and that the settings, every "Freeze Simulation" and the time come back every time. Run by
// crates/ropeway/tests/daz_simulate.rs, or by hand: node tests/daz_simulate.js [another folder of the scripts]; live:
// tests/daz/simulate_g9.dsa and tests/daz/simulate_two_g9.dsa.
"use strict";

const assert = require("assert").strict;
const path = require("node:path");
const dforce = require(path.resolve(process.argv[2] || path.join(__dirname, "../daz/scripts"), "dbb_simulate.js"));

const STEP = 160;

// A scene of its own for one case. `how`: { code: simulate()'s answer, ended: simulationFinished's value (null: no
// signal), error: simulationError's text, throws: simulate() throws it, drape(frame): cm every vertex falls, frames: the
// setting, time: frame now, stuck: "Freeze Simulation" does not take a value }
// As Daz Studio does, simulate() runs for every dynamic object of the scene that is visible and not frozen, and replaces
// what an earlier simulation left on it (`left` of a cloth(): "earlier" at first, null once cleared, "new").
function daz(how) {
    const log = { simulated: [], moved: [], cleared: [], slots: [] };
    const state = { time: (how.time || 0) * STEP };
    const scene = [];
    const setting = { value: how.frames === undefined ? 2 : how.frames, getValue() { return this.value; },
        setValue(v) { this.value = v; },
        getOwner() { throw new Error("Daz Studio would lose the user's dForce settings"); } };
    const settings = { inherits: (cls) => cls === "DzDForceEngineSettings",
        findProperty: (name) => name === "Frames To Simulate" ? setting : null };
    const manager = {
        name: "manager",
        getActiveSimulationEngine: () => how.engine === null ? null : {
            inherits: (cls) => cls === (how.engine || "DzDForceEngine"),
            getPropertyHolder() { throw new Error("Daz Studio would lose the user's dForce settings"); } },
        getSimulationElementObjects: () => [{ inherits: () => false }, how.lost ? null : settings],
        simulate() {
            log.simulated.push({ frames: setting.value, time: state.time / STEP });
            if (how.throws) { throw new Error(how.throws); }
            const tell = (signal, value) => log.slots.filter((s) => s.signal === signal).forEach((s) => s.fn(value));
            if (how.error) { tell("simulationError(QString)", how.error); }
            if (how.code) { return { valueOf: () => how.code }; }
            scene.filter((c) => c.o.type !== 0 && c.o.visible && !c.o.frozen).forEach((c) => {
                log.moved.push(c.o.label);
                c.o.left = how.ended === false ? null : "new";
            });
            state.time = 0; // the simulation leaves the timeline somewhere else
            if (how.ended !== null) { tell("simulationFinished(bool)", how.ended !== false); }
            return { valueOf: () => 0 };
        },
    };
    globalThis.App = { getSimulationMgr: () => manager };
    globalThis.Scene = {
        getTime: () => state.time, setTime: (t) => { state.time = t; }, getTimeStep: () => STEP,
        getPlayRange: () => ({ start: 0, end: (how.last || 0) * STEP }),
        getNumNodes: () => scene.length, getNode: (i) => scene[i].node,
    };
    globalThis.DzTimeRange = function (start, end) { this.start = start; this.end = end; };
    globalThis.connect = (sender, signal, fn) => { log.slots.push({ sender: sender, signal: signal, fn: fn }); };
    globalThis.disconnect = (sender, signal, fn) => {
        log.slots = log.slots.filter((s) => !(s.sender === sender && s.signal === signal && s.fn === fn));
    };
    // fitted: to a figure (the default) or not; keys: times "Freeze Simulation" has keys at; locked: that property is
    function cloth(label, more) {
        const o = Object.assign({ label: label, type: 1, frozen: false, visible: true, vertices: 4, fitted: true, keys: [],
            locked: false, left: "earlier" }, more);
        const freeze = {
            isLocked: () => o.locked, lock: (on) => { o.locked = on; }, getNumKeys: () => o.keys.length,
            getKeyTime: (i) => o.keys[i], deleteAllKeys: () => { o.keys = []; },
            deleteKeys: (r) => { // never the last one (20261224-191928-SimTwo)
                const left = o.keys.filter((t) => t < r.start || t > r.end);
                if (left.length) { o.keys = left; }
            } };
        const modifier = { inherits: (cls) => cls === "DzDForceModifier", getSimulationObjectType: () => o.type,
            getFreezeSimulation: () => o.frozen, getFreezeSimulationControl: () => freeze,
            setFreezeSimulation(on) {
                if (o.locked || how.stuck) { return; }
                o.frozen = on;
                if (o.keys.indexOf(state.time) < 0) { o.keys.push(state.time); } // a change at another time than 0 is keyed
            },
            clearSimulationData: () => { log.cleared.push(label); o.left = null; } };
        const fall = () => o.left === "new" ? how.drape(state.time / STEP) : 0;
        const object = { getNumModifiers: () => 1, getModifier: () => modifier, forceCacheUpdate: () => {},
            getCachedGeom: () => ({ getNumVertices: () => o.vertices,
                getVertex: (i) => ({ x: i, y: 100 - (i === 0 ? fall() : 0), z: 0 }) }) };
        const node = { elementID: scene.length + 1, getLabel: () => label, getObject: () => object, isVisible: () => o.visible,
            getFollowTarget: () => o.fitted ? { getLabel: () => "Genesis 9" } : null };
        scene.push({ node: node, o: o });
        return node;
    }
    const settingsNow = () => JSON.stringify([setting.value, state.time, scene.map((c) => [c.o.frozen, c.o.keys, c.o.locked])]);
    function run(nodes, opts) {
        const before = settingsNow();
        const r = dforce.run(nodes, Object.assign({ animation: false, settle: () => {} }, opts));
        assert.equal(settingsNow(), before, "the setting, the time and every Freeze Simulation are as they were");
        assert.deepEqual(log.slots, [], "no slot is left connected");
        return r;
    }
    const left = (label) => scene.filter((c) => c.o.label === label)[0].o.left;
    return { log: log, cloth: cloth, run: run, left: left, now: settingsNow };
}

const CLEARED = "Any earlier simulation of Shirt was cleared";
const HINT = "Clear Simulation Data in Daz Studio gives the posed shape back; Simulate makes a new simulation";

const cases = {
    "a pose: the current frame is simulated, then the user's setting is back"() {
        const d = daz({ drape: () => 6, time: 12 });
        const r = d.run([d.cloth("Shirt"), d.cloth("Body", { type: 0 })]);
        assert.deepEqual([r.state, r.message, r.objects], ["done", "", ["Shirt"]]);
        assert.deepEqual(d.log.simulated, [{ frames: 0, time: 12 }]);
        assert.deepEqual(d.log.cleared, ["Shirt"]);
    },
    "an animation: the play range"() {
        const d = daz({ drape: (f) => f / 10, last: 100, time: 7 });
        assert.equal(d.run([d.cloth("Shirt")], { animation: true }).state, "done");
        assert.deepEqual(d.log.simulated, [{ frames: 1, time: 7 }]);
    },
    // dForce simulates the whole scene: what is not sent is frozen meanwhile, or it would lose its own simulation
    "only what is sent is simulated"() {
        for (const how of [{}, { code: 5 }, { ended: false }, { throws: "Device lost" }]) {
            const d = daz(Object.assign({ drape: () => 6, time: 12 }, how));
            const shirt = d.cloth("Shirt");
            d.cloth("Dress of another figure");
            d.cloth("Hair", { type: 2 });
            d.cloth("Frozen before", { frozen: true });
            d.cloth("Locked", { locked: true, keys: [] });
            d.cloth("Keyed", { keys: [0, 5 * STEP] });
            d.run([shirt]); // checks that every setting is back
            assert.deepEqual(d.log.cleared, ["Shirt"]);
            assert.deepEqual(d.log.moved, how.code || how.throws ? [] : ["Shirt"], JSON.stringify(how));
            for (const other of ["Dress of another figure", "Hair", "Frozen before", "Locked", "Keyed"]) {
                assert.equal(d.left(other), "earlier", other + " " + JSON.stringify(how));
            }
        }
    },
    "what cannot be kept out stops it before anything is cleared"() {
        const d = daz({ drape: () => 6, stuck: true });
        const shirt = d.cloth("Shirt");
        d.cloth("Dress");
        const r = d.run([shirt]);
        assert.deepEqual([r.state, d.log.simulated.length, d.log.cleared.length], ["failed", 0, 0]);
        assert.equal(r.message, "Dress is not being sent and could not be kept out of the simulation, so nothing was simulated");
    },
    "nothing that dForce can move: Daz Studio is not asked"() {
        const d = daz({ drape: () => 6 });
        const r = d.run([d.cloth("Body", { type: 0 }), { getLabel: () => "Group", isVisible: () => true }]);
        assert.deepEqual([r.state, r.objects, d.log.simulated.length, d.log.cleared], ["none", [], 0, []]);
        assert.equal(r.message, "nothing to simulate: no exported object has a dForce modifier that can move it now");
        const held = d.run([d.cloth("Frozen", { frozen: true }), d.cloth("Hidden", { visible: false })]);
        assert.deepEqual([held.state, held.objects, d.log.simulated.length, d.log.cleared], ["none", [], 0, []]);
        assert.equal(held.message, "nothing to simulate: the dForce clothing is frozen or hidden, and goes as it looks now");
    },
    "Daz Studio finds nothing to simulate (98)"() {
        const d = daz({ code: 98, drape: () => 6 });
        const r = d.run([d.cloth("Shirt")]);
        assert.equal(r.state, "none");
        assert.deepEqual(r.message.split("\n").slice(1), [CLEARED]);
    },
    "the user cancels it"() {
        const d = daz({ ended: false, drape: () => 6, time: 3 });
        const r = d.run([d.cloth("Shirt")]);
        assert.equal(r.state, "failed");
        assert.deepEqual(r.message.split("\n"), ["dForce did not finish (it was cancelled, or it failed)", CLEARED, HINT]);
    },
    "dForce fails, with its reason"() {
        for (const how of [{ code: 5 }, { ended: false }, { ended: null }]) {
            const d = daz(Object.assign({ error: "Device lost\nmore", drape: () => 6, time: 3 }, how));
            const r = d.run([d.cloth("Shirt")]);
            assert.equal(r.state, "failed");
            assert.deepEqual(r.message.split("\n"), ["dForce did not finish: Device lost", CLEARED, HINT]);
        }
    },
    "blown up: farther than the limit from the pose, at the frame it is worst"() {
        const d = daz({ drape: (f) => f === 40 ? 31 : 6, last: 40, time: 2 });
        const r = d.run([d.cloth("Trousers", { vertices: 0 }), d.cloth("Shirt")], { animation: true });
        assert.equal(r.state, "failed");
        assert.deepEqual(r.message.split("\n"), [
            "the dForce simulation blew up: Shirt is 31 cm from its pose at frame 40 (more than 30 cm)",
            "Any earlier simulation of Trousers, Shirt was cleared", HINT]);
        const near = daz({ drape: () => 29 });
        assert.equal(near.run([near.cloth("Shirt")]).state, "done");
        assert.equal(near.run([near.cloth("Shirt")], { limitCm: 5 }).state, "failed");
    },
    "blown up: only what a figure wears has to stay near its pose"() {
        const d = daz({ drape: () => 120 });
        assert.equal(d.run([d.cloth("Falling blanket", { fitted: false })]).state, "done");
        const worn = d.cloth("Shirt");
        assert.match(d.run([d.cloth("Another blanket", { fitted: false }), worn]).message, /^the dForce .*: Shirt is 120 cm/);
    },
    "blown up: a vertex without a place"() {
        for (const fitted of [true, false]) {
            const d = daz({ drape: () => NaN, time: 4 });
            assert.equal(d.run([d.cloth("Shirt", { fitted: fitted })]).message.split("\n")[0],
                "the dForce simulation blew up: Shirt has lost its shape at frame 4");
        }
    },
    "another engine is active, or none"() {
        for (const engine of ["DzOtherEngine", null]) {
            const d = daz({ engine: engine, drape: () => 6 });
            const r = d.run([d.cloth("Shirt")]);
            assert.deepEqual([r.state, d.log.simulated.length, d.log.cleared.length], ["failed", 0, 0]);
            assert.equal(r.message, "dForce is not Daz Studio's active simulation engine");
        }
    },
    "its settings were lost by another script"() {
        const d = daz({ lost: true, drape: () => 6 });
        const r = d.run([d.cloth("Shirt")]);
        assert.deepEqual([r.state, d.log.simulated.length, d.log.cleared.length], ["failed", 0, 0]);
        assert.match(r.message, /settings are gone in this Daz Studio/);
    },
    "an exception once the earlier simulation is cleared: a failure that says so"() {
        const read = daz({ drape: () => { throw new Error("no geometry"); }, time: 5 });
        assert.deepEqual(read.run([read.cloth("Shirt")]).message.split("\n"), ["the simulation failed: no geometry", CLEARED, HINT]);
        const d = daz({ drape: () => 6, throws: "Device lost" });
        const r = d.run([d.cloth("Shirt")]);
        assert.deepEqual([r.state, r.message.split("\n")[0]], ["failed", "the simulation failed: Device lost"]);
    },
};
for (const [name, check] of Object.entries(cases)) {
    check();
    console.log("ok " + name);
}
