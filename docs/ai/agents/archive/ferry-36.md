# Ferry 第 36 项：导入时无符号属性用 `'I'`

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-17），没变快，按验收第 1 条撤回代码；探针 `tests/blender/probe_buffer_formats.py` 和 `platform-facts.md` 里的数字保留，格式表后来用进了 29.2 的整块字节接口。数字和撤回的改动在 `history.md`。

## 36. 导入时无符号属性用 `'I'`

- 来源：调研第 18 节：Blender 的 `foreach_set`/`foreach_get` 只有格式字母与属性类型完全一致才整块复制，否则逐项（Blender #167412）；`importer.py` 给无符号的 `vertex_index`、`loop_start`、`material_index` 传 `array("i")`，`bake.py`、`hdshape.py`、`hair.py` 用 `np.int32` 接 `foreach_get`（Windows 上是 `'l'`）。
- 范围：改成与属性匹配的类型（`array("I")`、`np.uintc`/`np.intc`），结果不变。扩展本来就是 `bpy`，按全局约定属于小改动，照原语言改。29.2 的字节接口用同一张格式表。
- 验收：
  1. G9 性能测试（`tests/blender/check_perf_g9.py`）在 5.2、5.3 改前改后各测一次，导入结果逐项相同，用时写进记录；没变快就记下数字、撤回。
  2. 加一个按表核对各字段格式字母的测试；负向对照：写错一个字母时变红。
- 代价：小。
- 已完成（2026-12-17），没变快，按第 1 条撤回：
  - 先实测（`tests/blender/probe_buffer_formats.py`，5.2.6、5.3.1 结果相同）：无符号 INT 属性要 `'I'`，其他 INT 要 `'i'`，浮点要 `'f'`。`edges.vertices`、`loop_start` 用对的字母快 100–300 倍；`vertex_index`、`loop_total`、`material_index`、三角形的 `vertices` 走取值函数，也快约一倍；Windows 上 numpy 的 `int32` 是 `'l'`，任何属性都不对。
  - 做了一版：格式表 `buffers.FORMATS`，改了 `importer`、`bake`、`hdshape`、`hair`、`shading`。按表核对 RNA 类型的 Blender 测试两版都通过，`I`、`i`、`f` 各写错一个时变红；静态检查扫出改前的 15 处。六个合成测试通过，G9 导入结果与改前逐项相同。
  - G9 用时：改前、改后在空闲的机器上连着测（第一次测改后时 DazBlenderMCP 在渲染，CPU 满载，那组不算）。网格阶段 5.2 0.259 → 0.256 s，5.3 0.265 → 0.251 s；总时间 1.226 → 1.256 s、1.247 → 1.231 s，都在三次之间的波动以内。G9 包只有 3.6 万面、14.4 万角，按探针的速率只省 2–3 ms。
  - 代码已撤回，扩展与 `d5c8de4` 相同；保留探针和 `platform-facts.md` 里的数字。整套改动（含两个测试）存在本机的 `work/item36-buffers.patch`（`work/` 不进 git），29.2 的字节接口要用这张格式表时可以从这里取回。
