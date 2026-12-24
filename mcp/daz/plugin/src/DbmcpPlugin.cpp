// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The DazBlenderMCP plugin for Daz Studio 6: Daz Studio's listener on the mailbox (spec/MAILBOX.md) for tool calls. The
// mailbox library (crates/mailbox, behind crates/mailbox-c/qt/RopewayMailbox.h) announces it in presence/, claims the
// requests the MCP server puts into its inbox and writes the replies; this file runs each tool as DAZ Script on the main
// thread (daz/plugin/scripts/dbmcp_tools.dsa, built into this DLL). It claims nothing while Daz Studio is busy (M13): a
// dialog, a render, a scene loading, a running tool; its presence says why, for a dialog with its title, text and
// buttons (read only: the plugin never clicks one).
//
// Environment (tests and sibling repositories): ROPEWAY_MAILBOX moves the mailbox (M1, older names there);
// ROPEWAY_LISTEN=0 (older name DBMCP_LISTEN) keeps the plugin from listening at all (no presence, no claims);
// DBMCP_SCRIPTS names a folder whose dbmcp_tools.dsa is run in place of the built-in one (live tests of the repository's
// script without reinstalling the DLL).
#include "DbmcpBusy.h"
#include "DbmcpScriptsAction.h"
#include "RopewayMailbox.h"

#include <dzapp.h>
#include <dzplugin.h>
#include <dzprogress.h>
#include <dzrendermgr.h>
#include <dzscene.h>
#include <dzscript.h>
#include <dzversion.h>

#include <QApplication>
#include <QDir>
#include <QFile>
#include <QTimer>

#include <exception>
#include <memory>

namespace {

constexpr int kTickMs = 100;  // how often the inbox is looked at
const char *const kListenEnvs[] = {"ROPEWAY_LISTEN", "DBMCP_LISTEN"};  // the first one set counts
const char kScriptsEnv[] = "DBMCP_SCRIPTS";
const char kScriptName[] = "dbmcp_tools.dsa";
const char kScriptResource[] = ":/dbmcp/dbmcp_tools.dsa";
const char kRawTool[] = "run_daz_script";

const QStringList &toolNames()
{
    // The tools dbmcp_tools.dsa answers; search_content runs in the MCP server itself (SPEC.md S15)
    static const QStringList names{QStringLiteral("capture_viewport"), QStringLiteral("create_node"),
                                   QStringLiteral("delete_nodes"),     QStringLiteral("export_file"),
                                   QStringLiteral("export_to_blender"), QStringLiteral("find_properties"),
                                   QStringLiteral("frame_camera"),     QStringLiteral("get_app_info"),
                                   QStringLiteral("get_node_details"), QStringLiteral("get_scene_summary"),
                                   QStringLiteral("load_content"),     QStringLiteral("load_from_blender"),
                                   QStringLiteral("render_image"),     QString::fromLatin1(kRawTool),
                                   QStringLiteral("save_scene"),       QStringLiteral("set_environment"),
                                   QStringLiteral("set_keyframes"),    QStringLiteral("set_properties"),
                                   QStringLiteral("set_surface")};
    return names;
}

// M13: a busy_reason of the given kind without details
QJsonObject reasonOf(const char *kind)
{
    return QJsonObject{{QStringLiteral("kind"), QString::fromLatin1(kind)}};
}

// Daz Studio buffers its log; the plugin's few lines go to disk at once, so they are there even after a crash
void note(const QString &text, bool warning = false)
{
    const QString line = QStringLiteral("DazBlenderMCP: ") + text;
    if (warning) {
        dzApp->warning(line);
    } else {
        dzApp->log(line);
    }
    dzApp->flushLogBuffer();
}

// The variable that says not to listen, or null
const char *listeningOff()
{
    for (const char *name : kListenEnvs) {
        const QString value = qEnvironmentVariable(name);
        if (!value.isEmpty()) {
            return value == QLatin1String("0") ? name : nullptr;
        }
    }
    return nullptr;
}

class DbmcpPlugin : public DzPlugin
{
public:
    DbmcpPlugin()
        : DzPlugin(QStringLiteral("DazBlenderMCP"), QStringLiteral("DazBlenderMCP contributors"),
                   QStringLiteral("Lets AI assistants operate Daz Studio through the DazBlenderMCP server: it watches "
                                  "a local mailbox folder and runs the server's tools (scene summary, node details, "
                                  "viewport capture; DAZ Script only after Connect > DazBlenderMCP > Allow AI Scripts)."),
                   DBMCP_VERSION_MAJOR, DBMCP_VERSION_MINOR, DBMCP_VERSION_PATCH, 0)
    {
    }

protected:
    void startup() override
    {
        DzPlugin::startup();
        if (const char *off = listeningOff()) {
            note(QStringLiteral("plugin %1 started, not listening (%2=0)")
                     .arg(QStringLiteral(DBMCP_PLUGIN_VERSION), QLatin1String(off)));
            return;
        }
        m_timer = std::make_unique<QTimer>();
        m_timer->setInterval(kTickMs);
        QObject::connect(m_timer.get(), &QTimer::timeout, [this] { safeTick(); });
        m_timer->start();
        note(QStringLiteral("plugin %1 started").arg(QStringLiteral(DBMCP_PLUGIN_VERSION)));
    }

