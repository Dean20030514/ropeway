// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The DazBlenderBridge plugin for Daz Studio 6: Daz Studio's listener on the mailbox (spec/MAILBOX.md) for packages.
// While Load from Blender.dsa can be found the mailbox library (crates/mailbox, behind
// crates/mailbox-c/qt/RopewayMailbox.h) announces it in presence/ and claims the packages Blender sends to Daz Studio;
// this file hands each one to that script ({claimed, mailbox}), which loads the package, replies and removes the request
// and its marker. Everything else stays in DAZ Script; without this plugin the user loads the same requests with Load
// from Blender.
// It also adds the menu items File > Send To > Send to Blender, Send Pose to Blender, Send to Blender... and Load from
// Blender... (DbbActions.h).
#include "DbbActions.h"
#include "RopewayMailbox.h"

#include <dzapp.h>
#include <dzappsettings.h>
#include <dzplugin.h>
#include <dzrendermgr.h>
#include <dzscript.h>
#include <dzversion.h>

#include <QApplication>
#include <QElapsedTimer>
#include <QFile>
#include <QTimer>

#include <exception>
#include <memory>

namespace {

constexpr int kTickMs = 500;     // how often the inbox is looked at
constexpr int kFollowMs = 5000;  // how often the script and the mailbox setting are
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
        if (!m_followed.isValid() || m_followed.elapsed() >= kFollowMs) {
            follow();
            m_followed.start();
        }
        if (!m_listener) {
            return;
        }
        logNotes();
        if (!m_listener->isWritten() || uiBusy()) {
            return;  // requests wait in the inbox; Blender never takes them back
        }
        if (const auto request = m_listener->next()) {
            load(*request);  // one per tick, so Daz Studio stays responsive between packages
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

    // Every few seconds: listen while the script is there, on the folder the setting names.
    void follow()
    {
        m_script = dbb::findScript(QString::fromLatin1(kLoadScript));
        if (m_script.isEmpty()) {
            stopListening(QStringLiteral("%1 not found").arg(dbb::scriptPath(QString::fromLatin1(kLoadScript))));
            return;
        }
        const QString folder = DzAppSettings(QString::fromLatin1(kSettings)).getStringValue(QStringLiteral("mailbox"));
        if (m_listener && folder != m_folder) {
            stopListening(QStringLiteral("the mailbox moved"));
        }
        if (m_listener) {
            return;
        }
        ropeway::Listener::Options options;
        options.root = folder;  // empty: the default one
        options.program = QJsonObject{{QStringLiteral("app"), QStringLiteral("DAZ Studio")},
                                      {QStringLiteral("app_version"), DzApp::getLongVersionString()},
                                      {QStringLiteral("plugin_version"), QStringLiteral(DBB_PLUGIN_VERSION)}};
        options.packages = true;
        options.part = QStringLiteral("packages");  // beside DazBlenderMCP's listener in this process
        QString error;
        m_folder = folder;
        m_listener = ropeway::Listener::start(options, QCoreApplication::applicationPid(), &error);
        if (!m_listener && error != m_lastError) {
            note(QStringLiteral("cannot listen: %1").arg(error), true);
        }
        m_lastError = error;
    }

    // What the library has to say (Daz Studio's log is not for its thread), and that it listens
    void logNotes()
    {
        QString text;
        bool warning = false;
        while (m_listener->takeNote(&text, &warning)) {
            note(text, warning);
        }
        if (m_listener->isWritten() && m_listeningWith != m_script) {
            note(QStringLiteral("listening on %1 (script %2)").arg(m_listener->root(), m_script));
            m_listeningWith = m_script;
        }
    }

    void stopListening(const QString &why)
    {
        m_listener.reset();  // removes the presence
        if (!m_listeningWith.isEmpty()) {
            note(QStringLiteral("stopped listening: %1").arg(why));
        }
        m_listeningWith.clear();
    }

    // Hand a claimed request (its file; the library holds its marker) to Load from Blender.dsa, which loads it, replies
    // and removes the request and then the marker.
    void load(const ropeway::Request &request)
    {
        m_running = true;
        struct Done {
            bool &running;
            ~Done() { running = false; }  // also when something below throws: never stop taking packages for good
        } done{m_running};
        QElapsedTimer clock;
        clock.start();
        note(QStringLiteral("loading request %1").arg(request.id));
        QString error;
        DzScript *script = new DzScript();
        script->ref();
        if (!script->loadFromFile(m_script)) {
            error = QStringLiteral("cannot read %1").arg(m_script);
        } else {
            const QVariantMap args{{QStringLiteral("claimed"), request.path},
                                   {QStringLiteral("mailbox"), m_listener->root()}};
            if (!script->execute(QVariantList{args})) {
                error = QStringLiteral("%1 (line %2)").arg(script->errorMessage()).arg(script->errorLine());
            }
        }
        script->unref();
        QByteArray outcome;  // empty: the script replied
        if (QFile::exists(request.path)) {
            // the script stopped before its reply (it removes the request only after replying): tell Blender here
            const QString message = QStringLiteral("Daz Studio could not run Load from Blender: %1")
                                        .arg(error.isEmpty() ? QStringLiteral("it left the request unanswered") : error);
            outcome = ropeway::toolError(QStringLiteral("failed"), message);
            note(message, true);
        } else {
            note(QStringLiteral("request %1 done in %2 s").arg(request.id).arg(clock.elapsed() / 1000.0, 0, 'f', 1));
        }
        m_listener->finish(outcome, {});  // also drops the marker, so nothing is left behind
    }

    std::unique_ptr<QTimer> m_timer;
    std::unique_ptr<ropeway::Listener> m_listener;
    QElapsedTimer m_followed;
    QString m_script;         // Load from Blender.dsa; empty: not found
    QString m_folder;         // the mailbox setting m_listener was started with
    QString m_listeningWith;  // the script of the last "listening on" line in the log; empty: not listening
    QString m_lastError;
    bool m_running = false;
};

}  // namespace

DZ_CUSTOM_PLUGIN_DEFINITION(DbbPlugin)
DZ_PLUGIN_CLASS_GUID(DbbSendToBlenderAction, 6B159738-7BD5-4291-9FAB-DC11C35F82BD);
DZ_PLUGIN_CLASS_GUID(DbbLoadFromBlenderAction, E40B9BBD-2EA3-4DC2-A3C3-57AC6319F4AC);
DZ_PLUGIN_CLASS_GUID(DbbQuickSendToBlenderAction, 132D4F44-C078-407A-88F8-F29112E587FA);
DZ_PLUGIN_CLASS_GUID(DbbQuickSendPoseToBlenderAction, A4DF1974-9299-4AD9-9D98-35FF42355E32);
