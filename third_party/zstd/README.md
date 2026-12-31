# Zstandard 1.5.7

本目录的 C 源码、头文件和 [BSD 许可证](LICENSE) 来自 [Zstandard 1.5.7 官方发布页](https://github.com/facebook/zstd/releases/tag/v1.5.7)。

使用[官方发布的源码归档](https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz)及其[配套 SHA-256 文件](https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz.sha256)核对后提取。原始归档的 SHA-256 为 `eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3`。

保留了原版的 `lib/zstd.h`、`lib/zstd_errors.h` 以及 `lib/common`、`lib/compress`、`lib/decompress` 中所需的 C 源码及头文件。v1.6 启用 `ZSTD_MULTITHREAD`，加入 `pool`、`threading` 和 `zstdmt_compress` 的源文件和头文件。汇编、旧格式兼容模块、字典训练工具和命令行程序均未纳入。选取的上游文件按原始字节保存。本目录的 CMake 构建脚本和说明由本项目提供。

父工程启用 C 语言并链接静态目标 `ez_zstd` 即可使用 `<zstd.h>`。MSVC 发布构建静态链接运行库，编译时不需要联网，运行时不依赖 zstd.dll。