    void shutdown() override
    {
        if (m_timer) {
            m_timer->stop();
            m_timer.reset();
        }
        if (m_listener) {
            m_listener.reset();  // removes the presence (M6)
            note(QStringLiteral("stopped listening: Daz Studio is closing"));
        }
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
        if (!dzApp || !dzApp->isRunning() || dzApp->isClosing()) {
            return;
        }
        dbmcp::setSwitchReady();
        if (!m_listener && !listen()) {
            return;
        }
        logNotes();
        // during a tool's own run this tick comes from a nested event loop (a render's progress, a dialog): stay
        // busy, never start a second script (re-entering DzScript::execute deadlocks)
        const QJsonObject reason = m_running ? runningReason() : uiBusy();
        m_listener->setBusy(reason);
        if (!reason.isEmpty() || !m_listener->isWritten()) {
            return;  // requests wait in the inbox; the server withdraws those nobody claims (M9, M13)
        }
        if (const auto request = m_listener->next()) {
            handle(*request);  // one per tick, so Daz Studio stays responsive between calls
        }
    }

    bool listen()
    {
        ropeway::Listener::Options options;
        options.program = QJsonObject{{QStringLiteral("app"), QStringLiteral("DAZ Studio")},
                                      {QStringLiteral("app_version"), DzApp::getLongVersionString()},
                                      {QStringLiteral("plugin_version"), QStringLiteral(DBMCP_PLUGIN_VERSION)}};
        options.tools = toolNames();
        QString error;
        m_listener = ropeway::Listener::start(options, QCoreApplication::applicationPid(), &error);
        if (!m_listener) {
            m_timer->stop();  // trying again changes nothing
            note(QStringLiteral("cannot listen: %1").arg(error), true);
        }
        return m_listener != nullptr;
    }

    // What the library has to say (Daz Studio's log is not for its thread), and once that it listens
    void logNotes()
    {
        QString text;
        bool warning = false;
        while (m_listener->takeNote(&text, &warning)) {
            note(text, warning);
        }
        if (!m_listening && m_listener->isWritten()) {
            note(QStringLiteral("listening on %1 (tools: %2)").arg(m_listener->root(), scriptSource()));
            m_listening = true;
        }
    }

    // Busy (D2, M13): why Daz Studio cannot run a tool now, as a busy_reason; empty when it can. In this order: a
    // modal dialog (with its title, text and buttons), a popup, a render, the scene loading or clearing, a progress
    // bar or progress window (loading, saving, a script), the busy cursor. The dialog's details are read only while
    // one shows, and only read: nothing here clicks, closes or changes a widget.
    static QJsonObject uiBusy()
    {
        const bool progress = DzProgress::isActive();
        const QJsonObject dialog = dbmcp::modalDialogReason(progress);
        if (!dialog.isEmpty()) {
            return dialog;
        }
        if (QApplication::activePopupWidget()) {
            return reasonOf("popup");
        }
        DzRenderMgr *render = dzApp->getRenderMgr();
        if (render && render->isRendering()) {
            return reasonOf("render");
        }
        if (dzScene && (dzScene->isLoading() || dzScene->isClearing())) {
            return reasonOf("loading");
        }
        if (progress || QApplication::activeModalWidget()) {  // the modal widget: a progress window
            return reasonOf("progress");
        }
        if (QApplication::overrideCursor()) {
            return reasonOf("cursor");
        }
        return QJsonObject();
    }

    // D2: while one of the plugin's tools runs (this tick comes from a nested event loop): a dialog that came up
    // meanwhile (the user must answer it before the tool can go on), else the tool itself
    QJsonObject runningReason() const
    {
        const QJsonObject dialog = dbmcp::modalDialogReason(DzProgress::isActive());
        if (!dialog.isEmpty()) {
            return dialog;
        }
        QJsonObject reason = reasonOf("tool");
        if (!m_tool.isEmpty()) {
            reason.insert(QStringLiteral("tool"), m_tool);
        }
        return reason;
    }

    static QString scriptSource()
    {
        const QString folder = qEnvironmentVariable(kScriptsEnv);
        return folder.isEmpty() ? QStringLiteral("built in")
                                : QDir::cleanPath(QDir::fromNativeSeparators(folder) + QLatin1Char('/')
                                                  + QLatin1String(kScriptName));
    }

