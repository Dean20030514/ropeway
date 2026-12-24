// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// What a modal dialog in Daz Studio says, for the presence's busy_reason (protocol/SPEC.md D2, spec/MAILBOX.md M13): its title, text
// and buttons, so the client can tell the user what is waiting for an answer. Qt Widgets only, without the Daz Studio
// SDK, so tests/DbmcpBusyTest.cpp checks it on real widgets. It only reads widgets: it never clicks, closes or changes
// one (the user answers dialogs; plan item 21).
#pragma once

#include <QJsonObject>
#include <QString>
#include <QtCore/qnamespace.h>

class QWidget;

namespace dbmcp {

// The text a label or message box shows, as plain text: rich text (`format` RichText, or AutoText that looks like
// rich text) loses its markup and entities
QString plainText(const QString &text, Qt::TextFormat format);
// `text` of a button or a field's label without the '&' that marks its letter: "&Save", "Save (&S)" -> "Save"
QString withoutMnemonics(const QString &text);
// A window that only shows progress (a QProgressDialog, or a class named like one): not a question for the user
bool isProgressWindow(const QWidget *window);
// M13: {"kind": "dialog", "title", "text", "buttons"} of `dialog`. The text is a QMessageBox's text and informative
// text, else the visible labels' texts, one per line; the buttons are the visible, enabled QAbstractButtons in widget
// order, without their '&' markers. The mailbox library cuts them to M13's limits; this only stops reading once it has
// more than those keep.
QJsonObject dialogReason(const QWidget *dialog);
// D2: dialogReason of QApplication::activeModalWidget(), or an empty object when there is none or it is a progress
// window. While `progressShowing` (Daz Studio's DzProgress::isActive()) only a QMessageBox counts: another modal
// window then is taken for the progress window, whatever its class (as daz-script-server does). Cheap when no modal
// widget shows (Daz Studio's main thread asks every 100 ms).
QJsonObject modalDialogReason(bool progressShowing);

}  // namespace dbmcp
