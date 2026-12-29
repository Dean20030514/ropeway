# Ferry 第 32 项：不靠插件 DLL 的接收端

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 来源：候选第 5 条（Smart App Control 拦下未签名的 DLL 时；SAC 论坛 8、GitHub 约 6）。
- 范围：做法 B。一个“开始接收”脚本（DAZ Script，调 DAZ 的接口）用 `DzCallBack` 加挂在主窗口下的 `DzTimer`（防回收），每 500 ms 跑一次 `dbb_listen_tick.dsa`（防重入，模态框、进度条、载入中都跳过），每 5 s 写一次在线状态，每次认领一个请求，交给 `link.handleClaimed`；插件已在听或回调已存在时拒绝启动；“停止接收”脚本删掉回调。没有 DLL 时没有 File > Send To 菜单项，也不经 `StartupScript.dsa` 自动启动。
- 验收：
  1. 独立 DAZ 实例里（`DBB_SCRIPTS` 指向不存在的文件夹，插件不接管信箱）Blender → DAZ 来回通过；用时、CPU、内存写进记录；关 DAZ 后 10 s 内退出；插件在听时拒绝启动。
  2. 负向对照：不挂父对象的定时器被回收后不再接收。
- 代价：在线状态拿不到进程号，要改 SPEC.md “Mailbox”（影响 DazBlenderMCP，开工前把改法写成文字问它的会话）；嵌套执行可能死锁（daz-script-server `MainThreadCall.h`），要实测；SAC 在本机关着，被拦的情形测不了。第 28 项改的是插件里的信箱代码，与这里的脚本接收端互不替代，开工时对一下两边对信箱的写法。
- 2026-12-17 调研第 18 节补充的做法要点：回调用 `DzCallBack`（属于 `DzCallBackMgr`，脚本结束后还在），名字 `Ferry.listen`、组 `Ferry`，`setConnection(…, garbageCollect=true)`，`setScript(<.dsa 的绝对路径>, false)`；每次进来先停定时器、`finally` 里再开，状态放在回调对象的动态属性上；忙碌时（`App.hasActiveModalWidget()`、进度条、`Scene.isLoading()`、渲染中、`App.isClosing()`）跳过；
  先用 `DzDir` 看收件箱，有请求才载入 `dbb_link.js`。12-05 的定时器探测失败多半是脚本结束时 `connect()` 的连接被释放，探测时分开试从文件、嵌入代码和 `setScriptFunction` 三种。排在 29.3 之后（“已答复”第 49 条）。
