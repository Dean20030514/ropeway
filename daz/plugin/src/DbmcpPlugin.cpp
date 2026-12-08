// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The DazBlenderMCP plugin for Daz Studio 6: Daz Studio's listener on the MCP mailbox (protocol/SPEC.md "Mailbox").
// It announces itself in presence/, claims requests the MCP server puts into its inbox (by their marker, M7), runs
// each tool as DAZ Script on the main thread (daz/plugin/scripts/dbmcp_tools.dsa, built into this DLL) and writes
// the reply. It claims nothing while Daz Studio is busy (M13): a dialog, a render, a scene loading, a running tool;
// its presence says why, for a dialog with its title, text and buttons (read only: the plugin never clicks one).
//
// Environment (tests and sibling repositories): DBMCP_MAILBOX moves the mailbox (M1); DBMCP_LISTEN=0 keeps the plugin
// from listening at all (no presence, no claims); DBMCP_SCRIPTS names a folder whose dbmcp_tools.dsa is run in place
// of the built-in one (live tests of the repository's script without reinstalling the DLL).
#include "DbmcpBusy.h"
#include "DbmcpMailbox.h"
#include "DbmcpScriptsAction.h"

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
#include <QJsonDocument>
#include <QTimer>

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <exception>
#include <memory>
#include <mutex>
#include <thread>

namespace {

constexpr int kTickMs = 100;  // how often the inbox is looked at
const char kListenEnv[] = "DBMCP_LISTEN";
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

QJsonObject toolError(const QString &code, const QString &message)
{
    return QJsonObject{{QStringLiteral("code"), code}, {QStringLiteral("message"), message}};
}

// The content blocks a tool script returned, checked against M12; empty `problem` when they are fine.
QJsonArray checkContent(const QJsonValue &value, const QString &resultsDir, QString *problem)
{
    QJsonArray out;
    if (!value.isArray()) {
        *problem = QStringLiteral("content is not an array");
        return out;
    }
    for (const QJsonValue &v : value.toArray()) {
        const QJsonObject block = v.toObject();
        const QString type = block.value(QStringLiteral("type")).toString();
        if (type == QLatin1String("text") && block.value(QStringLiteral("text")).isString()) {
            out.append(QJsonObject{{QStringLiteral("type"), type}, {QStringLiteral("text"), block.value(QStringLiteral("text"))}});
            continue;
        }
        const QString file = block.value(QStringLiteral("file")).toString();
        const QString mime = block.value(QStringLiteral("mime_type")).toString();
        if (type == QLatin1String("image") && dbmcp::isResultName(file)
            && (mime == QLatin1String("image/png") || mime == QLatin1String("image/jpeg"))
            && QFileInfo(resultsDir + QLatin1Char('/') + file).isFile()) {
            out.append(QJsonObject{{QStringLiteral("type"), type}, {QStringLiteral("file"), file},
                                   {QStringLiteral("mime_type"), mime}});
            continue;
        }
        *problem = QStringLiteral("content block %1 is not a text block or an image file in the results folder")
                       .arg(out.size());
        return QJsonArray();
    }
    return out;
}

// Writes the presence from a thread of its own (M6, D2), so a tool that keeps Daz Studio's main thread for longer than
// a presence lives (loading a big scene, a render that pumps no events) does not look like a program that ended. The
// main thread only hands it why Daz Studio is busy (a copy of the busy_reason; empty: not busy). A main thread that
// hangs for good shows as requests nobody claims (M9) or replies that never come (M10); a Daz Studio that ends
// without shutdown leaves a presence that goes stale.
class Heartbeat
{
public:
    Heartbeat(const QString &root, const QJsonObject &program, qint64 pid, const QDateTime &started)
        : m_mailbox(root, program, pid, started)
    {
        m_thread = std::thread([this] { run(); });
    }

    ~Heartbeat() { stop(); }

    // M13: busy for `reason` (a busy_reason), or not busy when it is empty; the presence is rewritten when it changes
    void setReason(const QJsonObject &reason)
    {
        bool changed = false;
        {
            const std::lock_guard<std::mutex> lock(m_mutex);
            if (reason != m_reason) {
                m_reason = reason;
                changed = true;
            }
        }
        if (changed) {
            m_wake.notify_one();
        }
    }

    // setReason, then wait (at most 1 s) until the presence on disk says so: a reply written after this cannot reach a
    // client before the presence does, so the client's next call is not refused as busy because of the last one (D2)
    void settle(const QJsonObject &reason)
    {
        setReason(reason);
        std::unique_lock<std::mutex> lock(m_mutex);
        m_shownChanged.wait_for(lock, std::chrono::milliseconds(1000),
                                [&] { return m_stopped || (!m_writing && m_shown == reason); });
    }

    // stop writing, then remove the presence and the empty inbox
    void stop()
    {
        {
            const std::lock_guard<std::mutex> lock(m_mutex);
            if (m_stopped) {
                return;
            }
            m_stopped = true;
        }
        m_wake.notify_one();
        if (m_thread.joinable()) {
            m_thread.join();
        }
        m_mailbox.removePresence();
    }

