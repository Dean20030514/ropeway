# 调研第三部分第 20 节：第四轮：29.4、第 32 项、35.0、`ShapeKey.points`（2026-12-23）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

只读子代理查 GitHub、源码和论文，本机只读核对；没启动 DAZ 和 Blender。

29.4（一个编好的模块、`synth`、假手机）：

- 一个 `dbb_format.pyd` 就能当“带子模块的包”用，条件只有一个：初始化时把每个子模块按运行时的全名登记进 `sys.modules`（全名取自模块自己的 `__name__`，扩展里和测试里的前缀不同，不能写死）。本机用现有的 `_core.pyd` 在 3.13.13 和 3.15.3 上试过。PyO3 自己不做这件事（[#759](https://github.com/PyO3/pyo3/issues/759)、[#1517](https://github.com/PyO3/pyo3/issues/1517)、[#3900](https://github.com/PyO3/pyo3/issues/3900)）。
- 坑：`#[pymodule] fn dbb_format` 会生成同名的 `mod`，和外部 crate `dbb_format` 撞名，要写成 `#[pyo3(name = "dbb_format")]`；本机上旧的 `src/dbb_format/` 文件夹（git 不管的 `_core.pyd`、`__pycache__`）会挡住新文件，`cargo xtask pymodule` 要把它删掉；文件缺失时 `from . import dbb_format` 的报错是误导的“circular import”，用 `importlib.import_module` 才说清楚。
- Windows 的 `.pyd` 和 Linux 的 `.abi3.so` 放在一个文件夹里互不影响。清单里缺 `platforms`，要补上。
- `synth` 只用到传进来的 `rng.uniform`，自己写约 60 行 MT19937 就能和 Python 逐位一致。
- iFacialMocap 有了新的二进制协议 Face Motion v3；我们用的文字协议没变，这次不用管。

第 32 项（不靠 DLL 的接收端，用户 2026-12-23 决定不做）：

- 它要帮的是被智能应用控制（SAC）拦住 DLL 的用户。但下一版 Blender 扩展里有没签名的编好的模块，SAC 会先把整个 Blender 扩展拦住，那时没有东西能往脚本接收端发。同样的事别处已经发生（[dcc-mcp-blender#387](https://github.com/dcc-mcp/dcc-mcp-blender/issues/387)、[character-dna-addon#388](https://github.com/poly-hammer/character-dna-addon/issues/388)）。
- 剩下能帮到的：没有管理员权限、杀毒软件删了 DLL、DAZ 版本不对。
- 以后重开时有用的：`DzCallBack` 在脚本结束后还在（12-05 的探测用的是 `connect()`，脚本一结束就断开，说明不了问题）；`setScriptFunction` 的闭包能留住状态；`setConnection(…, true)` 让定时器死掉时回调也消失，可以拿来判断定时器还在不在。都没实测。

35.0（量滑步）：

- 常用的滑步指标按“脚够低、够快”判断，在一段脚钉死在地上的合成走路上也会报滑步（按 GMD、Kimodo 的阈值是 12.5%、10.5%）。所以用生成器自己知道的着地帧，量每次着地里脚的最大水平移动。
- 误差的来源可以算出来：着地时源的脚不动，目标脚的移动就等于各段骨长差乘上骨头转过的角度。用 [factorio-avatar-baker#64](https://github.com/xolopup/factorio-avatar-baker/issues/64) 公布的尺寸代进去得 13.87 毫米，它实测 14 毫米。
- 只改一种比例（大腿占比、髋宽、脚长各差 2–3 厘米）约 0.4–0.5 厘米；换成 Genesis 9、Genesis 8 女性真实的关节位置，模型给出 1.2–2.8 厘米。
- 按腿长（大腿加小腿）缩放髋的移动，不按髋高：上面那个项目 12-18 改成了这样；在模型里平脚时的滑步约减半，蹬地时不一定。第 27 项定的是髋高，要改由用户定。
- 1 厘米的限度合理：一篇研究说观众多数情况下 2.1 厘米以下看不出来（Pražák 等 2011，只看到摘要）。

`ShapeKey.points`（逆6）：

- 4.1 加的（[#116637](https://projects.blender.org/blender/blender/pulls/116637)），值和长度与 `.data` 相同，不需要另外打更新标记。最低版本是 5.2，`getattr` 的退路是死代码。
- 快的条件是连续的 float32 缓冲区：读写各约 200 倍；传 Python 列表只有 3–4 倍。整个导入里这一步占得很少，好处主要是代码简单。
