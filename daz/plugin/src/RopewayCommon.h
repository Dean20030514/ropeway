// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// What every source of the plugin uses: its lines in Daz Studio's log.
#pragma once

#include <dzapp.h>

#include <QString>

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

}  // namespace ropeway
