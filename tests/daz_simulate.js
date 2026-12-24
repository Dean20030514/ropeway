// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// daz/scripts/dbb_simulate.js (root plan item 84) under Node with stand-ins for Daz Studio's objects: what cannot be
// made to happen in a live run (the user cancels, dForce fails, a vertex without a place) and that the settings and the
// time come back every time. Run by crates/ropeway/tests/daz_simulate.rs; live: tests/daz/simulate_g9.dsa.
// node tests/daz_simulate.js
"use strict";

const assert = require("assert").strict;
const dforce = require("../daz/scripts/dbb_simulate.js");

const STEP = 160;

// A scene of its own for one case. `how`: { code: simulate()'s answer, ended: simulationFinished's value (null: no
// signal), error: simulationError's text, drape(frame): cm every vertex falls, frames: the setting, time: frame now }
function daz(how) {
    const log = { simulated: [], cleared: 0, slots: [] };
    const state = { time: (how.time || 0) * STEP, draped: false };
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
            const tell = (signal, value) => log.slots.filter((s) => s.signal === signal).forEach((s) => s.fn(value));
            if (how.error) { tell("simulationError(QString)", how.error); }
            if (how.code) { return { valueOf: () => how.code }; }
            state.draped = how.ended !== false;
            state.time = 0; // the simulation leaves the timeline somewhere else
            if (how.ended !== null) { tell("simulationFinished(bool)", how.ended !== false); }
            return { valueOf: () => 0 };
        },
    };
    globalThis.App = { getSimulationMgr: () => manager };
    globalThis.Scene = {
        getTime: () => state.time, setTime: (t) => { state.time = t; }, getTimeStep: () => STEP,
        getPlayRange: () => ({ start: 0, end: (how.last || 0) * STEP }),
    };
    globalThis.connect = (sender, signal, fn) => { log.slots.push({ sender: sender, signal: signal, fn: fn }); };
    globalThis.disconnect = (sender, signal, fn) => {
        log.slots = log.slots.filter((s) => !(s.sender === sender && s.signal === signal && s.fn === fn));
    };
    function cloth(label, more) {
        const o = Object.assign({ type: 1, frozen: false, visible: true, vertices: 4 }, more);
        const modifier = { inherits: (cls) => cls === "DzDForceModifier", getSimulationObjectType: () => o.type,
            getFreezeSimulation: () => o.frozen, clearSimulationData: () => { log.cleared += 1; state.draped = false; } };
        const fall = () => state.draped ? how.drape(state.time / STEP) : 0;
        const object = { getNumModifiers: () => 1, getModifier: () => modifier, forceCacheUpdate: () => {},
            getCachedGeom: () => ({ getNumVertices: () => o.vertices,
                getVertex: (i) => ({ x: i, y: 100 - (i === 0 ? fall() : 0), z: 0 }) }) };
        return { getLabel: () => label, getObject: () => object, isVisible: () => o.visible };
    }
    function run(nodes, opts) {
        const before = [setting.value, state.time];
        const r = dforce.run(nodes, Object.assign({ animation: false, settle: () => {} }, opts));
        assert.deepEqual([setting.value, state.time], before, "the setting and the time are as they were");
        assert.deepEqual(log.slots, [], "no slot is left connected");
        return r;
    }
    return { log: log, cloth: cloth, run: run, now: () => [setting.value, state.time / STEP] };
}

const cases = {
    "a pose: the current frame is simulated, then the user's setting is back"() {
        const d = daz({ drape: () => 6, time: 12 });
        const r = d.run([d.cloth("Shirt"), d.cloth("Body", { type: 0 })]);
        assert.deepEqual([r.state, r.message, r.objects], ["done", "", ["Shirt"]]);
        assert.deepEqual(d.log.simulated, [{ frames: 0, time: 12 }]);
        assert.equal(d.log.cleared, 1);
    },
    "an animation: the play range"() {
        const d = daz({ drape: (f) => f / 10, last: 100, time: 7 });
        assert.equal(d.run([d.cloth("Shirt")], { animation: true }).state, "done");
        assert.deepEqual(d.log.simulated, [{ frames: 1, time: 7 }]);
    },
    "nothing that dForce can move: Daz Studio is not asked"() {
        const d = daz({ drape: () => 6 });
        const none = [d.cloth("Body", { type: 0 }), d.cloth("Frozen", { frozen: true }), d.cloth("Hidden", { visible: false }),
            { getLabel: () => "Group", isVisible: () => true }];
        const r = d.run(none);
        assert.deepEqual([r.state, r.objects, d.log.simulated.length, d.log.cleared], ["none", [], 0, 0]);
        assert.match(r.message, /^nothing to simulate/);
    },
    "Daz Studio finds nothing to simulate (98)"() {
        const d = daz({ code: 98, drape: () => 6 });
        assert.equal(d.run([d.cloth("Shirt")]).state, "none");
    },
    "the user cancels it"() {
        const d = daz({ ended: false, drape: () => 6, time: 3 });
        const r = d.run([d.cloth("Shirt")]);
        assert.equal(r.state, "failed");
        assert.match(r.message, /cancelled/);
    },
    "dForce fails, with its reason"() {
        for (const how of [{ code: 5 }, { ended: false }, { ended: null }]) {
            const d = daz(Object.assign({ error: "Device lost\nmore", drape: () => 6, time: 3 }, how));
            const r = d.run([d.cloth("Shirt")]);
            assert.deepEqual([r.state, r.message], ["failed", "dForce did not finish: Device lost"]);
        }
    },
    "blown up: farther than the limit from the pose, at the frame it is worst"() {
        const d = daz({ drape: (f) => f === 40 ? 31 : 6, last: 40, time: 2 });
        const r = d.run([d.cloth("Trousers", { vertices: 0 }), d.cloth("Shirt")], { animation: true });
        assert.equal(r.state, "failed");
        assert.match(r.message, /Shirt is 31 cm from its pose at frame 40 \(more than 30 cm\)\. Clear Simulation Data/);
        assert.equal(daz({ drape: () => 29 }).log.simulated.length, 0);
        const near = daz({ drape: () => 29 });
        assert.equal(near.run([near.cloth("Shirt")]).state, "done");
        assert.equal(near.run([near.cloth("Shirt")], { limitCm: 5 }).state, "failed");
    },
    "blown up: a vertex without a place"() {
        const d = daz({ drape: () => NaN });
        assert.match(d.run([d.cloth("Shirt")]).message, /Shirt is far from its pose/);
    },
    "another engine is active, or none"() {
        for (const engine of ["DzOtherEngine", null]) {
            const d = daz({ engine: engine, drape: () => 6 });
            const r = d.run([d.cloth("Shirt")]);
            assert.deepEqual([r.state, d.log.simulated.length], ["failed", 0]);
            assert.match(r.message, /not Daz Studio's active simulation engine/);
        }
    },
    "its settings were lost by another script"() {
        const d = daz({ lost: true, drape: () => 6 });
        const r = d.run([d.cloth("Shirt")]);
        assert.deepEqual([r.state, d.log.simulated.length], ["failed", 0]);
        assert.match(r.message, /settings are gone in this Daz Studio/);
    },
    "an exception still puts everything back"() {
        const d = daz({ drape: () => { throw new Error("no geometry"); }, time: 5 });
        assert.throws(() => d.run([d.cloth("Shirt")]), /no geometry/);
        assert.deepEqual([d.log.slots, d.now()], [[], [2, 5]]);
    },
};

for (const [name, check] of Object.entries(cases)) {
    check();
    console.log("ok " + name);
}
