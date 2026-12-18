// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The DazBlenderBridge plugin for Daz Studio 6: Daz Studio's listener on the one-click mailbox (format/SPEC.md
// "Mailbox"). While Load from Blender.dsa can be found it announces itself in presence/, claims requests Blender
// puts in to-daz/ (by their marker) and hands each one to that script ({claimed, mailbox}), which loads the package,
// replies and removes the request and its marker.
// Everything else stays in DAZ Script; without this plugin the user loads the same requests with Load from Blender.
// It also adds the menu items File > Send To > Send to Blender, Send Pose to Blender, Send to Blender... and Load from
// Blender... (DbbActions.h).
#include "DbbActions.h"
#include "DbbMailbox.h"

#include <dzapp.h>
#include <dzappsettings.h>
#include <dzplugin.h>
#include <dzrendermgr.h>
#include <dzscript.h>
#include <dzversion.h>

#include <QApplication>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QTimer>

#include <exception>
#include <memory>

namespace {

constexpr int kTickMs = 500;  // how often the inbox is looked at
const char kLoadScript[] = "Load from Blender.dsa";
const char kSettings[] = "DazBlenderBridge/Link";  // the same setting dbb_link.js root() reads

using dbb::note;

class DbbPlugin : public DzPlugin
{
public:
    DbbPlugin()
        // the name stays "DazBlenderBridge" (tests find the plugin by it); author and description say Ferry
        : DzPlugin(QStringLiteral("DazBlenderBridge"), QStringLiteral("Ferry contributors"),
                   QStringLiteral("Ferry: adds File > Send To > Send to Blender (one click, last settings), Send Pose "
                                  "to Blender (the pose and animation only), Send to Blender... and Load from "
                                  "Blender..., and loads "
                                  "what Blender's Ferry add-on sends (Send to Daz) without a click: it watches the local "
                                  "mailbox folder and runs Load from Blender for each request."),
                   DBB_VERSION_MAJOR, DBB_VERSION_MINOR, DBB_VERSION_PATCH, 0)
    {
    }

protected:
    void startup() override
    {
        DzPlugin::startup();
        m_started = QDateTime::currentDateTimeUtc();
        m_timer = std::make_unique<QTimer>();
        m_timer->setInterval(kTickMs);
        QObject::connect(m_timer.get(), &QTimer::timeout, [this] { safeTick(); });
        m_timer->start();
        note(QStringLiteral("plugin %1 started").arg(QStringLiteral(DBB_PLUGIN_VERSION)));
    }

    void shutdown() override
    {
        if (m_timer) {
            m_timer->stop();
            m_timer.reset();
        }
        stopListening(QStringLiteral("Daz Studio is closing"));
        DzPlugin::shutdown();
    }

private:
    void safeTick()
    {
        // an exception must never leave a plugin slot: Daz Studio would go down with it
        try {
            tick();
        } catch (const std::exception &e) {
            note(QStringLiteral("error: %1").arg(QString::fromLocal8Bit(e.what())), true);
        } catch (...) {
            note(QStringLiteral("unknown error"), true);
        }
    }

    void tick()
    {
        if (m_running || !dzApp || !dzApp->isRunning() || dzApp->isClosing()) {
            return;
        }
        const QDateTime now = QDateTime::currentDateTimeUtc();
        if (!m_refreshed.isValid() || m_refreshed.elapsed() >= dbb::kRefreshMs - kTickMs) {
            refresh(now);
            m_refreshed.start();
        }
        if (!m_mailbox || uiBusy()) {
            return;  // requests wait in the inbox; Blender never takes them back
        }
        for (const QString &request : m_mailbox->pending(now)) {
            const QString claimed = dbb::claim(request);
            if (!claimed.isEmpty()) {  // empty: another Daz Studio was faster, or the file is gone
                load(claimed);
                return;  // one per tick, so Daz Studio stays responsive between packages
            }
        }
    }

    // Busy: a dialog is open, a render runs, or Daz Studio shows its busy cursor (loading, saving, a script).
    static bool uiBusy()
    {
        if (QApplication::activeModalWidget() || QApplication::activePopupWidget() || QApplication::overrideCursor()) {
            return true;
        }
        DzRenderMgr *render = dzApp->getRenderMgr();
        return render && render->isRendering();
    }

    static QString mailboxRoot()
    {
        const QString set = DzAppSettings(QString::fromLatin1(kSettings)).getStringValue(QStringLiteral("mailbox"));
        return set.isEmpty() ? dbb::defaultRoot() : QDir::cleanPath(QDir::fromNativeSeparators(set));
    }

