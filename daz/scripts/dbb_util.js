// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// Small helpers shared by the exporter, the importer and the mailbox link, so that dbb_link.js runs without loading
// the whole exporter (plan item 34). CommonJS module: const util = require("./dbb_util.js");
// No state: require() loads a file once per run, so anything kept here would be shared by every module that loads it.
// dbb_export.js exports the same names (DazBlenderMCP calls them there).
"use strict";

const PLUGIN_VERSION = "0.5.0";

function asciiJson(value, pretty) {
    // SPEC "Package layout": pure ASCII, because DzFile writes text as Latin-1.
    const text = pretty ? JSON.stringify(value, null, 2) : JSON.stringify(value);
    return text.replace(/[\u007f-\uffff]/g, function (c) {
        return "\\u" + ("0000" + c.charCodeAt(0).toString(16)).slice(-4);
    });
}

function writeText(path, text) {
    const f = new DzFile(path);
    if (!f.open(DzFile.WriteOnly | DzFile.Truncate)) {
        throw new Error("cannot write " + path);
    }
    f.write(text);
    f.close();
}

function readText(path) {
    const f = new DzFile(path);
    if (!f.exists() || !f.open(DzFile.ReadOnly)) {
        return null;
    }
    const text = f.read();
    f.close();
    return text;
}

function folderOf(path) {
    return String(path).replace(/\\/g, "/").replace(/\/+$/, "").replace(/\/[^\/]*$/, "");
}

module.exports = {
    PLUGIN_VERSION: PLUGIN_VERSION,
    asciiJson: asciiJson,
    writeText: writeText,
    readText: readText,
    folderOf: folderOf,
};
