# 版本记录 · Changelog

## [v1.9.1 Beta](https://github.com/cn-wangjianguo/ExtremeZip/releases/tag/v1.9.1-beta) · 预发布版 / Pre-release

- 新增“无脚本”和 `--pack-no-script`，保留原有压缩策略、两个输出文件及 1,000 字节的 ZIP 上限。默认打包策略不变。
- 可信主程序可通过“打开方式”接收 ZIP，或从程序图标接收两份原件。自动匹配后仍需手动确认还原。
- 新版还原工具保留配对中较严格的互联网或受限区域标记。兼容资源管理器写入的单个结尾空字符，拒绝异常标记。
- Windows 11 ARM64 上仍观察到脚本安全警告和访问被拒绝。遇到拦截请停止启动。在允许读取数据的环境中，可用可信主程序打开原 ZIP 进行[兼容还原](RELEASE_NOTES.md)。

- **No script** and `--pack-no-script` retain compression settings, two output files and the 1,000-byte ZIP limit. The default mode is unchanged.
- Use **Open with** on the ZIP or drop both files onto the trusted app icon. Matching a pair still requires a separate confirmation to restore.
- The updated reader preserves the stricter Internet or Restricted Sites mark. It accepts one trailing NUL from Explorer and rejects malformed marks.
- Windows 11 ARM64 trials still showed script security prompts and access denials. Stop at warnings. Where policy permits reading the data, use a trusted copy of the main app to open the ZIP for [Compatibility restore](RELEASE_NOTES.md).

## v1.9.0 Beta (`v1.9.0-beta`)

### 首次公开测试版

- Windows x64 中文桌面程序支持拖入文件和目录、按文件选择压缩策略、手动压缩等级和多线程。
- 每次生成一份至多 1,000 字节的 ZIP 和一份专属 EXE。界面同时展示表观压缩率和两份文件的实际合计大小。
- 对预计达到 4 GiB 的 EXE，默认提供 ZIP 内脚本入口，保留有收益的压缩结果。脚本打开原始 EXE 失败时会等待 1 秒，再尝试一次。
- 还原工具在后台核对配对信息，允许取消和重新核对。用户确认后校验整包，还原并逐文件回读验证 SHA-256。

**已知限制**　Windows 11 仍需实机验证。启动时间受资源管理器、系统策略和机器负载影响。请参阅[测试记录](TEST_RESULTS.md)和[安全说明](SECURITY.md)。

### First public beta

- The Chinese-language Windows x64 desktop app accepts dropped files and folders, chooses compression settings per file, and supports manual levels and multiple threads.
- Each operation creates a ZIP of up to 1,000 bytes and a dedicated EXE. The UI shows the apparent ZIP ratio and the actual combined size.
- When the projected EXE reaches 4 GiB, the default workflow uses a script inside the ZIP and retains beneficial compression. If the script cannot open the original EXE, it waits one second and tries once more.
- The restore tool checks the pair in the background and supports cancellation and rechecking. After confirmation, it verifies the package, restores the files and reads each one back to check SHA-256.

**Known limits**　Windows 11 still needs testing on a physical machine. Explorer, system policies and load can affect startup time. See the [test results](TEST_RESULTS.md) and [security policy](SECURITY.md).
