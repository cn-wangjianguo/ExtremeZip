# 构建与发布 · Build and release

## 本地构建

在 Git 仓库根目录运行。编译依赖见[中文首页](../README.md)。Python 3.10+ x64、Git、Windows 自带 tar 和可交互桌面用于完整测试。若使用源码 ZIP，可直接执行构建与测试。打发布包还需要 Git 检出目录。

```powershell
.\build.ps1 -Test
python -X utf8 -B .\tests\example.py
python -X utf8 -B .\tests\demo15.py
```

默认示例使用合成 CSV，在临时目录生成、还原并检查新配对。要导出验证后的配对，追加 `--create`，分别写入 `out/direct-demo`、`out/script-demo`。也可以用 `--create <新目录>` 指定位置。脚本入口测试会通过资源管理器打开刚生成的 ZIP 成员。仅测试可信构建，遵守系统安全策略。

## 首发检查表

1. 确认版本资源、说明、测试范围、依赖声明和发布说明一致。检查截图、录屏、Git 作者和提交历史中的个人信息。私有配置、原始日志和测试用配对均不得包含在提交中。
2. 运行普通回归。超大文件与高负载测试使用[手册中的命令](GUIDE.zh-CN.md)。勿在数据不足时把本地通过写成已验证所有系统。
3. 审阅并提交源码后，运行以下打包命令。默认读取 `build/Release`，可用 `--build-dir` 指定其他构建目录。输出到 `dist/`，同版本的两个 ZIP 和清单会被替换。打包脚本检查 Git 跟踪清单、常见私密信息、文档链接、架构、版本、嵌入读取器、许可证、ZIP 目录、CRC 和文件摘要。自动检测仅为辅助，请同时人工检查。
4. 在新的目录解开两个 ZIP，复查 Windows 程序还原和源码构建。运行 `Get-FileHash -Algorithm SHA256 .\dist\*.zip`，逐个对照同一次生成的 `SHA256SUMS.txt`。不同编译批次的二进制摘要可能不同。
5. 确认远端所有者和仓库可见性，审阅准备公开的提交和标签。检查远端工作流结果。在 GitHub 选择 **Pre-release**，标签 `v1.9.0-beta`，标题 `ExtremeZip v1.9.0 Beta`，正文见[发布说明](../RELEASE_NOTES.md)。从同一次打包上传两个命名 ZIP 和一份摘要清单。仅在复核后对外发布。

```powershell
python -X utf8 -B .\tools\release.py --check
python -X utf8 -B .\tools\release.py
Get-FileHash -Algorithm SHA256 .\dist\*.zip
```

## CI 与发布边界

[Windows 工作流](../.github/workflows/windows.yml) 在 push、pull request 和手动触发时构建 x64 Release，运行 6 组带 `cli` 标签的测试。工作流只申请仓库内容读取权限，不保留检出凭据，依赖固定到完整的提交 SHA。产物只用于下载审阅，工作流不发布 Release、不推送标签。4 组桌面测试以及交互式 Explorer、压力和多 GiB 验证在本地单独执行。依赖更新时复查来源和提交，见 [GitHub Actions 安全指南](https://docs.github.com/en/actions/reference/security/secure-use)。

## English release checklist

- Use a clean Git checkout on Windows x64. Follow the [setup guide](../README.en.md) and run the build and local tests above. A downloaded source ZIP also builds without Git. Git is required to select tracked files for packaging.
- The two demo commands use disposable synthetic data. Add `--create` to export verified pairs under `out/`, or `--create <new-directory>` to choose a new destination. The script demo invokes a newly generated member in Explorer.
- Check the version, license texts, screenshots, recordings, author metadata and test claims. Run the source audit and packaging commands after committing reviewed changes. The default input is `build/Release`. Use `--build-dir` to change it. Packaging replaces the matching archives and checksum list under `dist/`.
- Verify checksums, extract and smoke-test the app, then rebuild from the source ZIP. The exact binaries may differ across independent builds.
- CI runs six CLI suites and prepares downloadable artifacts with read-only repository permissions. The four desktop suites, Explorer, stress and large-file tests require separate local validation. Check the hosted workflow before publishing.
- Confirm the repository owner, visibility and tag. Select **Pre-release**, use the [release notes](../RELEASE_NOTES.md), and attach both named ZIPs plus `SHA256SUMS.txt` from the same packaging run. Publication is manual.
