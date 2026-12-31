# ExtremeZip v1.9.0 Beta · 极限无损压缩

**标签 / Tag** `v1.9.0-beta` · Windows x64 · MIT · 简体中文界面

## 第一次使用

下载 `ExtremeZip-v1.9.0-beta-windows-x64.zip`，核对 `SHA256SUMS.txt`，解压后运行 `ExtremeZip.exe`。开发者可下载 `ExtremeZip-v1.9.0-beta-source.zip`。首次试用请用测试文件，并保留备份。

- 拖入文件或目录，智能选择 Zstandard 压缩策略，或手选等级和线程。
- 每组只生成两份原件。ZIP 最多 1,000 字节，主要数据在专属 EXE 中。请一起发送两份文件，真实总大小看两者之和。
- 通常双击专属 EXE。预计达到 4 GiB 时，按打包提示在 Windows 文件资源管理器中打开 ZIP，双击其中唯一的 CMD 脚本。收件人无需安装主程序。
- 选择空目录，手动确认还原。程序验证配对、整包及还原内容，拒绝覆盖同名目标。

**使用限制**　应用和配对程序均未签名。请只运行可信来源的 EXE 或脚本，尊重系统及单位安全策略。哈希无法鉴别发送者。两份文件一起传递不提供密码保护。Windows 10 x64 已本地实测，Windows 11 和带下载标记文件仍需验证。系统负载和安全策略可能导致启动延迟或被阻止。

## First release

Download `ExtremeZip-v1.9.0-beta-windows-x64.zip`, compare its SHA-256 with `SHA256SUMS.txt`, extract it and run `ExtremeZip.exe`. The UI is in Simplified Chinese. Developers can use `ExtremeZip-v1.9.0-beta-source.zip`.

Drop files or folders and choose smart or manual Zstandard settings. Each pack produces a ZIP of at most 1,000 bytes and a companion EXE containing the bulk of the data. Send both files and count both sizes. Open the companion EXE for ordinary pairs. For packages at or above the 4 GiB threshold, follow the app's prompt to open the ZIP in Windows File Explorer and double-click its single CMD member. Select an empty destination and confirm the restore. The tool verifies the pair and reads back the restored files.

**Limitations**　The executables are unsigned. Only run trusted executables and scripts. Respect system warnings. Hash verification does not authenticate senders. Keep backups. Local tests covered Windows 10 x64. Windows 11 and files marked as downloaded need further testing. Startup depends on system load and policy.
