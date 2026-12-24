# DazBlender

两个共用本机 DAZ Studio 6 和 Blender 5.x 的项目，放在一个仓库里：

- [`bridge/`](bridge/README.md)：Ferry（原 DazBlenderBridge），在 DAZ Studio 和 Blender 之间来回传人物、形变、姿势和动画。
- [`mcp/`](mcp/README.md)：DazBlenderMCP，让 AI 助手经 MCP 操作 DAZ Studio 和 Blender。

> **English:** two projects in one repository: `bridge/` is Ferry (formerly DazBlenderBridge), Daz Studio 6 ↔ Blender 5.x content transfer; `mcp/` is DazBlenderMCP, MCP servers for Daz Studio and Blender. The documentation is in Chinese.

2026-12-18 由原来的两个仓库合成，两边原来的提交号都不变；合并之前的提交里，各自的文件在根目录。安装见 [`docs/安装.md`](docs/安装.md)（两边一个发布包、一个安装程序 `ropeway.exe`），构建、测试和用法见各自的 README，规划见 [`docs/ai/agents/plan.md`](docs/ai/agents/plan.md)。

许可：两边都是 GPL-3.0-or-later，各自的 `LICENSE`、`LICENSE-EXCEPTION.txt` 在子目录里；第三方组件见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。
