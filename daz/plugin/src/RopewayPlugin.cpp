// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The Ropeway plugin for Daz Studio 6: Daz Studio's one listener on the mailbox (spec/MAILBOX.md). The mailbox library
// (crates/mailbox, behind crates/mailbox-c/qt/RopewayMailbox.h) announces it in presence/, claims the requests and
// writes the replies; this file runs them on the main thread:
// - a tool call of the MCP server: as DAZ Script (daz/plugin/scripts/dbmcp_tools.dsa, built into this DLL);
// - a package Blender sent: with Load from Blender.dsa ({claimed, mailbox}), which loads it, replies and removes the
//   request and its marker. Packages are taken only while that script can be found (daz/scripts, in Scripts/Ropeway of
//   a content directory); without the plugin the user loads the same requests with Load from Blender.
// It claims nothing while Daz Studio is busy (M13): a dialog, a render, a scene loading, a running tool or package; its
// presence says why, for a dialog with its title, text and buttons (read only: the plugin never clicks one).
//
// It also adds the menu items File > Send To > Send to Blender, Send Pose to Blender, Send to Blender... and Load from
// Blender... (DbbActions.h) and the switch Connect > Ropeway > Allow AI Scripts (DbmcpScriptsAction.h).
//
// Environment (tests and sibling repositories); the first name set counts, the ones in brackets are the older names:
// ROPEWAY_MAILBOX moves the mailbox (M1, older names there); ROPEWAY_LISTEN=0 [DBMCP_LISTEN] keeps the plugin from
// listening at all (no presence, no claims; the menu items work); ROPEWAY_SCRIPTS [DBB_SCRIPTS] names the folder of the
// transfer's scripts; ROPEWAY_TOOL_SCRIPTS [DBMCP_SCRIPTS] names a folder whose dbmcp_tools.dsa is run in place of the
// built-in one (live tests of the repository's script without reinstalling the DLL).
#include "DbbActions.h"
#include "DbmcpBusy.h"
#include "DbmcpScriptsAction.h"
#include "RopewayCommon.h"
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
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QTimer>

#include <exception>
#include <memory>

