# DazBlenderMCP

让 AI 助手经 MCP 操作 DAZ Studio 6 和 Blender 5.x（“AI to DAZ”和“AI to Blender”）。用自己的本机通道，不依赖 DazScriptServer 及其所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥。

## 状态

第 1 项（通道规格和 MCP 服务器核心）已完成：服务器已能和 MCP 客户端对话（新旧两代协议），经本机信箱把工具调用交给 DAZ 或 Blender。

第 2 项（DAZ 端插件 `dsp_DazBlenderMCP.dll`）已完成，在独立 DAZ 实例里实测验收通过。工具有场景摘要、节点详情、视口截图和执行 DAZ Script（默认关，要你在 DAZ 菜单 Connect > DazBlenderMCP 里自己打开，只管本次会话）。在客户端里登记的说明属于第 6 项，还没写。Blender 扩展（第 3 项）还没有做。

- 规划：[`docs/ai/agents/plan.md`](docs/ai/agents/plan.md)（已确认）
- 通道规格（英文）：[`protocol/SPEC.md`](protocol/SPEC.md)
- 调研：[`docs/调研-2026-12.md`](docs/调研-2026-12.md)

## 试一试（开发用）

只需要 Python 3.13 或更新版本，不装任何依赖。

```powershell
python -I tools/check.py
```

编译 DAZ 端插件并跑它的单元测试（需要 DS6 SDK、Visual Studio 2026 和 Qt 6.10.3；只编译，不安装）：

```powershell
python -I tools/build_daz_plugin.py
```

用 Claude Code 端到端试一次（会用掉一点 Claude 额度；只用临时配置，不改你的 MCP 设置）：

```powershell
pwsh -NoProfile -File tools\claude_code_check.ps1
```

## 许可

GPL-3.0-or-later，见 [`LICENSE`](LICENSE)。
