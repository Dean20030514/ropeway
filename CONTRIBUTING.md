# 参与贡献

## 许可

Ropeway 按 GPL-3.0-or-later（`LICENSE`）发布，另加一条 GPLv3 第 7 节附加许可（`LICENSE-EXCEPTION.txt`），允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发。这条附加许可只有版权人能给，所以：

- 提交 pull request 即表示你同意把这次贡献按 GPL-3.0-or-later 加 `LICENSE-EXCEPTION.txt` 的附加许可授权，并且你有权这样授权（代码是你写的，或者来源的许可允许这样再授权）。
- 从别处拿来的代码要在 pull request 里写明来源和许可；和 GPL-3.0 不兼容的不收。

## 不能提交的

- DAZ 素材：`.duf`/`.dsf`、贴图、导出的交换包、含 DAZ 人物或衣服的 `.blend`，测试里也不行。测试数据用 `crates/dbb-synth` 生成。
- DAZ Studio SDK 的任何文件（头文件、库、示例）。编 DAZ 插件要用放在仓库外的 SDK：`cargo xtask build-daz-plugin --sdk <SDK 文件夹>`。

## 开发

- 规则、命令和测试：`AGENTS.md`；规划：`docs/ai/agents/plan.md`；规格都在 `spec/`：交换格式 `FORMAT.md`、信箱 `MAILBOX.md`、AI 助手的服务器和工具 `SERVER.md`，改行为要同时改它们。
- 提交前运行 `cargo xtask check`（要装 Rust 工具链；先跑 `cargo test`，再用本机 Python 和 Blender 5.2、5.3 自带的 Python 各跑一遍单元测试）。
- DAZ 端界面文字（对话框、按钮、提示）写英文，中文用户经 DAZ汉化 看到译文；Blender 端界面文字也写英文，中文译文放进扩展自带的翻译表。
- 面向用户的文档（`README.md`、`CHANGELOG.md`、`docs/`）用简体中文；代码、注释和提交信息用英文。

## 报告问题

用 issue 的“问题报告”表单。安全问题见 `SECURITY.md`。
