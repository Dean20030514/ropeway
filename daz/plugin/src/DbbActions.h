// The plugin's menu items (plan item 11.1): "Send to Blender..." and "Load from Blender..." under File > Send To,
// where Daz Studio's own bridges put theirs. Each runs its DAZ script, found where the plugin's listener finds Load
// from Blender.dsa. Texts stay English in code (the sibling Chinese translation translates them at paint time); the
// menu path stays English because Daz saves it into menus.dsx, and a translated segment makes Daz add a second menu.
#pragma once

#include <dzaction.h>

#include <QString>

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
    DbbScriptAction(const QString &text, const QString &desc, const QString &script);
    void executeAction() override;

private:
    QString m_script;  // the script's file name in Scripts/DazBlenderBridge
};

class DbbSendToBlenderAction : public DbbScriptAction
{
    Q_OBJECT
public:
    DbbSendToBlenderAction();
};

class DbbLoadFromBlenderAction : public DbbScriptAction
{
    Q_OBJECT
public:
    DbbLoadFromBlenderAction();
};
