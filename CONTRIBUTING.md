# 参与开发 · Contributing

欢迎用中文或英文提交问题和改动。安全问题请先读[安全说明](SECURITY.md)。<br>
Issues and changes are welcome in Chinese or English. For security concerns, read the [security policy](SECURITY.md) first.

## 本地验证 · Local checks

在 Windows x64 上准备 Visual Studio 2022 的 C++ 桌面开发工具、Windows SDK、CMake 3.21+ 和 Python 3.10+ x64。在项目根目录用 PowerShell 运行以下命令。桌面测试需要可交互的 Windows 会话。

On Windows x64, install Visual Studio 2022 with Desktop development with C++, the Windows SDK, CMake 3.21+ and x64 Python 3.10+. Run this command from the project root in PowerShell. Use an interactive Windows session for desktop tests.

```powershell
.\build.ps1 -Test
```

| 改动范围 · Area | 附加验证 · Additional checks |
| --- | --- |
| ZIP、配对、还原 · ZIP, pairing, restore | 用合成数据验证往返、错配和损坏。检查文件名与 SHA-256。<br>Test round trips, mismatches and corruption with synthetic data. Compare names and SHA-256 hashes. |
| 启动流程 · Startup | `.\build.ps1 -Stress` 会操作资源管理器并增加 CPU 和磁盘负载。<br>This exercises Explorer under CPU and disk load. |
| 大文件 · Large files | `.\build.ps1 -Large` 会实际写入多 GiB 测试数据。临时卷至少预留 16 GiB。<br>This writes multi-GiB test data. Leave at least 16 GiB free on the temporary volume. |

## 提交改动 · Pull requests

- 一个请求集中解决一个问题。附上复现步骤、跑过的命令和结果，说明哪些场景尚未验证。<br>
  Keep each change focused. Include reproduction steps, commands, results and any gaps in testing.
- 相关测试放在 [tests](tests/)。保留两个交付文件、ZIP 至多 1,000 字节、确认后才还原和禁止覆盖已有目标等约束。<br>
  Add relevant tests under [tests](tests/). Preserve the two-file output, 1,000-byte ZIP cap, explicit restore confirmation and protection against overwriting existing files.
- 提交前移除程序产物、生成的配对、私人数据和本机路径。更新依赖时保留原许可与来源说明。<br>
  Exclude build outputs, generated pairs, personal data and local paths. Preserve licensing and provenance when updating dependencies.

项目自有代码采用 [MIT 许可证](LICENSE)。第三方代码见[第三方声明](THIRD_PARTY_NOTICES.md)。<br>
Original project code uses the [MIT License](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for dependencies.
