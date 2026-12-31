# ExtremeZip · 极限无损压缩

[![v1.9.0 Beta](docs/images/release.svg)](RELEASE_NOTES.md) ![Windows x64](docs/images/platform.svg) [![MIT](docs/images/license.svg)](LICENSE)

[English](README.en.md) · [14 秒实机演示](docs/images/demo.mp4) · [测试报告](TEST_RESULTS.md) · [构建与发布](docs/RELEASING.md)

把一整个文件夹打包成不到 1 KiB 的 ZIP，剩下的数据去哪了？看看旁边的 `专属解压器.exe`。

ExtremeZip 把这个玩笑做成了可以完整还原文件的桌面工具。每次成功打包只生成两个文件，**发送和还原时缺一不可**。

| 文件 | 里面有什么 |
| --- | --- |
| `资料.zip` | 最多 1,000 字节的标准 ZIP，保存配对和校验信息，大文件模式还包含启动脚本 |
| `专属解压器.exe` | 独立还原界面、文件数据和必要的目录信息 |

程序按文件试用 Zstandard 压缩，节省空间时才保留压缩结果。**实际占用 = ZIP 大小 + 专属 EXE 大小**。小文件或已压缩的视频打包后可能更大。通用解压软件只能查看小 ZIP 的内容，无法单独还原资料。

![打包完成后，界面分别列出原始大小、ZIP 大小、解压器大小和实际合计大小](docs/images/pack.png)

## 下载与打包

在仓库的 **Releases** 中查找 `v1.9.0-beta`。普通用户选择 `ExtremeZip-v1.9.0-beta-windows-x64.zip`，开发者可选 `ExtremeZip-v1.9.0-beta-source.zip`。可用 PowerShell 的 `Get-FileHash` 计算下载文件的 SHA-256，与同版 `SHA256SUMS.txt` 核对。

1. 解开 Windows 发布包，运行 `ExtremeZip.exe`。无需额外安装运行库。
2. 拖入文件、多个文件或文件夹，选择已有的输出目录。第一次可保留“智能 · 按文件”和“自动”线程。
3. 点击“开始压缩”。完成后把新生成的 ZIP 和专属 EXE 一起发送，保留原文件名。请勿重打 ZIP。

## 收到文件后如何还原

> **仅运行来自可信来源的 EXE 和脚本。** 程序未签名。配对和 SHA-256 可以检测损坏，不能验证发送者身份。遇到系统拦截时请遵守安全策略。两份文件一起交付也不提供密码保护。

两份文件放在本机同一目录即可，收件人无需安装主程序。按打包完成时的提示选择入口。程序按**试压后预计的专属 EXE 大小**判断，原始文件超过 4 GiB 也可能直接启动。

| 默认打包结果 | 收件人操作 |
| --- | --- |
| 专属 EXE 小于 4 GiB | 双击 `专属解压器.exe`，程序在同目录查找配对 ZIP |
| 专属 EXE 达到 4 GiB | 用 Windows 文件资源管理器打开 ZIP，保持窗口打开，双击其中的 `Restore-xxxxxxxx.cmd`。若提示选择文件，请选收到的原 ZIP |

脚本使用系统自带的 Windows PowerShell 校验并启动一个临时还原工具。请保留命令窗口直到还原工具退出。如果已有可信的 `ExtremeZip.exe`，也可选择“兼容还原”，把两份原件作为数据读取。

选择已有的空目录，点击“开始还原”。工具会校验整个 EXE，逐个回读还原文件并核对 SHA-256。目标有同名项时停止，不自动打开还原出的文件。首次试用建议用副本，保留原始资料。

![随包还原工具显示专属 EXE、配对 ZIP、还原目录及 SHA-256 验证结果](docs/images/restore.png)

## 适用范围与构建

目标平台为 Windows 10 / 11 x64。界面为简体中文。Windows 11、带下载标记的文件及受限设备上的行为仍需验证。请参阅[实测范围和已知限制](TEST_RESULTS.md)及[使用手册](docs/GUIDE.zh-CN.md)，了解超大文件、手动等级、命令行和配对故障处理。

在 Windows x64 上安装 Visual Studio 2022 的“使用 C++ 的桌面开发”、Windows SDK、CMake 3.21+ 和 Python 3.10+ x64。在工程根目录通过 PowerShell 构建并运行回归测试，桌面测试需要可交互会话。

```powershell
.\build.ps1 -Test
```

成品位于 `build\Release\ExtremeZip.exe`。源码包含编解码依赖。

[更新记录](CHANGELOG.md) · [参与贡献](CONTRIBUTING.md) · [报告安全问题](SECURITY.md) · [MIT 许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)
