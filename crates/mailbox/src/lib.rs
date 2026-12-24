// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! DazBlenderMCP's mailbox between the MCP server and Daz Studio or Blender (protocol/SPEC.md), shared by
//! dbmcp.exe, the Blender extension's module and xtask (plan item 42).

pub mod listener;
pub mod mailbox;
pub mod records;
pub mod text;