namespace {

using ropeway::note;

constexpr int kTickMs = 100;     // how often the inboxes are looked at
constexpr int kFollowMs = 5000;  // how often Load from Blender.dsa is looked for, and a listener that cannot start tried
const char kLoadScript[] = "Load from Blender.dsa";
const char kToolScript[] = "dbmcp_tools.dsa";
const char kToolResource[] = ":/dbmcp/dbmcp_tools.dsa";
const char kRawTool[] = "run_daz_script";

const QStringList &toolNames()
{
    // The tools dbmcp_tools.dsa answers; search_content runs in the MCP server itself (SERVER.md S15)
    static const QStringList names{QStringLiteral("capture_viewport"), QStringLiteral("create_node"),
                                   QStringLiteral("delete_nodes"),     QStringLiteral("export_file"),
                                   QStringLiteral("export_to_blender"), QStringLiteral("find_properties"),
                                   QStringLiteral("frame_camera"),     QStringLiteral("get_app_info"),
                                   QStringLiteral("get_node_details"), QStringLiteral("get_scene_summary"),
                                   QStringLiteral("load_content"),     QStringLiteral("load_from_blender"),
                                   QStringLiteral("render_image"),     QString::fromLatin1(kRawTool),
                                   QStringLiteral("save_pose"),        QStringLiteral("save_scene"),
                                   QStringLiteral("set_environment"),  QStringLiteral("set_keyframes"),
                                   QStringLiteral("set_parent"),       QStringLiteral("set_properties"),
                                   QStringLiteral("set_surface")};
    return names;
}

// M13: a busy_reason of the given kind without details
QJsonObject reasonOf(const char *kind)
{
    return QJsonObject{{QStringLiteral("kind"), QString::fromLatin1(kind)}};
}

// The variable that says not to listen, or null
const char *listeningOff()
{
    QString value;
    const char *name = ropeway::firstSet({"ROPEWAY_LISTEN", "DBMCP_LISTEN"}, &value);
    return value == QLatin1String("0") ? name : nullptr;
}

// The tool script to run in place of the built-in one, or empty
QString toolScriptPath()
{
    QString folder;
    ropeway::firstSet({"ROPEWAY_TOOL_SCRIPTS", "DBMCP_SCRIPTS"}, &folder);
    return folder.isEmpty() ? QString()
                            : QDir::cleanPath(QDir::fromNativeSeparators(folder) + QLatin1Char('/')
                                              + QLatin1String(kToolScript));
}

// The folder of the transfer's Daz scripts, which the tool script takes its two modules from, or empty
QString transferScripts()
{
    const QString path = dbb::findScript(QStringLiteral("dbb_export.js"));
    return path.isEmpty() ? QString() : QFileInfo(path).path();
}

// Runs `script` with one argument and gives its reference back; why it stopped, empty when it ran to its end.
QString run(DzScript *script, const QVariantMap &argument)
{
    const bool done = script->execute(QVariantList{argument});
    const QString error =
        done ? QString() : QStringLiteral("%1 (line %2)").arg(script->errorMessage()).arg(script->errorLine());
    script->unref();
    return error;
}

// The script file `path`, referenced (run() gives it back), or null with `failure` set
DzScript *fromFile(const QString &path, QString *failure)
{
    DzScript *script = new DzScript();
    script->ref();
    if (!script->loadFromFile(path)) {
        *failure = QStringLiteral("cannot read %1").arg(path);
        script->unref();
        return nullptr;
    }
    return script;
}

class RopewayPlugin : public DzPlugin
{
public:
    RopewayPlugin()
        : DzPlugin(QStringLiteral("Ropeway"), QStringLiteral("Ropeway contributors"),
                   QStringLiteral("Between Daz Studio and Blender: File > Send To > Send to Blender (one click, "
                                  "last settings), Send Pose to Blender (the pose and animation only), Send to "
                                  "Blender... and Load from Blender..., and what Blender's Send to Daz sends is loaded "
                                  "without a click. For AI assistants: runs the tools of the "
                                  "Ropeway server; DAZ Script only after Connect > Ropeway > Allow AI Scripts. "
                                  "Both reach Daz Studio through a local mailbox folder."),
                   ROPEWAY_VERSION_MAJOR, ROPEWAY_VERSION_MINOR, ROPEWAY_VERSION_PATCH, 0)
    {
    }

protected:
    void startup() override
    {
        DzPlugin::startup();
        if (const char *off = listeningOff()) {
            note(QStringLiteral("plugin %1 started, not listening (%2=0)")
                     .arg(QStringLiteral(ROPEWAY_PLUGIN_VERSION), QLatin1String(off)));
            return;
        }
        m_timer = std::make_unique<QTimer>();
        m_timer->setInterval(kTickMs);
        QObject::connect(m_timer.get(), &QTimer::timeout, [this] { safeTick(); });
        m_timer->start();
        note(QStringLiteral("plugin %1 started").arg(QStringLiteral(ROPEWAY_PLUGIN_VERSION)));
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
        if (!m_running && (!m_followed.isValid() || m_followed.elapsed() >= kFollowMs)) {
            follow();
            m_followed.start();
        }
        if (!m_listener) {
            return;
        }
        logNotes();
        // while a script of ours runs this tick comes from a nested event loop (a render's progress, a dialog): stay
        // busy, never start a second script (re-entering DzScript::execute deadlocks)
        const QJsonObject reason = m_running ? runningReason() : uiBusy();
        m_listener->setBusy(reason);
        if (!reason.isEmpty() || !m_listener->isWritten()) {
            return;  // requests wait in the inbox; the server withdraws those nobody claims (M9, M13)
        }
        if (const auto request = m_listener->next()) {  // one per tick, so Daz Studio stays responsive between them
            if (request->tool.isEmpty()) {
                load(*request);
            } else {
                handle(*request);
            }
        }
    }

