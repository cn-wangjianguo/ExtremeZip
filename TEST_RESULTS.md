# ExtremeZip v1.9.1 Beta · 测试记录 / Test results

### Windows 11 下载与还原 · 两批合计

[第一批](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53129677208)和[第二批](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53130439074)在 Windows 11 Enterprise 10.0.26200 ARM64 上运行 x64 应用。每批两轮。受测对象为从相同产品源码独立编译的 Actions 临时构件，配对只含合成文本。无脚本 ZIP 均为 291 字节，脚本 ZIP 分别为 994 和 992 字节。超大文件的本地测试另列于下方。

| 场景 / Scenario | 完成还原 / Restored | 观察结果 |
| --- | ---: | --- |
| 下载主程序 / Downloaded app | 4/4 | 带标记程序创建本地配对并还原 |
| 下载小型专属 EXE / Downloaded companion | 4/4 | 自动配对，哈希与来源区域正确 |
| 下载 ZIP 内的脚本 / Downloaded script | 0/4 | 均停在系统警告，未确认警告后的行为 |
| 无标记对照 / Local unmarked script | 0/4 | 均出现 Access is denied |
| 可信主程序读取下载配对 / Trusted app reading downloaded pairs | 16/16 | 4 轮 × 2 种配对 × 2 种入口，界面与命令行均通过 |
| 主程序和配对均经浏览器下载 / Both app and pairs downloaded | 4/4 | 仅第二批，2 轮 × 2 种配对，均自动匹配，哈希和来源区域正确 |

