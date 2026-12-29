# 调研第五部分第四节：DAZ汉化 这一侧

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

## 四、DAZ汉化 这一侧：本地化机制的逆向

### 4.1 Daz 自己的本地化底座（官方 changelog + 本机只读核对）

- 官方变更日志：6.25.2025.30214 给 `DzApp` 加 `getUiLanguage()/setUiLanguage()`、脚本属性 `uiLanguage`；同一带「Extended support for localization」「同一 locale 目录支持多个语言文件」「`-language` 命令行参数覆盖首选 UI 语言」；后续有菜单标签本地化（`DzActionMenu` 上下文，从 home 路径 interface 文件加载的）与 `DzUiLoader.isLanguageChangeEnabled()/setLanguageChangeEnabled()`。
- 本机 `6.26.2026.30901` 的 `DzCore.dll` 导出表确有 `getUiLanguage/setUiLanguage/setUiLanguageInternal/setupTranslators`（`DzApp`），字符串里有 `-language`、`*.qm`、`System Locale:`、`Override Language:`、`UiLanguage`、`Preferred Language:`、`Loaded Translator:`、`Load Translator Failed:`、`No Translator Found:`（只读静态）。
  项目现有实测是 Daz 从 `resources\language\<locale>\*.qm` 加载；`setupTranslators`、`setUiLanguageInternal` 在 `dzapp.h:745–805` 是 private，公开的 `uiLanguage` 在 `dzapp.h:200–201, 654–655`。**SDK 里没有公开的「插件安装翻译器」接口**，所以现有 `.qm` + 运行时绘制钩子的二路方案没有被官方 API 取代；值得试的只是官方加载/切换机制能否承载项目自己的 `.qm` 或 Qt 官方翻译。
