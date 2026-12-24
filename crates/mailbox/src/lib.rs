// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The mailbox (spec/MAILBOX.md) through which the MCP server, Daz Studio and Blender send each other tool calls and
//! exchange packages; one implementation for all of them (root plan item 69).

pub mod listener;
pub mod mailbox;
pub mod records;
pub mod text;
