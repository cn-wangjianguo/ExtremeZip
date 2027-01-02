# ExtremeZip · 极限无损压缩

[![v1.9.1 Beta](docs/images/release.svg)](RELEASE_NOTES.md) ![Windows x64](docs/images/platform.svg) [![MIT](docs/images/license.svg)](LICENSE)

[官方网站](https://cn-wangjianguo.github.io/ExtremeZip/) · [English](README.en.md) · [14 秒旧版演示](docs/images/demo.mp4) · [测试报告](TEST_RESULTS.md) · [构建与发布](docs/RELEASING.md)

把一整个文件夹打包成不到 1 KiB 的 ZIP，剩下的数据去哪了？看看旁边的 `专属解压器.exe`。

ExtremeZip 把这个玩笑做成了可以完整还原文件的桌面工具。每次成功打包只生成两个文件，**发送和还原时缺一不可**。

**[v1.9.1 Beta 预发布](https://github.com/cn-wangjianguo/ExtremeZip/releases/tag/v1.9.1-beta)** · [Windows x64 便携包](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-windows-x64.zip) · [源码包](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-source.zip) · [SHA-256 校验文件](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/SHA256SUMS.txt)

> [!WARNING]
> **Windows 11 可能阻止 ZIP 内的脚本运行。** 本测试版未签名。遇到安全警告或“访问被拒绝”时，请停止运行脚本，勿关闭防护。若策略允许，请在可信主程序中选择 **兼容还原**，拖入原 ZIP。

| 文件 | 里面有什么 |
| --- | --- |
| `资料.zip` | 最多 1,000 字节的标准 ZIP，保存配对和校验信息。默认大包可包含启动脚本 |
| `专属解压器.exe` | 独立还原界面、文件数据和必要的目录信息 |

程序按文件试用 Zstandard 压缩，节省空间时才保留压缩结果。**实际占用 = ZIP 大小 + 专属 EXE 大小**。小文件或已压缩的视频打包后可能更大。通用解压软件只能查看小 ZIP 的内容，无法单独还原资料。

![旧版打包界面列出原始大小、ZIP 大小、解压器大小和实际合计大小](docs/images/pack.png)

## 获取与打包

下载上方便携包和 `SHA256SUMS.txt`。在下载目录打开 PowerShell，运行以下命令。确认输出的哈希与校验文件中同名文件那一行一致。若不一致，请勿运行。页面截图和演示来自旧版。

```powershell
Get-FileHash -Algorithm SHA256 .\ExtremeZip-v1.9.1-beta-windows-x64.zip
```

1. 解开 Windows 发布包，运行 `ExtremeZip.exe`。无需额外安装运行库。
2. 拖入文件、多个文件或文件夹，选择已有的输出目录。第一次可保留“智能 · 按文件”和“自动”线程。
3. 若收件方不允许运行脚本，先确认对方有可信主程序，再勾选 **无脚本**。所有大小都保留原有压缩策略，ZIP 中只放配对数据。
4. 点击“开始压缩”。把 ZIP 和专属 EXE 一起发送，说明所选模式，保留原文件名。请勿重打 ZIP。

## 收到文件后如何还原

仅运行来源可信的 EXE 和脚本。配对和 SHA-256 可检测损坏，无法验证发送者身份。两份文件一起交付时不提供密码保护。

把两份原件放在本机同一目录。默认模式按**试压后预计的专属 EXE 大小**选择入口。专属 EXE 达到 4 GiB 且无法使用脚本时，收件人需要可信主程序。

| 打包结果 | 收件人操作 |
| --- | --- |
| 无脚本，任意大小 | 使用可信主程序的 **兼容还原** |
| 默认，专属 EXE 小于 4 GiB | 双击 `专属解压器.exe`，程序在同目录查找配对 ZIP |
| 默认，ZIP 内有启动脚本 | 在来源可信且系统允许时，用文件资源管理器打开 ZIP，保持窗口打开，双击其中的 `Restore-xxxxxxxx.cmd`。若提示选择文件，请选收到的原 ZIP |

脚本使用 Windows PowerShell 校验并启动临时还原工具。请保留命令窗口直到工具退出。

**兼容还原**只读取两份原件，无需运行收到的 EXE 或脚本。可把两份文件一起拖到可信的 `ExtremeZip.exe` 图标，或右键 ZIP 用“打开方式”选择它。只打开 ZIP 时，主程序按配对编号查找同目录的 `专属解压器*.exe`。找不到或存在多个匹配时请手选。

选择已有的空目录，点击“开始还原”。工具会校验整个 EXE，逐个回读还原文件并核对 SHA-256。目标有同名项时停止，不自动打开还原出的文件。任一原件带互联网或受限区域标记时，新版还原工具会为还原文件保留较严格的区域编号。请选用支持该标记的 NTFS 目录。

![旧版随包还原工具显示专属 EXE、配对 ZIP、还原目录及 SHA-256 验证结果](docs/images/restore.png)

## 适用范围与构建

目标平台为 Windows 10 / 11 x64，界面为简体中文。原生 Windows 11 x64 尚待验证。环境与结果见[测试报告](TEST_RESULTS.md)。超大文件、压缩等级、命令行和配对问题见[使用手册](docs/GUIDE.zh-CN.md)。

在 Windows x64 上安装 Visual Studio 2022 的“使用 C++ 的桌面开发”、Windows SDK、CMake 3.21+ 和 Python 3.10+ x64。在工程根目录通过 PowerShell 构建并运行回归测试，桌面测试需要可交互会话。

```powershell
.\build.ps1 -Test
```

成品位于 `build\Release\ExtremeZip.exe`。源码包含编解码依赖。

[更新记录](CHANGELOG.md) · [参与贡献](CONTRIBUTING.md) · [报告安全问题](SECURITY.md) · [MIT 许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)
