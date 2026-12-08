// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// What a modal dialog in Daz Studio says, for the presence's busy_reason (protocol/SPEC.md D2, M13): its title, text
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
// A window that only shows progress (a QProgressDialog, or a class named like one): not a question for the user
bool isProgressWindow(const QWidget *window);
// M13: {"kind": "dialog", "title", "text", "buttons"} of `dialog`, cut to the limits (clipReason). The text is a
// QMessageBox's text and informative text, else the visible labels' texts, one per line; the buttons are the visible,
// enabled QAbstractButtons in widget order, without their '&' markers
QJsonObject dialogReason(const QWidget *dialog);
// D2: dialogReason of QApplication::activeModalWidget(), or an empty object when there is none or it is a progress
// window. While `progressShowing` (Daz Studio's DzProgress::isActive()) only a QMessageBox counts: another modal
// window then is taken for the progress window, whatever its class (as daz-script-server does). Cheap when no modal
// widget shows (Daz Studio's main thread asks every 100 ms).
QJsonObject modalDialogReason(bool progressShowing);

}  // namespace dbmcp