    bool written() const { return m_written.load(); }

    // the last write error, once (the main thread logs it: Daz Studio's log is not for other threads)
    QString takeError()
    {
        const std::lock_guard<std::mutex> lock(m_mutex);
        QString error;
        error.swap(m_error);
        return error;
    }

private:
    void run()
    {
        bool written = false;
        QJsonObject last;
        QElapsedTimer refreshed;
        std::unique_lock<std::mutex> lock(m_mutex);
        while (!m_stopped) {
            const QJsonObject reason = m_reason;  // this thread's own copy, taken under the lock
            if (!written || reason != last || refreshed.elapsed() >= dbmcp::kRefreshMs - kTickMs) {
                m_writing = true;  // settle() must not take the presence for written while this write is under way
                lock.unlock();
                written = m_mailbox.writePresence(QDateTime::currentDateTimeUtc(), !reason.isEmpty(), toolNames(),
                                                  reason);
                const QString error = written ? QString() : m_mailbox.lastError();
                lock.lock();
                m_writing = false;
                refreshed.start();
                last = reason;
                if (written) {
                    m_written.store(true);
                    m_shown = reason;
                } else if (error != m_lastError) {
                    m_error = error;
                }
                m_lastError = error;
                m_shownChanged.notify_all();
            }
            m_wake.wait_for(lock, std::chrono::milliseconds(kTickMs));
        }
    }