    // Every few seconds: follow the mailbox setting, check the script is still there, rewrite the presence.
    void refresh(const QDateTime &now)
    {
        const QString script = dbb::findScript(QString::fromLatin1(kLoadScript));
        if (script.isEmpty()) {
            stopListening(QStringLiteral("%1 not found").arg(dbb::scriptPath(QString::fromLatin1(kLoadScript))));
            return;
        }
        const QString root = mailboxRoot();
        if (m_mailbox && m_mailbox->root() != QDir::cleanPath(root)) {
            stopListening(QStringLiteral("the mailbox moved"));
        }
        if (!m_mailbox) {
            const QJsonObject program{{QStringLiteral("app"), QStringLiteral("DAZ Studio")},
                                      {QStringLiteral("app_version"), DzApp::getLongVersionString()},
                                      {QStringLiteral("plugin_version"), QStringLiteral(DBB_PLUGIN_VERSION)}};
            m_mailbox = std::make_unique<dbb::Mailbox>(root, program, QCoreApplication::applicationPid(), m_started);
        }
        const bool written = m_mailbox->writePresence(now);
        if (!written && m_lastError != m_mailbox->lastError()) {
            m_lastError = m_mailbox->lastError();
            note(m_lastError, true);
        }
        if (written && (!m_listening || script != m_script)) {
            note(QStringLiteral("listening on %1 (script %2)").arg(m_mailbox->root(), script));
            m_listening = true;
            m_lastError.clear();
        }
        m_script = script;
    }

    void stopListening(const QString &why)
    {
        if (m_mailbox) {
            m_mailbox->removePresence();
            m_mailbox.reset();
        }
        if (m_listening) {
            note(QStringLiteral("stopped listening: %1").arg(why));
        }
        m_listening = false;
    }

    // Hand a claimed request (its path; the plugin holds its marker) to Load from Blender.dsa, which loads it, replies
    // and removes the request and then the marker.
    void load(const QString &claimed)
    {
        m_running = true;
        const QString id = dbb::requestIdOf(claimed);
        QElapsedTimer clock;
        clock.start();
        note(QStringLiteral("loading request %1").arg(id));
        QString error;
        DzScript *script = new DzScript();
        script->ref();
        if (!script->loadFromFile(m_script)) {
            error = QStringLiteral("cannot read %1").arg(m_script);
        } else {
            const QVariantMap args{{QStringLiteral("claimed"), claimed}, {QStringLiteral("mailbox"), m_mailbox->root()}};
            if (!script->execute(QVariantList{args})) {
                error = QStringLiteral("%1 (line %2)").arg(script->errorMessage()).arg(script->errorLine());
            }
        }
        script->unref();
        if (QFile::exists(claimed)) {
            // the script stopped before its reply (it removes the request only after replying): tell Blender here
            const QString message = QStringLiteral("Daz Studio could not run Load from Blender: %1")
                                        .arg(error.isEmpty() ? QStringLiteral("it left the request unanswered") : error);
            if (!m_mailbox->writeReply(id, false, message, {}, clock.elapsed() / 1000.0,
                                       QDateTime::currentDateTimeUtc())) {
                note(m_mailbox->lastError(), true);
            }
            note(message, true);
        } else {
            note(QStringLiteral("request %1 done in %2 s").arg(id).arg(clock.elapsed() / 1000.0, 0, 'f', 1));
        }
        dbb::finish(claimed);  // drop the request if still there, and the marker, so neither is left behind
        m_running = false;
    }

    std::unique_ptr<QTimer> m_timer;
    std::unique_ptr<dbb::Mailbox> m_mailbox;
    QDateTime m_started;
    QElapsedTimer m_refreshed;
    QString m_script;
    QString m_lastError;
    bool m_listening = false;
    bool m_running = false;
};

}  // namespace

DZ_CUSTOM_PLUGIN_DEFINITION(DbbPlugin)
DZ_PLUGIN_CLASS_GUID(DbbSendToBlenderAction, 6B159738-7BD5-4291-9FAB-DC11C35F82BD);
DZ_PLUGIN_CLASS_GUID(DbbLoadFromBlenderAction, E40B9BBD-2EA3-4DC2-A3C3-57AC6319F4AC);
DZ_PLUGIN_CLASS_GUID(DbbQuickSendToBlenderAction, 132D4F44-C078-407A-88F8-F29112E587FA);
DZ_PLUGIN_CLASS_GUID(DbbQuickSendPoseToBlenderAction, A4DF1974-9299-4AD9-9D98-35FF42355E32);
