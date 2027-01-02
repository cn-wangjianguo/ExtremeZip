# ExtremeZip v1.9.1 Beta · Windows x64

## 开始使用

> **Windows 11 用户请先看**　ARM64 客户端运行 x64 程序时，测试中下载的 ZIP 脚本停在安全警告，本地无标记脚本出现“访问被拒绝”。原生 Windows 11 x64 尚待验证。遇到拦截请停止。若允许读取数据，建议在已有的可信主程序中选择 **兼容还原** 并拖入原 ZIP。

1. 核对发布包和来源后解开，运行 `ExtremeZip.exe`。首次建议用测试文件。
2. 拖入文件或文件夹，选择已有输出目录。收件方限制脚本时，先确认对方已有可信主程序，再勾选 **无脚本**。点击“开始压缩”。
3. 把 ZIP 和专属 EXE 一起发送，说明所选模式，保留原名，勿重打 ZIP。ZIP 最多 1,000 字节，实际总大小还要加上 EXE。
4. 收件人把两份原件放在同一本地目录，按下表选择入口。选好已有空目录并点击“开始还原”。工具会核对 SHA-256，不会自动打开还原出的文件。

| 打包提示 | 如何打开 |
| --- | --- |
| 默认，专属 EXE 小于 4 GiB | 双击可信的专属 EXE |
| 默认，ZIP 内有脚本 | 仅在可信且系统允许时，用 Windows 文件资源管理器打开 ZIP，保持窗口打开，双击唯一的 `Restore-xxxxxxxx.cmd`。若提示选择文件，选原 ZIP。保留命令窗口至还原工具退出 |
| 无脚本 | 在自己的可信主程序中选择 **兼容还原**，手选两份原件。专属 EXE 达到 4 GiB 时必须使用主程序 |

也可以把两份原件一起拖到可信的 `ExtremeZip.exe` 图标，或右键 ZIP 用“打开方式”选择它。只打开 ZIP 时会按配对编号查找同目录的 `专属解压器*.exe`。找不到或有多个匹配时请手选。

**遇到安全警告或“访问被拒绝”请停止。** 不要关闭防护。若组织允许读取数据，可用上述兼容还原，无需运行收到的 EXE 或脚本。任一原件带互联网或受限区域标记时，新版工具会保留较严格的 `ZoneId`，请选择 NTFS 目录。程序未签名，哈希无法验证发送者。两份文件不提供密码保护。请保留备份。

## Quick start

> **Windows 11** — In x64 trials on ARM64, downloaded ZIP scripts stopped at a security warning and locally generated, unmarked scripts reported “Access is denied.” Native Windows 11 x64 still needs testing. Stop at warnings. If policy permits reading the data, open **兼容还原** (Compatibility restore) in your trusted main app and drop in the original ZIP.

1. Check the source and checksum, extract the package and open `ExtremeZip.exe`. The UI is in Simplified Chinese. Start with disposable files.
2. Drop files or folders and choose an existing output directory. If scripts are restricted, confirm the recipient already has a trusted main app and select **无脚本** (No script). Click **开始压缩** (Pack).
3. Send both originals together and tell the recipient which mode you chose. Keep their names and the ZIP intact. Add the ZIP (at most 1,000 bytes) and EXE sizes for the actual total.
4. Save both files in one local directory. Use the table below, select an existing empty folder and click **开始还原** (Restore). The reader checks SHA-256 and leaves restored files unopened.

| Mode | How to open |
| --- | --- |
| Default, companion below 4 GiB | Double-click the trusted companion EXE |
| Default, script in ZIP | If trusted and permitted, open the ZIP in Windows File Explorer, keep it open and double-click its sole `Restore-xxxxxxxx.cmd`. Select the original ZIP if prompted. Leave the console open until the reader exits |
| No script | Choose **兼容还原** (Compatibility restore) in your own trusted app and select both originals. The app is required for companions of 4 GiB or more in this mode |

You can also drop both originals onto your trusted `ExtremeZip.exe` icon, or select it via **Open with** on the ZIP. With only a ZIP, the app looks for a matching `专属解压器*.exe` by pair ID in the same directory. Choose manually if there is no unique match.

**Stop at security warnings or “Access is denied”.** Keep protections enabled. If policy allows reading the data, compatibility restore handles both parts without executing either. For Internet or Restricted Sites marks on either part, the new reader preserves the stricter `ZoneId`. Choose NTFS. This beta is unsigned. Hashes cannot authenticate senders. The pair offers no password protection. Keep backups.

[MIT](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
