# ExtremeZip v1.9.1 Beta · 极限无损压缩

**预发布版 / Pre-release** · `v1.9.1-beta` · Windows x64 · 简体中文界面 · MIT

[Windows x64 便携包](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-windows-x64.zip) · [源码 / Source](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-source.zip) · [SHA-256](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/SHA256SUMS.txt) · [测试记录 / Test results](https://github.com/cn-wangjianguo/ExtremeZip/blob/v1.9.1-beta/TEST_RESULTS.md)

## Windows 11 用户请先看

**程序未签名，ZIP 内脚本在部分环境下无法启动。** 在 Windows 11 ARM64 上运行 x64 程序的四轮实测中，下载脚本均停在安全警告，测试未代为确认。四次本地生成的无标记脚本均报告“访问被拒绝”。其中两次观察期内还记录到 Defender 检测及操作事件，未确认涉及的对象。原生 Windows 11 x64 尚待验证。

遇到拦截时请停止启动，保留系统防护。若组织允许读取数据，建议按以下步骤使用 **兼容还原**。

1. 把原 ZIP 和专属 EXE 放在同一目录，保留两份原件。
2. 将 ZIP 拖到自己信任的 `ExtremeZip.exe` 图标，或在主程序中选择 **兼容还原**。若没有唯一匹配，请手动选择同组 EXE。
3. 确认配对，选择有写入权限的 NTFS 空目录，点击 **开始还原**。主程序只读取这两份文件，不执行收到的 EXE 或脚本。

当专属 EXE 达到 4 GiB 且无法使用脚本时，收件人需要可信主程序。发送前请确认对方已有可用的主程序。

## 本版变化

- 新增 **无脚本** 选项和 `--pack-no-script`。ZIP 只含配对数据，保留智能压缩、手动等级和多线程。默认模式依然可用。
- 主程序支持从 ZIP 自动匹配同目录的专属 EXE。主程序和配对都由浏览器下载时，四次兼容还原的 SHA-256 和来源标记均正确。
- 新版读取器继承两份原件中较严格的互联网或受限区域标记。若无法保留，程序停止还原。

打包仍只生成两个文件，ZIP 最多 1,000 字节。请将专属 EXE 一并计入实际大小。解开便携包前请按文件名核对 `SHA256SUMS.txt`。哈希用于检查文件完整性，无法确认发送者身份。请保留原始数据备份。

## English

**Windows 11 limitation.** The app is unsigned. In four x64 trials on Windows 11 ARM64, scripts in browser-downloaded ZIPs stopped at security prompts that testers left unanswered. All four locally generated, unmarked controls reported “Access is denied.” Two observation windows also contained Defender detection and action events. The affected object is unknown. Native Windows 11 x64 remains unverified.

Stop at security warnings and keep protections enabled. If policy permits reading the data, use **兼容还原** (Compatibility restore).

1. Keep the original ZIP and companion EXE together.
2. Drop the ZIP onto your own trusted `ExtremeZip.exe` icon or choose **兼容还原** in the main app. Select the companion manually if there is no unique match.
3. Confirm the pair, choose an empty, writable NTFS folder and click **开始还原** (Restore). The app reads both files as data without running either the received EXE or the script.

**无脚本** (No script, `--pack-no-script`) creates a metadata-only ZIP and retains smart compression, manual levels and multithreading. The default mode remains available. When a companion reaches 4 GiB and scripts are unavailable, the recipient needs a trusted copy of the main app. The new reader preserves the stricter Internet or Restricted Sites zone and stops if it cannot write it. All four restores with both the app and the pair downloaded through the browser passed hash and zone checks.

Each pack produces two files. The ZIP is at most 1,000 bytes. Count the companion EXE towards the total. Verify the named downloads against `SHA256SUMS.txt` before extraction. Checksums cannot authenticate senders. Keep backups.
