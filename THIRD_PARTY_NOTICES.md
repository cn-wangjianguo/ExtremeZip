# 第三方组件 · Third-party notices

ExtremeZip 的原创部分采用 [MIT 许可证](LICENSE)。下列编解码库按各自的许可证分发，原作者、版权声明、使用条件和免责声明见随附的完整原文。

The original ExtremeZip code uses the [MIT License](LICENSE). The statically linked libraries below retain their own terms. The full notices, conditions and disclaimers are included in both distributions.

| 组件 / Library | 版权 / Copyright | 许可证 / License | 上游 / Upstream |
| --- | --- | --- | --- |
| Zstandard 1.5.7 | Meta Platforms, Inc. and affiliates | [BSD 3-Clause](third_party/zstd/LICENSE) | [facebook/zstd](https://github.com/facebook/zstd/releases/tag/v1.5.7) |
| zlib 1.4 | Jean-loup Gailly and Mark Adler | [zlib](third_party/zlib/LICENSE) | [zlib.net](https://zlib.net/) |

源码包保留选用的上游源码、头文件及许可证。子目录的 CMake 配置和说明由本项目提供。主程序和独立读取器的 Windows 资源中也包含三份许可证文本。

The source distribution includes the selected upstream sources and headers. ExtremeZip supplies the CMake build files and notes in each library directory. Both Windows executables embed the three license texts as resources.