第二批无标记对照的[第一次](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53130439074/job/164526031230)和[第二次](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53130439074/job/164526031212)在观察时段各记录到一次 Defender 1116 和 1117 事件。[微软说明](https://learn.microsoft.com/en-us/defender-endpoint/troubleshoot-microsoft-defender-antivirus#event-id-1116)将两者分别列为检测和操作事件。只收集事件计数，无法确认涉及的具体文件和处置类型。若策略允许读取数据，请使用可信的主程序进行[兼容还原](RELEASE_NOTES.md)。

Both batches used temporary builds on Windows 11 ARM64 under x64 emulation. Browser-downloaded scripts stopped at a security warning. The unmarked controls reported access denied. Defender event counts in the second batch cannot identify the affected object. Native Windows 11 x64 still needs testing.

### 复现与范围

[本地回归脚本](tests/restricted191.py)覆盖无脚本打包、文件锁、配对错误、重名副本及按 ZIP 自动匹配。附加参数 `--large` 使用 5 GiB 加 37 字节的合成输入，要求压缩后专属 EXE 仍超过 4 GiB，并核对还原内容的 SHA-256 和来源标记。该项只在本地单独运行。

Windows 11 结果请按提交查看[浏览器下载观察](https://github.com/cn-wangjianguo/ExtremeZip/actions/workflows/receive-pairs.yml)和[客户端回归](https://github.com/cn-wangjianguo/ExtremeZip/actions/workflows/windows-client.yml)。浏览器测试使用保留一天的候选程序和合成配对。遇到安全提示时不代替用户确认。请单独核对每项 `OBSERVATION`，工作流正常结束也可能表示已记录拦截。ARM64 客户端运行 x64 程序的结果不能代替原生 x64 验收。

Read each browser observation separately. A completed workflow can include a security prompt without a verified restore. The data-only test uses a separate trusted build, checks both received files and their marks before and after recovery, and verifies the restored SHA-256.

### v1.9.1 Beta 首轮实测 · a0a6989

下表仅对应[本次构建的代码](https://github.com/cn-wangjianguo/ExtremeZip/commit/a0a69895e9d289c1f08d4a2035e9243f0450ca2a)。Windows 11 为 Enterprise 10.0.26200 ARM64，运行 x64 应用。接收测试包由 GitHub Actions 临时提供，浏览器下载后用资源管理器组件解开，核对每个文件哈希。未代为确认任何安全提示。

| 入口 | 完成情况 | 验证内容 |
| --- | --- | --- |
| [真实下载主程序与小型专属 EXE](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53129677208) | 各 2/2 | 主程序制作本地配对后还原。专属 EXE 还原下载的数据并保留 ZoneId=3 |
| 同批下载的脚本 | 0/2 | CMD 带 ZoneId=3，停在打开文件安全提示。未测试确认后的行为 |
| 云端本地生成的无标记脚本 | 0/2 | 两次出现 Access is denied，未确认具体原因 |
| 可信主程序读取下载的两种配对 | 8/8 | 两轮 × 两种配对 × 界面和命令行。输出哈希和来源区域正确。两份原件和各自的来源标记未改变 |
| [Windows 11 客户端回归](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53129677214) | 18/18 集成用例，3 轮界面和模拟标记回归 | 包括文件占用、配对歧义和手动选择 |
| [Windows Server x64 构建](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53129677285) | 8/8 | 命令行回归和打包检查 |

本地 Windows 10 x64 通过全部 13 组 CTest。两份独立的 5,368,709,157 字节输入分别验证无脚本和默认模式，均保留 Zstandard 压缩、只生成两份文件、还原 SHA-256 一致。无脚本组为 289 字节 ZIP 和 4,363,823,168 字节 EXE，使用带模拟区域标记的原件。默认组为 992 字节 ZIP 和 4,364,487,977 字节 EXE，经资源管理器打开本地脚本。首次默认组测试单独改了测试进程的临时目录，导致未匹配到资源管理器启动的窗口。恢复一致的临时目录并用 `--temp-dir` 指定工作区后完整通过。

**Keep in Beta.** Downloaded applications and data-only restores succeeded on the ARM64 client. Downloaded scripts required user confirmation, and unmarked controls reported access denied. The two large-file round trips above were performed on Windows 10 x64.

## 历史记录 / v1.9.0 Beta only

以下数据来自本次**本地 Windows x64 便携包**的同一份主程序。测试使用合成文件。机器路径、账号、临时文件名和逐行原始日志未纳入发布。不同时间重新编译的文件哈希可能变化。

Local build tested on Windows 10 22H2 x64 with MSVC 2022, Windows PowerShell 5.1 and Python 3.12 x64. All 10 CTest suites passed. Three large-file round trips preserved the original SHA-256 values. Two crossed the 4 GiB companion threshold and used Explorer. The third used a directly launched companion. Windows 11 and files marked as downloaded still need validation.

云端的 6 组命令行测试结果见 [GitHub Actions](https://github.com/cn-wangjianguo/ExtremeZip/actions/workflows/windows.yml)。桌面及大文件测试单独在本地运行。

GitHub Actions runs the six CLI suites. For legacy compact packages, some Windows tar builds cannot read Chinese filenames on the command line. The tests pass the open file to tar through standard input. If this affects manual extraction, use the first File Explorer method in the bundled guide or Compatibility restore.

## 构建与常规测试

- C++17、MSVC x64 Release，主程序和读取器均标记为预发布版。主程序版本 `1.9.0-beta`，固定文件版本 `1.9.0.0`。
- 6 组命令行回归全部通过，覆盖集成、异常输入、压缩、损坏数据、等级与线程、智能识别。
- 4 组桌面回归全部通过，覆盖原生拖入、取消和错误处理、后台配对、主窗口和独立还原界面。
- 连续 24 组重名打包生成 48 个文件，配对标识各不相同。脚本 ZIP 大小为 994–998 字节。修改脚本并重算 CRC、损坏载荷均被拒绝。
- 修改工具前缀 1 字节后，脚本在启动前拒绝了损坏的读取器。独占 EXE 直到脚本报告首次读取失败，释放后同一次启动继续，手动确认还原并通过哈希校验。
- [14 秒操作演示](docs/images/demo.mp4) 使用 141,223,360 字节的合成 CSV。普通配对为 291 字节的 ZIP 和 13,679,904 字节的 EXE。录制流程完成了独立读取器还原与哈希比对。

## 大文件 / Large files

三组均由默认图形界面打包，每组只输出两个文件。还原前用户操作由测试程序在本轮窗口内完成。没有对系统安全提示作自动确认。

| 样本 / Input | 原始字节 | ZIP 字节 | EXE 字节 | 实际合计字节 | 还原入口 |
| --- | ---: | ---: | ---: | ---: | --- |
| 混合数据 / Mixed | 5,368,709,157 | 995 | 4,364,452,553 | 4,364,453,548 | ZIP |
| 随机数据 / Random | 4,296,015,909 | 994 | 4,297,307,538 | 4,297,308,532 | ZIP |
| 重复数据 / Repetitive | 4,296,015,909 | 297 | 273,217,856 | 273,218,153 | EXE |

混合样本每 16 MiB 包含 13 MiB 随机数据与 3 MiB 重复片段。Zstandard 帧本身达到 **4,363,160,918 字节**。两份输出合计比原件小 1,004,255,609 字节。随机样本合计大于原件。[打包截图](docs/images/pack.png)和[还原截图](docs/images/restore.png)来自混合数据本次运行。

两组 ZIP 入口均使用资源管理器调用 ZIP 内成员的默认打开操作，分别在启动和还原阶段运行 6 个压缩负载线程与一个读写线程。测试要求从启动资源管理器测试助手直到确认“开始还原”可用不超过 55 秒。总启动时间包含导航，调用后时间从执行默认打开操作算起。整机 CPU 忙碌率按 GetSystemTimes 采样估算。

| 样本 | 总启动 | 调用后至就绪 | 启动 CPU | 还原期间施压 | 还原 CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| 混合 | 18.693 s | 7.389 s | 100.00% | 36.662 s | 99.78% |
| 随机 | 16.259 s | 7.708 s | 100.00% | 24.267 s | 99.99% |

每种大文件样本测了一次。这里没有对其他版本作速度承诺，也不能据此排除偶发超时。程序未签名。下载标记、受限环境、其他 ZIP 关联及系统负载可能改变结果。历史[EXE 边界实验](tests/probe/README.md)独立于这次 Beta 回归。

## SHA-256

| 对象 / Item | SHA-256 |
| --- | --- |
| ExtremeZip.exe | `0ae908793bf8a13c50774b7a9051da1de7ce4cda5d305220d268d0ff1ec10e1c` |
| Reader.exe | `572021a58c3223f7cee2767e9302d19b2938acf12497128da8f8357285d815fe` |
| 混合原件与还原结果 | `620d6a7e3bc1d90c953678887c4cd57481fd78f338b089fc9ff913a24e000149` |
| 随机原件与还原结果 | `d558861349a88fa8d3dee083f36c8f92ec152acbfcf4f39871ba8b24018a5206` |
| 重复原件与还原结果 | `0ee16e1946b7eaf230f08917421a1fdf9996ebfb4f5ad4994e26f93daf6860cc` |

## 复测 / Reproduce

请使用可交互 Windows 桌面、本地 NTFS 测试目录和可信构建。按顺序运行，临时磁盘至少保留 16 GiB。压力测试会显著增加 CPU 和磁盘占用。每次合成数据的哈希和耗时会不同。

```powershell
.\build.ps1 -Test
$app = '.\build\Release\ExtremeZip.exe'
python -X utf8 -B .\tests\ticket14.py $app
python -X utf8 -B .\tests\reject14.py $app
python -X utf8 -B .\tests\locked19.py $app
python -X utf8 -B .\tests\launch15.py $app --large --workers 6
python -X utf8 -B .\tests\launch14.py $app --large --workers 6
python -X utf8 -B .\tests\large13.py $app --case compressible
```
