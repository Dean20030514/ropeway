// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// The user's switch for raw DAZ Script from AI clients (plan item 2; SPEC.md M16): a checkable action under
// Connect > Ropeway, off whenever Daz Studio starts and never saved. Its text stays English in code; DAZ汉化
// translates it at paint time, and the menu path stays English because Daz saves it into menus.dsx.
#pragma once

#include <dzaction.h>

namespace dbmcp {
// Whether the user turned raw DAZ Script on for this session.
bool scriptsAllowed();
// Called by the plugin once Daz Studio runs: from then on the switch follows the user. Before that a checked state
// Daz may restore is undone, so a session always starts with the switch off.
void setSwitchReady();
}  // namespace dbmcp

class DbmcpAllowScriptsAction : public DzAction
{
    Q_OBJECT
public:
    DbmcpAllowScriptsAction();

    QString getActionGroup() const override { return QStringLiteral("Ropeway"); }
    QString getDefaultMenuPath() const override { return QStringLiteral("C&onnect/Ropeway"); }

protected:
    void executeAction() override;
    void toggleAction(bool onOff) override;

private:
    void apply(bool onOff);
};
