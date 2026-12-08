// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The plugin's menu items (plan item 11.1): "Send to Blender..." and "Load from Blender..." under File > Send To,
// where Daz Studio's own bridges put theirs, the one-click "Send to Blender" (plan item 12.1: the same script with
// {quick: true}, which sends with the settings saved last time) and "Send Pose to Blender" (plan item 14.2: {quick:
// true, poseOnly: true}, the pose and animation of figures already in Blender). Each runs its DAZ script, found where the plugin's
// listener finds Load from Blender.dsa. Texts stay English in code (the sibling Chinese translation translates them at
// paint time); the menu path stays English because Daz saves it into menus.dsx, and a translated segment makes Daz
// add a second menu.
#pragma once

#include <dzaction.h>

#include <QString>
#include <QVariantList>

namespace dbb {

// "Scripts/DazBlenderBridge/<fileName>": where the scripts sit in a content directory.
QString scriptPath(const QString &fileName);

// The script `fileName` (such as "Load from Blender.dsa"): in the folder $DBB_SCRIPTS names when that is set (tests),
// else scriptPath(fileName) in Daz Studio's native and built-in content directories. Empty when it is not there.
QString findScript(const QString &fileName);

// A line in Daz Studio's log, flushed at once so it is there even after a crash ("DazBlenderBridge: <text>").
void note(const QString &text, bool warning = false);

}  // namespace dbb

class DbbScriptAction : public DzAction
{
    Q_OBJECT
public:
    QString getActionGroup() const override { return QStringLiteral("Bridges"); }
    QString getDefaultMenuPath() const override { return QStringLiteral("&File/Send To"); }

protected:
    DbbScriptAction(const QString &text, const QString &desc, const QString &script, const QVariantList &args = {});
    void executeAction() override;

private:
    QString m_script;     // the script's file name in Scripts/DazBlenderBridge
    QVariantList m_args;  // getArguments() of the script; empty: none
};

class DbbSendToBlenderAction : public DbbScriptAction
{
    Q_OBJECT
public:
    DbbSendToBlenderAction();
};

class DbbQuickSendToBlenderAction : public DbbScriptAction
{
    Q_OBJECT
public:
    DbbQuickSendToBlenderAction();
};

class DbbQuickSendPoseToBlenderAction : public DbbScriptAction
{
    Q_OBJECT
public:
    DbbQuickSendPoseToBlenderAction();
};

class DbbLoadFromBlenderAction : public DbbScriptAction
{
    Q_OBJECT
public:
    DbbLoadFromBlenderAction();
};
