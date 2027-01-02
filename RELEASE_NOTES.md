# ExtremeZip v1.9.1 Beta · 极限无损压缩

**候选版本 / Proposed tag** `v1.9.1-beta` · Windows x64 · MIT · 简体中文界面

## 本版变化

- 新增 **无脚本** 选项（`--pack-no-script`）。所有大小都保留智能或手动 Zstandard 策略，ZIP 中只放配对数据。若专属 EXE 达到 4 GiB，收件人需要已有的可信主程序。
- **兼容还原** 支持把两份原件一起拖到可信的 `ExtremeZip.exe` 图标，或右键 ZIP 用“打开方式”选择它。程序只读取配对数据，确认还原目录并点击“开始还原”后才写出文件。
- 若任一原件带互联网或受限区域标记，新版还原工具会把较严格的 `ZoneId` 保留到还原文件。请选用 NTFS 目录。无法保留标记时还原停止。

候选包 `ExtremeZip-v1.9.1-beta-windows-x64.zip` 请与同批 `SHA256SUMS.txt` 核对后解开。源码包为 `ExtremeZip-v1.9.1-beta-source.zip`。每次打包仍只生成两份文件，实际总大小为 ZIP（最多 1,000 字节）与专属 EXE 之和。

默认按试压后预计的专属 EXE 大小选择入口。小于 4 GiB 时双击专属 EXE。达到 4 GiB 时，在来源可信且系统允许的前提下，用 Windows 文件资源管理器打开 ZIP，保持窗口打开并双击其中唯一的 `Restore-xxxxxxxx.cmd`。保留命令窗口直到还原工具退出。

**已知限制**　旧版在 Windows 11 ARM64 的 x64 仿真环境中曾遇到下载脚本触发安全警告、无标记对照出现“访问被拒绝”。原生 Windows 11 x64 需要单独验证。程序未签名，哈希无法验证发送者身份。遇到警告或拦截请停止，勿关闭防护。若策略允许读取数据，可用自己的可信主程序进行兼容还原。请保留备份，两份文件不提供密码保护。

## What's new

- **无脚本** (`--pack-no-script`) keeps the smart or manual Zstandard settings and writes a data-only ZIP at any size. For a companion EXE of 4 GiB or more, the recipient needs a trusted copy of the main app.
- **兼容还原** (Compatibility restore) accepts both files dropped on a trusted `ExtremeZip.exe` icon, or a ZIP sent to it via **Open with**. It reads the pair as data. Choose an empty folder and click **开始还原** to proceed.
- If either input carries an Internet or Restricted Sites mark, the new reader preserves the stricter `ZoneId` on restored files. Choose NTFS. Restore stops if the mark cannot be written.

Check `ExtremeZip-v1.9.1-beta-windows-x64.zip` against the matching `SHA256SUMS.txt` before extracting. The source archive is `ExtremeZip-v1.9.1-beta-source.zip`. Each pack still produces just two files. Count the ZIP (at most 1,000 bytes) and the companion EXE together.

By default, the estimated companion size after trial compression determines the entry point. Below 4 GiB, open the trusted companion EXE. At or above 4 GiB, if trusted and permitted, open the ZIP in Windows File Explorer, keep it open and double-click its sole `Restore-xxxxxxxx.cmd`. Leave the console open until the reader exits.

**Known limits**　An earlier build under x64 emulation on Windows 11 ARM64 triggered a security warning for the downloaded script. An unmarked control reported “Access is denied”. Native Windows 11 x64 needs separate validation. The binaries are unsigned. Hashes cannot authenticate senders. Stop at warnings or blocks and leave protections enabled. If policy permits reading the data, use your own trusted app for compatibility restore. Keep backups. The pair offers no password protection.
