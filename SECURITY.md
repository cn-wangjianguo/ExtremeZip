# 安全说明 · Security policy

## 报告安全问题

发现可能导致越界写入、意外执行、覆盖文件或泄露数据的问题时，请先私下联系维护者。如果仓库的 **Security** 页面提供 **Report a vulnerability**，可使用该入口。若没有可用的私下联系方式，可在公开 Issue 中仅请求建立私下联系，保留技术细节。

请提供版本、Windows 版本、影响范围、触发条件和使用合成数据的最小复现步骤。请勿在公开 Issue 或 PR 中发布可利用细节、原始 ZIP、EXE、脚本、真实用户文件或未脱敏的日志。

## 使用前须知

- 仅运行可信来源的程序和 ZIP 内脚本。Beta 程序未签名。SHA-256 用于检查完整性，无法确认发送者身份。请保留系统安全防护。
- Windows 11 ARM64 实测中出现过脚本启动警告和访问被拒绝。遇到拦截时请停止启动，勿移除来源标记。若策略允许读取数据，可在可信主程序中使用[兼容还原](RELEASE_NOTES.md)，直接读取原始 ZIP 和专属 EXE。
- 大文件配对中的脚本会调用 Windows PowerShell，将随包还原工具写到本机临时目录并启动。界面需要确认才会还原。程序不会运行还原出的文件。异常退出后临时文件可能留在磁盘上。
- 两份配对原件合在一起可还原内容。敏感数据需要另行保护。对不明来源的文件，先联系发送者确认，切勿双击运行。
- 本机事件日志位于 `%LOCALAPPDATA%\ExtremeZip\events.log`，错误信息可能包含路径。对外分享前检查用户名、文件名和目录。

## Reporting a vulnerability

Privately report issues that could cause writes outside the destination, unintended execution, data loss or disclosure. Use **Security → Report a vulnerability** if the repository offers that option. If no private channel is available, open a public issue asking only for a private contact method. Keep technical details private.

Include the app and Windows versions, impact, triggering conditions and minimal steps using synthetic data. Keep exploit details, original ZIPs, executables, scripts, personal files and unredacted logs out of public issues and pull requests.

## Before you run a file

- Run programs and ZIP scripts only from trusted sources. The Beta binaries are unsigned. SHA-256 checks integrity and cannot authenticate the sender. Keep system protections enabled.
- Windows 11 ARM64 trials showed script warnings and access denials. Stop at warnings and keep download marks intact. If policy permits reading the data, use [Compatibility restore](RELEASE_NOTES.md) in your trusted app to read the original ZIP and companion EXE.
- For large pairs, the script calls Windows PowerShell to write and start the bundled restore tool in the local temporary directory. Restoration requires confirmation. ExtremeZip never runs restored files. An interrupted session may leave temporary files behind.
- Anyone with both files can recover the content. Protect sensitive data separately. If you are unsure of the source, contact the sender before opening anything.
- The local event log at `%LOCALAPPDATA%\ExtremeZip\events.log` may include file paths in error messages. Redact usernames, filenames and directories before sharing excerpts.