- 安装目录 `translations\qt_*_en.qm` 全是 33 字节、只含 `en_US` 头的空翻译器；`catalogs.json` 是 Qt `windeployqt` 的模块映射（[Qt qtmoduleinfo.cpp](https://github.com/qt/qtbase/blob/dev/src/tools/windeployqt/qtmoduleinfo.cpp)）。**它们不是 Daz 自己的翻译来源，别去改。** Daz 没有随程序提供完整非英语界面包；2026-10 仍有用户在官方论坛问为什么没有多语言 UI。
- 待实测（隔离实例，`Zh*`）：`DAZStudio.exe -language zh_CN`（或 `zh-CN`/`zh` 哪个拼写有效）能否让英文区域 Windows 也加载 `resources\language\zh_CN`；`App.uiLanguage = "en_US"/"zh_CN"` 是即时重译、发 `LanguageChange` 还是只写偏好；`getUiLanguage()` 当前值。这是低成本的探针，成功后可能简化语言切换或让缺的带 `&` 文本进入 Qt 官方体系；失败只记证据。

### 4.2 直接竞品与社区现状（外部资料，厂商自述未实测）

- RenderHub/PoserContent 在售 DaYin 的 **DY Multi-Language Plugin / DS MultiLang**（$5）：DS 6.26 版 2026-10-27 发布，9 种语言含简中，13,455 条内嵌单个 DLL，丢进 `plugins\` 即用，DS 6.26 SDK + Qt 6.10.3 编译；DS 6.25 另有构建，Qt4 的 DS4 版 12,987 条。
  做法是原生 DLL 在 Qt 事件循环里监听新建控件/对话框并翻译，**保存场景时先把英文属性标签还原、写完 .duf 再用 SDK 读回改写（scene-safe saving，等于双写，大场景变慢）**；厂商自述的短板：Scene Info 等自绘面板仍英文、部分属性行只在悬停时才显示译文、Content Library 搜索只匹配英文分类名、产品/文件名/节点名不译、第三方插件自绘控件可能仍英文、paint 拦截版本绑定。这些都只是商品页自述，但与本项目已知的难点吻合，可作对照，不是译文依据。
- 中文社区需求真实存在：B 站/小红书等所谓「整合汉化」主打「经典变形全汉化、智能分类全汉化」，即 morph 名称和分类的数据级翻译，不止 UI。下载站「DAZ Studio 6 中文汉化版」来源不明，说法与运行时 DLL 宣传相似，可信度低，不作参考。
- 对本项目的含义：差异化在自绘面板（Scene Info、属性树、视口 HUD）、中文搜索映射、内容级翻译；译文泄漏到保存数据的风险已有项目实测记录（只翻绘制、不改数据），继续守住。第三方占位/来源可疑的整合包不碰。

### 4.3 钩子盲区和可补的公共入口（上游只作机制参考；本机已核对导出与本项目钩子表）

现状（`src\runtime\zhcn_runtime.cpp:1199–1219` 只读核对）：项目钩 8 个 `QPainter::drawText` 重载、`QFontMetrics*` 的 elide/advance/bounding/size、`QTextDocument::setHtml`、`QCommonStyle/QProxyStyle::drawControl`（只复制 `CE_ItemViewItem` 文本）、`QWidget::setWindowTitle`、`QMetaObject::tr`、`QCoreApplication::translate`。
上游 `Veylorni-x/dazstudio-chinese-ui-plugin` 的 `paintadapter.h` 还挂钩 `QPainter::drawStaticText`、`QPainter::drawTextItem`、`QMessageBox::setText/setInformativeText`，并用 MinHook 按导出地址内联钩 `DzStyle::drawControl/drawPrimitive`、`DzCameraCubeCombinedTexture::paint`，
用 `QGraphicsEffect` 处理 `QGraphicsTextItem/QGraphicsSimpleTextItem`，还向顶层窗口发 `QEvent::LanguageChange`、调用 `rebuildMenu()`。本机 `DzCore.dll` 导出表确认 `DzStyle::drawControl`、`DzStyle::drawPrimitive`、`Dz3DViewport::getCameraCube`、`DzCameraCube::textureInvalidated`、`DzCameraCubeCombinedTexture::paint` 五个符号都在（只读核对；未装钩、未实测效果）。

按风险/收益排序的候选机制：

1. **视口 HUD 刷新（对应项目已知局限）**：上游 `dazzhcn.cpp::refreshViewports()` 的做法是遍历 `QApplication::allWidgets()` 找类名 `Dz3DViewport` → `getCameraCube(w)` → `textureInvalidated(cube)` → `w->update()`，首次就绪和切语言时调用。项目文档说重画时现有钩子已经会按当前语言显示，所以可能只需补这一小段就能消掉 EN 切换后视图名/相机方块残留。符号存在是本机实测，效果是上游自述未复现；要 `GetProcAddress` 判空、失败静默、多视口连击测试。
2. **`QPainter::drawStaticText` / `drawTextItem`**：Qt 公共导出，沿用现有导入表钩子机制，代价低、风险低于 DzCore 内联钩子。先用记录模式看切视图/打开面板时是否命中原来漏掉的文本，再决定翻不翻。上游还报告遍历 Qt3D 方位方块节点会导致进程异常退出、最终放弃——**不要把遍历 Qt3D 对象树作为首选**（上游 crash-analysis 自述）。
3. **Qt 官方中文翻译**：Qt 6.10.3 的 `qtbase_zh_CN.ts` 有 125 个 context，覆盖 `QPlatformTheme`、`QDialogButtonBox`、`QFileDialog`（`Look in:`、`Create New Folder`、`File name:`、`Files of type:`）、`QLineEdit`/`QWidgetTextControl`（`&Undo/&Copy/Cu&t/&Paste/&Redo`）、`QMessageBox`（`Show Details...`/`Hide Details...`）、
   `QInputDialog`、`QColorDialog` 等。本机词库缺少带 `&` 的精确键（`&Copy`、`&Paste`、`&Cut`、`&Undo`、`&Redo`、`Yes to &All`、`Hide Details...`、`All Files (*)`、`Look in:`、`Create New Folder`、`File name:`、`Files of type:` 等，实际检查的是词库 JSON），因为项目字典多收录不带助记符的写法而 `QTranslator` 精确匹配。
   上游把 Qt 官方 `.qm` 随包带上、`FrameworkTranslator` 逐个加载。**注意 EN 模式**：项目在英文模式仍留着中文 `.qm`、靠绘制层反查；官方 Qt 翻译若一直装上，标准按钮/右键菜单可能仍显中文，必须运行时门控或离线抽取缺条并入项目词库（后者更可控）。许可：上游 THIRD-PARTY-NOTICES 自述选 BSD-3-Clause 并附 `.ts` 与许可；Qt `qttranslations` 仓库同时含 BSD-3 与 GPL/LGPL 文本，本项目打包前需自行核对并保留声明。
4. **`QMessageBox::setText/setInformativeText` 与 `QEvent::LanguageChange`**：前者中低价值；后者在现有架构下**不建议直接套用**——上游的 translator 在英文模式返回英文所以重译会回英文，而本项目英文模式让 Daz 的 `.qm` 仍返回中文，直接发 `LanguageChange` 或调 `rebuildMenu()` 可能让 Daz 重建出中文菜单/标题并写回配置。除非同时门控 Daz 原生 translator，否则别做。
5. **Qt 机制确认**：`Q_OBJECT` 的 `tr()` 最终进 `QMetaObject::tr`，`Q_DECLARE_TR_FUNCTIONS` 直接 `QCoreApplication::translate`，项目的两个钩子正确覆盖；`qt_metacall` 只分派元调用、不参与翻译。`QTranslator` 安装是头插、后装者优先；但带 Contexts 表的 translator 对不在表内的 context 直接返回空、不回落到无 context 条目——项目自定义 `.qm` 故意无 Contexts 表，和官方带表 `.qm` 混装时重叠词谁胜出要实测，不能按安装顺序猜。
6. **结构性盲区**：`DzCore.dll` 导入 `QWebEngineView`，`dsp_dzaichatpane.dll` 依赖 `Qt6WebEngineCore/Widgets/WebChannel`、注入 `QWebChannel` 脚本并访问 intercom 域名，安装目录有独立 `QtWebEngineProcess.exe`、`translations\qtwebengine_locales` 只有 `en-US.pak`——AI Chat/在线帮助/商店类网页由 Chromium 自己绘制，当前钩子和 `.qm` 都够不到，
   是否该做取决于用户是否需要这些面板中文（需要则另做 Chromium 侧注入或推动远端多语言，投入不小）。`DzCore.dll` 也导入 `MessageBoxW`，原生 Win32 对话框按钮由系统 UI 语言决定、钩不到；中文 Windows 上本来就是中文。`QML/Quick`：安装目录递归没有 `.qml/.js`，除 Qt 自带模块外 Daz 的 DLL 都没导入 `qRegisterResourceData`/`qInitResources*`，DzCore 无 `.qtresource` 段，Qml 导入多半来自 QJSEngine 脚本引擎——优先级低、待观察，不要先投入。Iray/GPU 渲染画面里的字不是 Qt 文本，低优先。
7. **工具**：Qt 官方 [`lconvert`](https://doc.qt.io/qt-6/linguist-lconvert.html) 可在 qm/ts/po 间转换，用来转官方 `qtbase_zh_CN.qm` 审计或抽缺条。QRC 工具（pgaskin/qrc 的 qrc2zip、axstin/qtextract）本机 Daz 本体没有导入资源注册，不必引入；[QtREAnalyzer](https://github.com/diommsantos/QtREAnalyzer)（Ghidra 扩展，按 MSVC RTTI 定位 staticMetaObject）恢复的是元对象符号不是源文，性价比低于扩现有记录模式。

### 4.4 扫描器与词库的实测缺口（本机只读抽测）

`tools/scan_daz.py:238–248` 只扫：`DzCore.dll`、`plugins\*.dll` 顶层里文件名以 `dsp_` 开头的、`resources/**/*.ui` 的 `<string>`、`resources/**/*.dsa` 的 `qsTr("字面量")`、`resources/**/Tip *.txt`。只读调用它的 `scan_binary` 和比对词库的结果：

- `plugins\DzDrawStyles\dsp_dzdrawstyles.dll`：8 次 tr 调用、8 条字面量/唯一源，**7 条不在现有字典**（如 `Cartoon 2`、`Hatch`、`Tone`、4 条 “Sets the contents of the active viewport …” 描述）——在子目录，现有 glob 漏掉。
- `plugins\PowerPose\dsp_dzpowerpose.dll`：176 次调用、恢复 174 条引用、116 条唯一源，**59 条不在现有字典**（如 `Accurate`、`Add a Template...`、`Clear Control`、`Control : `、`Create Node Point...`、若干删除/模板提示）。这是 Daz 官方安装的插件，不是第三方。
- `docs\DAZ Studio\inlineHelp\_.dsx`（401,174 字节）等 5 个 `.dsx` 有大量 `<toolTip>/<statusTip>/<whatsThis>`。抽查 toolTip 普通文本命中 835/851、statusTip 578/831（多数已有），但扫描器完全不扫 `docs\`，Daz 新版本改这些文本时 `--diff` 不会发现；缺例有 `Click here to cancel the current operation.`、`Click to minimize the the application interface.`（原文如此）等。whatsThis 是 CDATA HTML，不能整段当纯文本比。这些是否都在 DS6 当前界面显示，未实测。
- `resources\RootCategories.txt`（22 KB、645 条路径）、`ContentTypes.txt`、125 个非 Tip `.txt`（含 `Filters\...`）：按叶名精确比对，250 个唯一叶名里 91 个非空叶名不在词库（`Dresses`、`Decor`、`Exterior`、`Backdrops` 等）。属不属于 DS6 实际展示的素材库分类、是不是有意保留的数据，待核；至少新版本差异不会被扫描器捕获。
- 内置 `.dsa` 约 132 处 `qsTr` 不少是动态 `qsTr(sText)`，`tip pages\Common\Module.dsa` 有 2 处 `QT_TR_NOOP(...)`；静态正则只收双引号单字面量。数量不大，最终仍要靠运行时记录兜底。
- 结论：**候选小项**——扫描器扩成 `plugins/**/*.dll`（任意子目录里 `dsp_` 开头的）、加 `docs/**/inlineHelp/*.dsx` 的 toolTip/statusTip、加 `RootCategories.txt`/`ContentTypes.txt`/`Filters` 叶名，先只进报告不进自动草稿，逐项确认是 UI 文本再收。低成本，收益是更新流程不漏。

### 4.5 与 DazBlender 的关系

- `DzApp.uiLanguage` 脚本属性存在（官方 changelog + 本机导出）；当前 DAZ汉化 只翻绘制、不改传给 `tr()` 的属性/节点数据，所以 `getLabel()` 等仍是英文，DazBlender 的脚本按 `getName()`/索引找属性不受影响。若将来改用官方 `setUiLanguage` + 官方语言包，需要重新核对标签、窗口标题对两个 DAZ 端脚本的影响。保持现在的路线即可。
- 两个 DAZ 插件与 DAZ汉化 的运行时插件在同一进程；DAZ汉化 的盲区清单（WebEngine、原生对话框）对兄弟插件界面不适用，它们走 `tr()`/绘制钩子，已有覆盖。
