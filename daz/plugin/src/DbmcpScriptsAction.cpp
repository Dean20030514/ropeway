// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

#include "DbmcpScriptsAction.h"

#include "RopewayCommon.h"

namespace {
bool g_allowed = false;  // raw DAZ Script for AI clients, this session only
bool g_ready = false;    // the plugin's first tick has run: Daz Studio is up
}  // namespace

namespace dbmcp {

bool scriptsAllowed()
{
    return g_ready && g_allowed;
}

void setSwitchReady()
{
    g_ready = true;
}

}  // namespace dbmcp

DbmcpAllowScriptsAction::DbmcpAllowScriptsAction()
    : DzAction(QStringLiteral("Allow AI Scripts (This Session)"),
               QStringLiteral("Lets AI assistants connected through DazBlenderMCP run DAZ Script in Daz Studio until "
                              "Daz Studio closes. Off whenever Daz Studio starts."))
{
    setObjectName(QStringLiteral("DbmcpAllowScriptsAction"));
    setCheckable(true);
    setChecked(false);
}

void DbmcpAllowScriptsAction::executeAction()
{
    apply(isChecked());
}

void DbmcpAllowScriptsAction::toggleAction(bool onOff)
{
    apply(onOff);
}

void DbmcpAllowScriptsAction::apply(bool onOff)
{
    if (onOff && !g_ready) {
        // a state restored while Daz Studio starts is not the user's choice for this session
        setChecked(false);
        g_allowed = false;
        return;
    }
    if (g_allowed == onOff) {
        return;
    }
    g_allowed = onOff;
    ropeway::note(QStringLiteral("raw DAZ Script for AI clients turned %1 for this session")
                      .arg(onOff ? QStringLiteral("on") : QStringLiteral("off")));
}
