// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// What every source of the plugin uses: its lines in Daz Studio's log and its environment variables.
#pragma once

#include <dzapp.h>

#include <QString>

#include <initializer_list>

namespace ropeway {

// A line in Daz Studio's log ("Ropeway: <text>"). Daz Studio buffers its log; the plugin's few lines go to disk at once,
// so they are there even after a crash.
inline void note(const QString &text, bool warning = false)
{
    if (!dzApp) {
        return;
    }
    const QString line = QStringLiteral("Ropeway: ") + text;
    if (warning) {
        dzApp->warning(line);
    } else {
        dzApp->log(line);
    }
    dzApp->flushLogBuffer();
}

// The first of the environment variables `names` that is set and not empty (the new name first, then the old ones);
// `value` gets its value. Null: none is.
inline const char *firstSet(std::initializer_list<const char *> names, QString *value)
{
    for (const char *name : names) {
        *value = qEnvironmentVariable(name);
        if (!value->isEmpty()) {
            return name;
        }
    }
    return nullptr;
}

}  // namespace ropeway