    // Every few seconds: take packages while Load from Blender.dsa is there, tool calls always. What a listener takes is
    // fixed when it starts, so a script that came or went means a new one.
    void follow()
    {
        m_script = dbb::findScript(QString::fromLatin1(kLoadScript));
        const bool packages = !m_script.isEmpty();
        if (m_listener && packages == m_packages) {
            return;
        }
        m_listener.reset();
        m_said.clear();
        m_packages = packages;
        ropeway::Listener::Options options;
        options.program = QJsonObject{{QStringLiteral("app"), QStringLiteral("DAZ Studio")},
                                      {QStringLiteral("app_version"), DzApp::getLongVersionString()},
                                      {QStringLiteral("plugin_version"), QStringLiteral(ROPEWAY_PLUGIN_VERSION)}};
        options.tools = toolNames();
        options.packages = packages;
        QString error;
        m_listener = ropeway::Listener::start(options, QCoreApplication::applicationPid(), &error);
        if (!m_listener && error != m_lastError) {
            note(QStringLiteral("cannot listen: %1").arg(error), true);
        }
        m_lastError = error;
    }

    // What the library has to say (Daz Studio's log is not for its thread), and that it listens, to what
    void logNotes()
    {
        QString text;
        bool warning = false;
        while (m_listener->takeNote(&text, &warning)) {
            note(text, warning);
        }
        if (!m_listener->isWritten()) {
            return;
        }
        const QString tools = toolScriptPath();
        const QString packages =
            m_packages ? m_script
                       : QStringLiteral("none, %1 not found").arg(dbb::scriptPath(QString::fromLatin1(kLoadScript)));
        const QString said = QStringLiteral("listening on %1 (tools: %2; packages: %3)")
                                 .arg(m_listener->root(), tools.isEmpty() ? QStringLiteral("built in") : tools, packages);
        if (said != m_said) {
            note(said);
            m_said = said;
        }
    }

    // Busy (D2, M13): why Daz Studio cannot run a script now, as a busy_reason; empty when it can. In this order: a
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

    // D2: while a script of ours runs (this tick comes from a nested event loop): a dialog that came up meanwhile (the
    // user must answer it before the script can go on), else the tool that runs, or that a package is loading
    QJsonObject runningReason() const
    {
        const QJsonObject dialog = dbmcp::modalDialogReason(DzProgress::isActive());
        return dialog.isEmpty() ? m_runs : dialog;
    }

    // While it lives, a script of ours runs, for `reason`: also ended when something throws, never busy for good.
    class Running
    {
    public:
        Running(RopewayPlugin &plugin, const QJsonObject &reason) : m_plugin(plugin)
        {
            plugin.m_running = true;
            plugin.m_runs = reason;
        }
        ~Running()
        {
            m_plugin.m_running = false;
            m_plugin.m_runs = QJsonObject();
        }
        Running(const Running &) = delete;
        Running &operator=(const Running &) = delete;

    private:
        RopewayPlugin &m_plugin;
    };

    // Run the claimed tool call and reply (M7, M11, M15).
    void handle(const ropeway::Request &request)
    {
        QByteArray outcome;
        {
            QJsonObject reason = reasonOf("tool");
            reason.insert(QStringLiteral("tool"), request.tool);
            const Running running(*this, reason);
            outcome = request.tool == QLatin1String(kRawTool) && !dbmcp::scriptsAllowed()
                ? ropeway::toolError(QStringLiteral("disabled"),
                                     QStringLiteral("Running DAZ Script is off. The user can turn it on in Daz Studio: "
                                                    "Connect > Ropeway > Allow AI Scripts (This Session)."))
                : runTool(request);
        }
        m_listener->finish(outcome, uiBusy());  // the presence first, then the reply (D2, M13)
    }

