# ExtremeZip v1.9.0 Beta · Windows x64

## 开始使用

1. 解开发布包，运行 `ExtremeZip.exe`。界面为简体中文。第一次建议用测试文件。
2. 拖入文件或文件夹，选择已有的输出目录，点击“开始压缩”。
3. 一起发送生成的 ZIP 和专属 EXE，保留文件名。ZIP 最多 1,000 字节，真实总大小要加上 EXE。
4. 将两份原件放在同一个本地目录。普通配对双击专属 EXE。若打包结果提示从 ZIP 启动，用 Windows 文件资源管理器打开 ZIP，保持窗口打开，双击其中唯一的 `Restore-xxxxxxxx.cmd`，保留命令窗口至还原工具退出。
5. 选择空目录并点击“开始还原”。完成前请保留备份，应用不会自动打开还原出的文件。

**只运行来源可信的程序和脚本。** 本版未签名。SHA-256 不验证发送者身份，配对也不提供密码保护。若来源不明，可在自己可信的主程序中选择“兼容还原”，把两份文件当作数据读取。请遵守系统安全提示和组织策略。Windows 11 仍需验证。

## Quick start

1. Extract this release and open `ExtremeZip.exe`. The user interface is in Simplified Chinese. Start with disposable files.
2. Drop files or folders, choose an existing output directory and click **开始压缩** (Pack).
3. Send the ZIP and companion EXE together without renaming them. The ZIP is at most 1,000 bytes. Add the EXE size to see the actual total.
4. Keep both parts in one local directory. Double-click the companion EXE for ordinary pairs. If the packer instructs you to use the ZIP, open it with Windows File Explorer and double-click the sole `Restore-xxxxxxxx.cmd` member. Keep Explorer open during discovery and leave the console open until the tool exits.
5. Select an empty directory and click **开始还原** (Restore). Keep backups. The app does not automatically run restored files.

**Only run trusted executables and scripts.** This beta is unsigned. SHA-256 cannot establish who sent a pair. Sharing both parts offers no password protection. For untrusted pairs, use **兼容还原** (Compatibility restore) in your own trusted copy of the main program to read both parts as data. Respect system warnings and organization policies. Windows 11 validation is pending.

[MIT](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
