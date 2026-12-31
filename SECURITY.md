# 安全问题

## 怎么报告

不要开公开的 issue。在本仓库的 **Security** 页点 **Report a vulnerability**，用 GitHub 的私下漏洞报告提交；报告只有你和维护者看得到，修好后再决定是否公开。

请写明：Ropeway 版本、受影响的部分、复现步骤和能造成的后果。不要附 DAZ 素材。

## 支持的版本

还没有发布版，现在只修 `main` 分支上最新的源码。有了发布版以后，只修最新的那个。

## 范围

属于 Ropeway 的：

- 读交换包：DAZ 端和 Blender 端读入别人给的交换包（`manifest.json`、`objects/` 下的数组文件、贴图路径）时越界读写、写到包外的位置或执行代码。
- 信箱文件夹（一键互传和 AI 助手的工具调用都经过它：用户文件夹下的 `.ropeway\mailbox`，或 `ROPEWAY_MAILBOX` 指的位置）：别的程序或用户借它让 DAZ、Blender 载入、覆盖文件或运行 AI 助手的工具。
- iFacialMocap 实时接收：监听的 UDP 端口收到的数据。
- 安装程序 `ropeway.exe`：复制、删除或改动的文件超出它该动的范围（插件一步以管理员权限重新运行它自己，只复制或删除 `plugins` 里的插件 DLL）。

不属于的：DAZ Studio、Blender 本身的问题请报给 DAZ 3D 和 Blender 基金会。
