// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

#include "DbbActions.h"

#include <dzapp.h>
#include <dzcontentmgr.h>
#include <dzscript.h>

#include <QApplication>
#include <QDir>
#include <QFileInfo>
#include <QMessageBox>
#include <QVariantMap>

namespace {

const char kScriptsFolder[] = "Scripts/DazBlenderBridge/";
const char kScriptsEnv[] = "DBB_SCRIPTS";  // tests: the folder with the scripts (the repository's, or none)

// With -noPrompt Daz Studio closes as soon as a dialog opens, and the scripts open theirs: log instead.
bool canPrompt()
{
    return dzApp && dzApp->showPrompts();
}

void tell(const QString &title, const QString &text)
{
    dbb::note(QStringLiteral("%1: %2").arg(title, QString(text).replace(QLatin1Char('\n'), QLatin1Char(' '))), true);
    if (canPrompt()) {
        QMessageBox::warning(QApplication::activeWindow(), title, text);
    }
}

}  // namespace

namespace dbb {

QString scriptPath(const QString &fileName)
{
    return QString::fromLatin1(kScriptsFolder) + fileName;
}

QString findScript(const QString &fileName)
{
    const QString env = qEnvironmentVariable(kScriptsEnv);
    if (!env.isEmpty()) {
        const QString path = QDir::cleanPath(QDir::fromNativeSeparators(env) + QStringLiteral("/") + fileName);
        return QFileInfo::exists(path) ? path : QString();
    }
    DzContentMgr *content = dzApp ? dzApp->getContentMgr() : nullptr;
    return content ? content->findFile(scriptPath(fileName), DzContentMgr::NativeAndBuiltInDirs) : QString();
}

void note(const QString &text, bool warning)
{
    if (!dzApp) {
        return;
    }
    const QString line = QStringLiteral("DazBlenderBridge: ") + text;
    if (warning) {
        dzApp->warning(line);
    } else {
        dzApp->log(line);
    }
    dzApp->flushLogBuffer();
}

}  // namespace dbb

DbbScriptAction::DbbScriptAction(const QString &text, const QString &desc, const QString &script,
                                 const QVariantList &args)
    : DzAction(text, desc), m_script(script), m_args(args)
{
}

void DbbScriptAction::executeAction()
{
    const QString title = QString(text()).remove(QStringLiteral("...")).remove(QLatin1Char('&'));
    const QString path = dbb::findScript(m_script);
    if (path.isEmpty()) {
        tell(title, QStringLiteral("%1 was not found in Daz Studio's content directories.\n\n"
                                   "Run install.cmd from the Ferry release, or copy the Content folder of the release "
                                   "into a content directory (Edit > Preferences > Content > Content Directory Manager "
                                   "lists them).")
                        .arg(dbb::scriptPath(m_script)));
        return;
    }
    if (!canPrompt()) {
        dbb::note(QStringLiteral("%1: prompts are off (-noPrompt), so %2 was not run").arg(title, path));
        return;
    }
    dbb::note(QStringLiteral("%1: running %2").arg(title, path));
    QString error;
    DzScript *script = new DzScript();
    script->ref();
    if (!script->loadFromFile(path)) {
        error = QStringLiteral("cannot read %1").arg(path);
    } else if (!(m_args.isEmpty() ? script->execute() : script->execute(m_args))) {
        error = QStringLiteral("%1 (line %2)").arg(script->errorMessage()).arg(script->errorLine());
    }
    script->unref();
    if (!error.isEmpty()) {
        tell(title, QStringLiteral("%1 stopped: %2").arg(path, error));
    }
}

DbbSendToBlenderAction::DbbSendToBlenderAction()
    : DbbScriptAction(QStringLiteral("Send to Blender..."),
                      QStringLiteral("Exports the selected figures and props for Blender, which imports them right "
                                     "away when it listens (Ferry)."),
                      QStringLiteral("Send to Blender.dsa"))
{
    setObjectName(QStringLiteral("DbbSendToBlenderAction"));
}

DbbQuickSendToBlenderAction::DbbQuickSendToBlenderAction()
    : DbbScriptAction(QStringLiteral("Send to Blender"),
                      QStringLiteral("Sends the selected figures and props to Blender with the settings used last time, "
                                     "without the options dialog (Ferry)."),
                      QStringLiteral("Send to Blender.dsa"),
                      {QVariantMap{{QStringLiteral("quick"), true}}})
{
    setObjectName(QStringLiteral("DbbQuickSendToBlenderAction"));
}

DbbQuickSendPoseToBlenderAction::DbbQuickSendPoseToBlenderAction()
    : DbbScriptAction(QStringLiteral("Send Pose to Blender"),
                      QStringLiteral("Sends only the pose and animation of the selected figures, which are in Blender "
                                     "already, with the settings used last time (Ferry)."),
                      QStringLiteral("Send to Blender.dsa"),
                      {QVariantMap{{QStringLiteral("quick"), true}, {QStringLiteral("poseOnly"), true}}})
{
    setObjectName(QStringLiteral("DbbQuickSendPoseToBlenderAction"));
}

DbbLoadFromBlenderAction::DbbLoadFromBlenderAction()
    : DbbScriptAction(QStringLiteral("Load from Blender..."),
                      QStringLiteral("Loads the morphs, pose, animation and clothing Blender sent (Ferry)."),
                      QStringLiteral("Load from Blender.dsa"))
{
    setObjectName(QStringLiteral("DbbLoadFromBlenderAction"));
}