    // Run the claimed tool call and reply (M7, M11, M15).
    void handle(const ropeway::Request &request)
    {
        m_running = true;
        m_tool = request.tool;
        struct Done {
            bool &running;
            ~Done() { running = false; }  // also when something below throws: never stay busy for good
        } done{m_running};
        const QByteArray outcome =
            request.tool == QLatin1String(kRawTool) && !dbmcp::scriptsAllowed()
                ? ropeway::toolError(QStringLiteral("disabled"),
                                     QStringLiteral("Running DAZ Script is off. The user can turn it on in Daz Studio: "
                                                    "Connect > DazBlenderMCP > Allow AI Scripts (This Session)."))
                : runTool(request);
        m_running = false;
        m_tool.clear();
        m_listener->finish(outcome, uiBusy());  // the presence first, then the reply (D2, M13)
    }

    // Run the tool script for `request`; it writes {"ok", "content"} or {"ok", "error"} as ASCII JSON to a file, which
    // is returned (the library checks it).
    QByteArray runTool(const ropeway::Request &request)
    {
        const QString outDir = QDir::cleanPath(dzApp->getTempPath() + QStringLiteral("/dazblendermcp"));
        const QString outFile = outDir + QLatin1Char('/') + request.id + QStringLiteral(".json");
        if (!QDir().mkpath(request.resultsDir) || !QDir().mkpath(outDir)) {
            return ropeway::toolError(QStringLiteral("failed"),
                                      QStringLiteral("cannot create %1 or %2").arg(request.resultsDir, outDir));
        }
        QFile::remove(outFile);
        const QVariantMap job{
            {QStringLiteral("tool"), request.tool},
            {QStringLiteral("argumentsJson"), request.arguments},
            {QStringLiteral("resultsDir"), request.resultsDir},
            {QStringLiteral("outFile"), outFile},
            {QStringLiteral("appVersion"), DzApp::getLongVersionString()},
            {QStringLiteral("pluginVersion"), QStringLiteral(DBMCP_PLUGIN_VERSION)},
            {QStringLiteral("pid"), QCoreApplication::applicationPid()},
            {QStringLiteral("mailbox"), m_listener->root()},
            {QStringLiteral("rawScripts"), dbmcp::scriptsAllowed()},
        };
        QString failure;
        DzScript *script = loadScript(&failure);
        if (script) {
            if (!script->execute(QVariantList{job})) {
                failure = QStringLiteral("%1 (line %2)").arg(script->errorMessage()).arg(script->errorLine());
            }
            script->unref();
        }
        QFile out(outFile);
        if (!failure.isEmpty() || !out.open(QIODevice::ReadOnly)) {
            return ropeway::toolError(QStringLiteral("failed"),
                                      QStringLiteral("the tool script stopped: %1")
                                          .arg(failure.isEmpty() ? QStringLiteral("it wrote no result") : failure));
        }
        QByteArray result = out.readAll();
        out.close();
        QFile::remove(outFile);
        return result.isEmpty() ? QByteArrayLiteral("{}") : result;  // empty would mean: already answered
    }

    // The tool script: DBMCP_SCRIPTS/dbmcp_tools.dsa when set, else the copy built into this DLL. Returns a
    // referenced DzScript (the caller unrefs it), or null with `failure` set.
    static DzScript *loadScript(QString *failure)
    {
        const QString folder = qEnvironmentVariable(kScriptsEnv);
        DzScript *script = nullptr;
        if (!folder.isEmpty()) {
            const QString path = scriptSource();
            script = new DzScript();
            script->ref();
            if (!script->loadFromFile(path)) {
                *failure = QStringLiteral("cannot read %1").arg(path);
                script->unref();
                return nullptr;
            }
            return script;
        }
        QFile built(QString::fromLatin1(kScriptResource));
        if (!built.open(QIODevice::ReadOnly)) {
            *failure = QStringLiteral("the built-in tool script is missing");
            return nullptr;
        }
        script = new DzScript(QStringLiteral("DazBlenderMCP tools"), QString::fromUtf8(built.readAll()));
        script->ref();
        return script;
    }

    std::unique_ptr<QTimer> m_timer;
    std::unique_ptr<ropeway::Listener> m_listener;
    bool m_listening = false;
    bool m_running = false;
    QString m_tool;  // the tool that runs, for its busy_reason (M13)
};

}  // namespace

DZ_CUSTOM_PLUGIN_DEFINITION(DbmcpPlugin)
DZ_PLUGIN_CLASS_GUID(DbmcpAllowScriptsAction, 28844C24-19A9-4784-A2ED-FBA505BDF3EB);
