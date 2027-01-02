# ExtremeZip · 极限无损压缩

[![v1.9.1 Beta](docs/images/release.svg)](RELEASE_NOTES.md) ![Windows x64](docs/images/platform.svg) [![MIT](docs/images/license.svg)](LICENSE)

[简体中文](README.md) · [14-second demo of an earlier version](docs/images/demo.mp4) · [Test results](TEST_RESULTS.md) · [Build and release](docs/RELEASING.md)

How does an entire folder fit into a ZIP smaller than 1 KiB? Look at the size of the EXE next to it.

ExtremeZip turns that joke into a working lossless file packer. A successful pack produces exactly two files. **Keep and send both.**

**[v1.9.1 Beta pre-release](https://github.com/cn-wangjianguo/ExtremeZip/releases/tag/v1.9.1-beta)** · [Windows x64 portable app](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-windows-x64.zip) · [Source archive](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/ExtremeZip-v1.9.1-beta-source.zip) · [SHA-256 checksums](https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.1-beta/SHA256SUMS.txt)

> [!WARNING]
> **Windows 11 script limitation** — This software is unsigned. In [batch one](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53129677208) and [batch two](https://github.com/cn-wangjianguo/ExtremeZip/actions/runs/53130439074) of x64 tests on Windows 11 ARM64, all four scripts opened from browser-downloaded ZIPs stopped at a security prompt. The tests left the prompt unanswered. All four locally generated scripts without download marks reported “Access is denied.” Native Windows 11 x64 still needs testing.
>
> Stop if Windows warns or denies access. Keep protections enabled. If your policy permits reading the files, put both originals in one folder and drop the ZIP onto your own trusted `ExtremeZip.exe` icon. Check the pair, choose an empty folder and select **开始还原** (Restore). **兼容还原** (Compatibility restore) reads both parts without running the received EXE or script. Senders can select **无脚本** (No script). If the companion EXE reaches 4 GiB and scripts are unavailable, the recipient needs the trusted main app.

| File | Contents |
| --- | --- |
| `资料.zip` | A standard ZIP of at most 1,000 bytes with pairing and integrity data. The default mode can add a launcher script for large packages. |
| `专属解压器.exe` | A standalone graphical restore tool, the file data and any additional directory metadata. |

ExtremeZip tries Zstandard compression per file and keeps the compressed data when it saves space. **Total size = ZIP size + companion EXE size.** Small files and already compressed media can grow. A conventional ZIP utility can inspect the tiny ZIP, but recovering your files requires both parts.

![An earlier pack window shows the original size, ZIP size, EXE size and total output](docs/images/pack.png)

## Get the app and pack files

Download the portable app and `SHA256SUMS.txt` above. In the download folder, run this PowerShell command and compare the result with the line for the same filename in the checksum file. Stop if the hashes differ. The screenshots and video show an earlier version.

```powershell
Get-FileHash -Algorithm SHA256 .\ExtremeZip-v1.9.1-beta-windows-x64.zip
```

1. Extract the Windows release archive and open `ExtremeZip.exe`. No separate runtime installation is required.
2. Drop one or more files or folders into the window. Choose an existing output directory. Leave compression on **智能 · 按文件** (smart, per file) and threads on **自动** (automatic) for the first run.
3. If the recipient cannot run scripts, confirm they have a trusted copy of the app and select **无脚本** (No script). This keeps the same compression settings at every size and puts only pairing data in the ZIP.
4. Select **开始压缩** (Pack). Send both output files with their original names and tell the recipient which mode you used. Do not edit or repack the ZIP.

## Restore a pair

> **Only run executables and scripts from a source you trust.** The programs are unsigned. Pairing and SHA-256 help detect corruption but cannot authenticate the sender. Respect Windows security warnings and local policies. Sending both parts together provides no password protection.

Place both original files in the same local folder. Follow the sender's packing instructions. The default route depends on the **estimated size of the companion EXE after compression**. Even an input larger than 4 GiB can qualify for direct launch.

| Output | How to open it |
| --- | --- |
| No script, any size | Use **兼容还原** (Compatibility restore) in a trusted copy of ExtremeZip. This is required for a script-free companion at or above 4 GiB. |
| Default, companion EXE below 4 GiB | Double-click `专属解压器.exe`. It looks for the matching ZIP in the same folder. |
| Default, ZIP includes a script | If you trust the sender and local policy permits, open the ZIP in **Windows File Explorer**. Keep that window open and double-click `Restore-xxxxxxxx.cmd` inside it. If prompted, select the original ZIP. |

The script uses Windows PowerShell to verify and start a temporary copy of the restore tool. Leave the command window open until the tool exits. Stop if you see a security warning or “Access is denied.” Keep Windows protections enabled. If permitted, **兼容还原** reads both parts as data without running the received EXE or script.

Choose both files in the trusted app, drop them together onto the `ExtremeZip.exe` icon, or use **Open with** on the ZIP and select that app. For a ZIP alone, the app matches pairing IDs against `专属解压器*.exe` in its folder. Choose the EXE manually if there is no unique match.

Choose an existing empty folder under **还原到** (Destination), then select **开始还原** (Restore). The tool verifies the entire EXE and reads back each restored file to check its SHA-256. It stops on name conflicts and never opens the recovered files. If either part carries an Internet or Restricted Sites mark, the new reader preserves the stricter zone on each restored file. Use an NTFS destination that supports the mark.

![An earlier restore window shows the companion EXE, matching ZIP, destination and SHA-256 result](docs/images/restore.png)

## Support and build

The app targets Windows 10 and 11 x64. The UI is in Simplified Chinese. Native Windows 11 x64 still needs separate validation from x64 emulation on Windows 11 ARM64. See the [test scope and limitations](TEST_RESULTS.md) and the [detailed guide in Chinese](docs/GUIDE.zh-CN.md) for troubleshooting, large files, compression settings and command-line options.

Install Visual Studio 2022 with Desktop development with C++, the Windows SDK, CMake 3.21+ and x64 Python 3.10+. Run the following from the repository root in PowerShell. Desktop tests need an interactive Windows session.

```powershell
.\build.ps1 -Test
```

The application is built as `build\Release\ExtremeZip.exe`. The source tree includes the compression libraries.

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
