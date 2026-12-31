# zlib 1.4

本目录采用 [zlib 官方网站](https://zlib.net/)发布的 [zlib 1.4 源码归档](https://zlib.net/zlib-1.4.tar.gz)。下载后核对了官方公布的 SHA-256，结果为 `02dd159783677a749c04adbdd02b55b8a2bcc7e054f51b76b549199a916ad584`。

所选上游 C 文件、头文件、`zconf.h` 及 [LICENSE](LICENSE) 均按原始字节保留。作者为 Jean-loup Gailly 和 Mark Adler。本项目另写了当前的 CMake 构建文件和本说明。

父工程启用 C 语言，添加此子目录并链接静态目标 `ez_zlib`。使用 `<zlib.h>` 提供的流式 DEFLATE、INFLATE 和 CRC-32 接口。ZIP 的压缩方法 8 使用原始 DEFLATE 流，初始化时窗口参数为 `-MAX_WBITS`。构建无需联网，MSVC Release 使用静态运行库。

此子集未编译 gzip 文件接口、minizip、命令行工具和测试程序。`gzguts.h` 是 `zutil.c` 所需的内部头文件。
