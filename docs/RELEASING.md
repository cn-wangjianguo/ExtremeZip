# 构建与发布 · Build and release

## 本地构建

在 Git 仓库根目录运行。编译依赖见[中文首页](../README.md)。Python 3.10+ x64、Git、Windows 自带 tar 和可交互桌面用于完整测试。若使用源码 ZIP，可直接执行构建与测试。打发布包还需要 Git 检出目录。

```powershell
.\build.ps1 -Test
python -X utf8 -B .\tests\example.py
python -X utf8 -B .\tests\demo15.py
```

默认示例使用合成 CSV，在临时目录生成、还原并检查新配对。要导出验证后的配对，追加 `--create`，分别写入 `out/direct-demo`、`out/script-demo`。也可以用 `--create <新目录>` 指定位置。脚本入口测试会通过资源管理器打开刚生成的 ZIP 成员。仅测试可信构建，遵守系统安全策略。

## v1.9.1 Beta 发布检查表

1. 确认版本资源、说明、测试范围、依赖声明和发布说明一致。检查截图、录屏、Git 作者和提交历史中的个人信息。私有配置、原始日志和测试用配对均不得包含在提交中。
2. 运行 8 组命令行和 5 组桌面回归。分别验证默认小包、脚本配对和显式“无脚本”配对均只有两份文件，标准 ZIP 不超过 1,000 字节。在可信主程序中测试“打开方式”、双文件拖入、同目录多副本手选和 SHA-256 回读。核实来源标记保留及写入失败时停止。超大文件与高负载测试使用[手册中的命令](GUIDE.zh-CN.md)。勿在数据不足时把本地通过写成已验证所有系统。
3. 审阅并提交源码后，运行以下打包命令。默认读取 `build/Release`，可用 `--build-dir` 指定其他构建目录。输出到 `dist/`，同版本的两个 ZIP 和清单会被替换。打包脚本检查 Git 跟踪清单、常见私密信息、文档链接、架构、版本、嵌入读取器、许可证、ZIP 目录、CRC 和文件摘要。自动检测仅为辅助，请同时人工检查。
4. 在新的目录解开两个 ZIP，复查 Windows 程序还原和源码构建。运行 `Get-FileHash -Algorithm SHA256 .\dist\*.zip`，逐个对照同一次生成的 `SHA256SUMS.txt`。不同编译批次的二进制摘要可能不同。
5. 确认远端所有者和仓库可见性，审阅准备公开的提交和标签。按下节逐项复核远端工作流、原生 Windows 11 x64 测试范围和已知限制。发布新版本须单独确认，不要改写 `v1.9.0-beta` 标签或附件。在 GitHub 选择 **Pre-release**，标签 `v1.9.1-beta`，标题 `ExtremeZip v1.9.1 Beta`，正文见[发布说明](../RELEASE_NOTES.md)。从同一次打包上传两个命名 ZIP 和一份摘要清单。仅在复核后对外发布。

```powershell
python -X utf8 -B .\tools\release.py --check
python -X utf8 -B .\tools\release.py
Get-FileHash -Algorithm SHA256 .\dist\*.zip
```

## CI 与发布边界

[Windows 工作流](../.github/workflows/windows.yml) 在 push、pull request 和手动触发时构建 x64 Release，运行 8 组带 `cli` 标签的测试。工作流只申请仓库内容读取权限，不保留检出凭据，依赖固定到完整的提交 SHA。产物只用于下载审阅，工作流不发布 Release、不推送标签。5 组桌面测试以及交互式 Explorer、压力和多 GiB 验证在本地单独执行。依赖更新时复查来源和提交，见 [GitHub Actions 安全指南](https://docs.github.com/en/actions/reference/security/secure-use)。

### Windows 11 下载验证

- 区分[客户端回归](../.github/workflows/windows-client.yml)、[旧版下载对照](../.github/workflows/attachment-observations.yml)和[浏览器接收配对](../.github/workflows/receive-pairs.yml)。这些工作流的自动触发范围是测试分支的指定变更。接收作业另用 `actions: read` 权限读取临时产物。仅使用合成数据，配对与对照主程序产物保留 1 天。`data` 使用可信构建读取浏览器下载的配对，`combined` 使用同一客户端分别通过浏览器下载主程序和配对。
- 记录提交、操作系统、架构、下载方式与轮次。分别复核真实下载的专属 EXE、ZIP 脚本、可信主程序兼容还原。检查警告、启动、配对、还原内容及 `ZoneId` 各阶段。脚本遇到系统警告或拒绝访问时停止，不能把观察任务成功等同于还原成功。勿移除标记或禁用防护。
- v1.9.1 Beta 在 Windows 11 ARM64 的 x64 仿真中出现过下载脚本触发安全警告、无标记对照拒绝访问。原生 Windows 11 x64 需要单独验证。公开结果前移除个人路径、临时下载地址和认证信息。

## English release checklist

- Use a clean Git checkout on Windows x64. Follow the [setup guide](../README.en.md) and run the build and local tests above. A downloaded source ZIP also builds without Git. Git is required to select tracked files for packaging.
- The two demo commands use disposable synthetic data. Add `--create` to export verified pairs under `out/`, or `--create <new-directory>` to choose a new destination. The script demo invokes a newly generated member in Explorer.
- Check the version, license texts, screenshots, recordings, author metadata and test claims. Run the source audit and packaging commands after committing reviewed changes. The default input is `build/Release`. Use `--build-dir` to change it. Packaging replaces the matching archives and checksum list under `dist/`.
- Verify checksums, extract and smoke-test the app, then rebuild from the source ZIP. The exact binaries may differ across independent builds.
- CI runs eight CLI suites and prepares downloadable artifacts with read-only repository permissions. The five desktop suites, Explorer, stress and large-file tests require separate local validation. Check that default, scripted and explicit no-script pairs have exactly two files and a valid ZIP of at most 1,000 bytes. Test **Open with**, dropping both parts on the trusted app icon, duplicate matches, readback hashes and preservation of the stricter `ZoneId`.
- Review each Windows 11 browser trial separately. Record the commit, OS, architecture, download method, launch, restore, hash and zone outcomes. The receive job needs `actions: read`. Retain synthetic pair and control app artifacts for one day. The `data` job uses a trusted control app. The `combined` job downloads both the app and the pair through the browser.
- On Windows 11 ARM64 under x64 emulation, v1.9.1 Beta showed a warning for the downloaded script and an access denial for the unmarked control. Stop at security prompts or blocks. Leave protections enabled. A successful observation job alone does not prove restore succeeded. Validate native Windows 11 x64 separately and redact identifying information before sharing results.
- Confirm the repository owner, visibility and tag. Select **Pre-release**, use the [release notes](../RELEASE_NOTES.md), and attach both named ZIPs plus `SHA256SUMS.txt` from the same packaging run. Publication is manual. Confirm authorization for `v1.9.1-beta` and leave earlier tags and assets intact.