    // Run the tool script for `request`; it writes {"ok", "content"} or {"ok", "error"} as ASCII JSON to a file, which
    // is returned (the library checks it).
    QByteArray runTool(const ropeway::Request &request)
    {
        const QString outDir = QDir::cleanPath(dzApp->getTempPath() + QStringLiteral("/ropeway"));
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
            {QStringLiteral("pluginVersion"), QStringLiteral(ROPEWAY_PLUGIN_VERSION)},
            {QStringLiteral("pid"), QCoreApplication::applicationPid()},
            {QStringLiteral("mailbox"), m_listener->root()},
            {QStringLiteral("rawScripts"), dbmcp::scriptsAllowed()},
            {QStringLiteral("scripts"), transferScripts()},
        };
        QString failure;
        if (DzScript *script = toolScript(&failure)) {
            failure = run(script, job);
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

    // The tool script, referenced: the file toolScriptPath() names, else the copy built into this DLL; or null with
    // `failure` set.
    static DzScript *toolScript(QString *failure)
    {
        const QString path = toolScriptPath();
        if (!path.isEmpty()) {
            return fromFile(path, failure);
        }
        QFile built(QString::fromLatin1(kToolResource));
        if (!built.open(QIODevice::ReadOnly)) {
            *failure = QStringLiteral("the built-in tool script is missing");
            return nullptr;
        }
        DzScript *script = new DzScript(QStringLiteral("Ropeway tools"), QString::fromUtf8(built.readAll()));
        script->ref();
        return script;
    }

    // Hand a claimed package request (its file; the library holds its marker) to Load from Blender.dsa, which loads it,
    // replies and removes the request and then the marker.
    void load(const ropeway::Request &request)
    {
        QElapsedTimer clock;
        clock.start();
        note(QStringLiteral("loading request %1").arg(request.id));
        QString error;
        {
            const Running running(*this, reasonOf("loading"));
            m_listener->setBusy(m_runs);  // no tick may come before the script ends
            if (DzScript *script = fromFile(m_script, &error)) {
                error = run(script, {{QStringLiteral("claimed"), request.path},
                                     {QStringLiteral("mailbox"), m_listener->root()}});
            }
        }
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
        m_listener->finish(outcome, uiBusy());  // also drops the marker, so nothing is left behind
    }

    std::unique_ptr<QTimer> m_timer;
    std::unique_ptr<ropeway::Listener> m_listener;
    QElapsedTimer m_followed;
    QString m_script;         // Load from Blender.dsa; empty: not found
    bool m_packages = false;  // whether m_listener takes packages
    QString m_said;           // the last "listening on" line in the log; empty: none for m_listener yet
    QString m_lastError;
    bool m_running = false;
    QJsonObject m_runs;  // what runs, as a busy_reason (M13)
};

}  // namespace

DZ_CUSTOM_PLUGIN_DEFINITION(RopewayPlugin)
// Daz Studio saves an action's place in the menus by its class name: these and their GUIDs never change
DZ_PLUGIN_CLASS_GUID(DbbSendToBlenderAction, 6B159738-7BD5-4291-9FAB-DC11C35F82BD);
DZ_PLUGIN_CLASS_GUID(DbbLoadFromBlenderAction, E40B9BBD-2EA3-4DC2-A3C3-57AC6319F4AC);
DZ_PLUGIN_CLASS_GUID(DbbQuickSendToBlenderAction, 132D4F44-C078-407A-88F8-F29112E587FA);
DZ_PLUGIN_CLASS_GUID(DbbQuickSendPoseToBlenderAction, A4DF1974-9299-4AD9-9D98-35FF42355E32);
DZ_PLUGIN_CLASS_GUID(DbmcpAllowScriptsAction, 28844C24-19A9-4784-A2ED-FBA505BDF3EB);