    dbmcp::Mailbox m_mailbox;  // this thread's own: Mailbox is not shared between threads
    std::atomic<bool> m_written{false};
    std::mutex m_mutex;  // guards m_reason, m_stopped, m_writing, m_shown, m_error, m_lastError
    std::condition_variable m_wake;
    std::condition_variable m_shownChanged;
    QJsonObject m_reason;    // set by the main thread (setReason); empty: not busy
    bool m_stopped = false;
    bool m_writing = false;  // a presence write is under way
    QJsonObject m_shown;     // the reason of the last presence written
    QString m_error;
    QString m_lastError;
    std::thread m_thread;
};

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
        if (qEnvironmentVariable(kListenEnv) == QLatin1String("0")) {
            note(QStringLiteral("plugin %1 started, not listening (%2=0)")
                     .arg(QStringLiteral(DBMCP_PLUGIN_VERSION), QLatin1String(kListenEnv)));
            return;
        }
        m_started = QDateTime::currentDateTimeUtc();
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
        if (m_heartbeat) {
            m_heartbeat->stop();  // removes the presence (M6)
            m_heartbeat.reset();
            note(QStringLiteral("stopped listening: Daz Studio is closing"));
        }
        m_mailbox.reset();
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
        if (!m_mailbox) {
            const QJsonObject program{{QStringLiteral("app"), QStringLiteral("DAZ Studio")},
                                      {QStringLiteral("app_version"), DzApp::getLongVersionString()},
                                      {QStringLiteral("plugin_version"), QStringLiteral(DBMCP_PLUGIN_VERSION)}};
            const QString root = dbmcp::defaultRoot();
            const qint64 pid = QCoreApplication::applicationPid();
            m_mailbox = std::make_unique<dbmcp::Mailbox>(root, program, pid, m_started);
            m_heartbeat = std::make_unique<Heartbeat>(root, program, pid, m_started);
        }
        logHeartbeat();
        // during a tool's own run this tick comes from a nested event loop (a render's progress, a dialog): stay
        // busy, never start a second script (re-entering DzScript::execute deadlocks)
        const QJsonObject reason = m_running ? runningReason() : uiBusy();
        m_heartbeat->setReason(reason);
        if (!reason.isEmpty() || !m_heartbeat->written()) {
            return;  // requests wait in the inbox; the server withdraws those nobody claims (M9, M13)
        }
        for (const QString &request : m_mailbox->pending()) {
            const QString claimed = dbmcp::claim(request);
            if (!claimed.isEmpty()) {  // empty: the server withdrew it, or the file is gone
                handle(claimed);
                return;  // one per tick, so Daz Studio stays responsive between calls
            }
        }
    }

    void logHeartbeat()
    {
        const QString error = m_heartbeat->takeError();
        if (!error.isEmpty()) {
            note(error, true);
        }
        if (!m_listening && m_heartbeat->written()) {
            note(QStringLiteral("listening on %1 (tools: %2)").arg(m_mailbox->root(), scriptSource()));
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

    // Run the claimed request at `path` and reply (M7, M10, M11, M15); the request and its marker are removed after.
    void handle(const QString &path)
    {
        m_running = true;
        m_tool.clear();
        m_heartbeat->setReason(runningReason());  // at once: the tool may keep the main thread from ticking for long
        struct Done {
            bool &running;
            ~Done() { running = false; }  // also when something below throws: never stay busy for good
        } done{m_running};
        QElapsedTimer clock;
        clock.start();
        const QString id = dbmcp::requestIdOf(path);
        QJsonArray content;
        QJsonObject error;
        bool reply = true;
        dbmcp::Request request;
        QString problem;
        if (!dbmcp::readRequest(path, &request, &problem)) {
            error = toolError(QStringLiteral("internal"), QStringLiteral("unreadable request: ") + problem);
        } else if (request.id != id) {
            error = toolError(QStringLiteral("internal"), QStringLiteral("the request id does not match its file name"));
        } else if (request.deadline < QDateTime::currentDateTimeUtc()) {
            reply = false;  // M10: the server stopped waiting; drop it without running it or replying
            note(QStringLiteral("request %1 (%2) dropped: its deadline passed").arg(id, request.tool));
        } else if (!toolNames().contains(request.tool)) {
            error = toolError(QStringLiteral("unknown_tool"), QStringLiteral("unknown tool %1").arg(request.tool.left(80)));
        } else if (request.tool == QLatin1String(kRawTool) && !dbmcp::scriptsAllowed()) {
            error = toolError(QStringLiteral("disabled"),
                              QStringLiteral("Running DAZ Script is off. The user can turn it on in Daz Studio: "
                                             "Connect > DazBlenderMCP > Allow AI Scripts (This Session)."));
        } else {
            m_tool = request.tool;
            m_heartbeat->setReason(runningReason());
            runTool(request, &content, &error);
        }
        m_running = false;
        m_tool.clear();
        m_heartbeat->settle(uiBusy());  // the presence first, then the reply (D2, M13)
        if (reply && !m_mailbox->writeReply(id, content, error, clock.elapsed() / 1000.0,
                                            QDateTime::currentDateTimeUtc())) {
            note(m_mailbox->lastError(), true);
        }
        QDir().rmdir(m_mailbox->resultsDir(id));  // only when the tool wrote nothing there
        dbmcp::finish(path);
    }

    // Run the tool script for `request`; it writes {"ok", "content"} or {"ok", "error"} as ASCII JSON to a file.
    void runTool(const dbmcp::Request &request, QJsonArray *content, QJsonObject *error)
    {
        const QString resultsDir = m_mailbox->resultsDir(request.id);
        const QString outDir = QDir::cleanPath(dzApp->getTempPath() + QStringLiteral("/dazblendermcp"));
        const QString outFile = outDir + QLatin1Char('/') + request.id + QStringLiteral(".json");
        if (!QDir().mkpath(resultsDir) || !QDir().mkpath(outDir)) {
            *error = toolError(QStringLiteral("internal"), QStringLiteral("cannot create %1 or %2").arg(resultsDir, outDir));
            return;
        }
        QFile::remove(outFile);
        const QVariantMap job{
            {QStringLiteral("tool"), request.tool},
            {QStringLiteral("argumentsJson"),
             QString::fromUtf8(QJsonDocument(request.arguments).toJson(QJsonDocument::Compact))},
            {QStringLiteral("resultsDir"), resultsDir},
            {QStringLiteral("outFile"), outFile},
            {QStringLiteral("appVersion"), DzApp::getLongVersionString()},
            {QStringLiteral("pluginVersion"), QStringLiteral(DBMCP_PLUGIN_VERSION)},
            {QStringLiteral("pid"), QCoreApplication::applicationPid()},
            {QStringLiteral("mailbox"), m_mailbox->root()},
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
            *error = toolError(QStringLiteral("failed"),
                               QStringLiteral("the tool script stopped: %1")
                                   .arg(failure.isEmpty() ? QStringLiteral("it wrote no result") : failure));
            return;
        }
        const QJsonObject result = QJsonDocument::fromJson(out.readAll()).object();
        out.close();
        QFile::remove(outFile);
        if (result.value(QStringLiteral("ok")).toBool()) {
            QString problem;
            *content = checkContent(result.value(QStringLiteral("content")), resultsDir, &problem);
            if (!problem.isEmpty()) {
                *error = toolError(QStringLiteral("internal"), QStringLiteral("the tool returned an invalid result: ") + problem);
            }
            return;
        }
        static const QStringList codes{QStringLiteral("invalid_arguments"), QStringLiteral("disabled"),
                                       QStringLiteral("busy"), QStringLiteral("failed")};
        const QJsonObject e = result.value(QStringLiteral("error")).toObject();
        const QString code = e.value(QStringLiteral("code")).toString();
        const QString message = e.value(QStringLiteral("message")).toString();
        *error = toolError(codes.contains(code) ? code : QStringLiteral("failed"),
                           message.isEmpty() ? QStringLiteral("the tool failed without a message") : message);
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
    std::unique_ptr<dbmcp::Mailbox> m_mailbox;  // the main thread's: claims, replies, results
    std::unique_ptr<Heartbeat> m_heartbeat;
    QDateTime m_started;
    bool m_listening = false;
    bool m_running = false;
    QString m_tool;  // the tool that runs, for its busy_reason (M13)
};

}  // namespace

DZ_CUSTOM_PLUGIN_DEFINITION(DbmcpPlugin)
DZ_PLUGIN_CLASS_GUID(DbmcpAllowScriptsAction, 28844C24-19A9-4784-A2ED-FBA505BDF3EB);
