# ExtremeZip · 极限无损压缩

[![v1.9.0 Beta](docs/images/release.svg)](RELEASE_NOTES.md) ![Windows x64](docs/images/platform.svg) [![MIT](docs/images/license.svg)](LICENSE)

[简体中文](README.md) · [14-second demo](docs/images/demo.mp4) · [Test results](TEST_RESULTS.md) · [Build and release](docs/RELEASING.md)

How does an entire folder fit into a ZIP smaller than 1 KiB? Look at the size of the EXE next to it.

ExtremeZip turns that joke into a working lossless file packer. A successful pack produces exactly two files. **Keep and send both.**

| File | Contents |
| --- | --- |
| `资料.zip` | A standard ZIP of at most 1,000 bytes with pairing and integrity data. Large packages also include a launcher script. |
| `专属解压器.exe` | A standalone graphical restore tool, the file data and any additional directory metadata. |

ExtremeZip tries Zstandard compression per file and keeps the compressed data when it saves space. **Total size = ZIP size + companion EXE size.** Small files and already compressed media can grow. A conventional ZIP utility can inspect the tiny ZIP, but recovering your files requires both parts.

![The pack window shows the original size, ZIP size, EXE size and total output](docs/images/pack.png)

## Download and pack

Look for `v1.9.0-beta` under **Releases**. Download `ExtremeZip-v1.9.0-beta-windows-x64.zip` to run the app or `ExtremeZip-v1.9.0-beta-source.zip` for the source. Use PowerShell's `Get-FileHash` to compare the download's SHA-256 with the matching entry in `SHA256SUMS.txt`.

1. Extract the Windows release archive and open `ExtremeZip.exe`. No separate runtime installation is required.
2. Drop one or more files or folders into the window. Choose an existing output directory. Leave compression on **智能 · 按文件** (smart, per file) and threads on **自动** (automatic) for the first run.
3. Select **开始压缩** (Pack). Send both output files with their original names. Do not edit or repack the generated ZIP.

## Restore a pair

> **Only run executables and scripts from a source you trust.** The programs are unsigned. Pairing and SHA-256 help detect corruption but cannot authenticate the sender. Respect Windows security warnings and local policies. Sending both parts together provides no password protection.

Place the two files in the same local folder. Recipients do not need to install the main app. Follow the instructions shown when packing finishes. The default route depends on the **estimated size of the companion EXE after compression**. Even an input larger than 4 GiB can qualify for direct launch.

| Default output | How to open it |
| --- | --- |
| Companion EXE below 4 GiB | Double-click `专属解压器.exe`. It looks for the matching ZIP in the same folder. |
| Companion EXE at least 4 GiB | Open the ZIP in **Windows File Explorer**. Keep that window open and double-click `Restore-xxxxxxxx.cmd` inside it. If prompted, select the original ZIP you received. |

The script uses Windows PowerShell to verify and start a temporary copy of the restore tool. Leave its command window open until the tool exits. If you already have a trusted copy of `ExtremeZip.exe`, **兼容还原** (Compatibility restore) reads both parts as data.

Choose an existing empty folder under **还原到** (Destination), then select **开始还原** (Restore). The tool verifies the entire EXE and reads back each restored file to check its SHA-256. It stops on name conflicts and never opens the recovered files. Try the Beta on copies and keep your originals.

![The restore window shows the companion EXE, matching ZIP, destination and SHA-256 result](docs/images/restore.png)

## Support and build

The app targets Windows 10 and 11 x64. The UI is in Simplified Chinese. Windows 11, files marked as downloaded and restricted environments still need testing. See the [test scope and limitations](TEST_RESULTS.md) and the [detailed guide in Chinese](docs/GUIDE.zh-CN.md) for troubleshooting, large files, compression settings and command-line options.

Install Visual Studio 2022 with Desktop development with C++, the Windows SDK, CMake 3.21+ and x64 Python 3.10+. Run the following from the repository root in PowerShell. Desktop tests need an interactive Windows session.

```powershell
.\build.ps1 -Test
```

The application is built as `build\Release\ExtremeZip.exe`. The source tree includes the compression libraries.

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
