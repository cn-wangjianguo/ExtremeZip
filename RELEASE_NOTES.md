# ExtremeZip v1.9.1 Beta · 极限无损压缩

**预发布版 / Pre-release** · `v1.9.1-beta` · Windows x64 · 简体中文界面 · MIT

[Windows x64 便携包](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-windows-x64.zip) · [源码 / Source](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-source.zip) · [SHA-256](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/SHA256SUMS.txt) · [测试记录 / Test results](https://github.com/cn-wangjianguo/ExtremeZip/blob/v1.9.1-beta/TEST_RESULTS.md)

> **Windows 11 可能阻止 ZIP 内的脚本运行。** 本测试版未签名。遇到安全警告或“访问被拒绝”时，请停止运行脚本，勿关闭防护。若策略允许，请在可信主程序中选择 **兼容还原**，拖入原 ZIP。

## 本版变化

- 新增 **无脚本** 选项和 `--pack-no-script`。ZIP 只含配对数据，保留智能压缩、手动等级和多线程。默认模式依然可用。
- **兼容还原** 自动匹配同目录的专属 EXE，无需运行收到的 EXE 或脚本。确认配对后，选择 NTFS 空目录，点击 **开始还原**。
- 新版读取器继承两份原件中较严格的互联网或受限区域标记。若无法保留，程序停止还原。

打包仍只生成两个文件，实际大小为 ZIP（最多 1,000 字节）与专属 EXE 之和。若专属 EXE 达到 4 GiB 且无法使用脚本，收件人需要可信主程序。

解开便携包前请按文件名核对 `SHA256SUMS.txt`。哈希可检查完整性，无法确认发送者身份。请保留原始数据备份。

## English

> **Windows 11 may block the script inside the ZIP.** This beta is unsigned. If you see a security warning or “Access is denied,” stop and keep protections enabled. If policy permits, select **兼容还原** (Compatibility restore) in your trusted copy of ExtremeZip and drop in the original ZIP.

- **无脚本** (No script, `--pack-no-script`) creates a metadata-only ZIP and retains smart compression, manual levels and multithreading. The default mode remains available.
- **Compatibility restore** finds the matching companion in the same folder without running the received EXE or script. Confirm the pair, choose an empty NTFS folder and click **开始还原** (Restore).
- The new reader preserves the stricter Internet or Restricted Sites zone and stops if it cannot write it.

Each pack produces two files. Count both the ZIP (at most 1,000 bytes) and the companion EXE towards the total. If the companion is 4 GiB or larger and scripts are unavailable, the recipient needs a trusted copy of the main app.

Verify the named downloads against `SHA256SUMS.txt` before extraction. Checksums cannot authenticate senders. Keep backups.
