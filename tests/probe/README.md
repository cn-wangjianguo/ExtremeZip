# x64 EXE 体积与启动边界

在这台 Windows 10 家庭中文版 x64（10.0.19045.6456）上，文件总长为 4,294,967,295 字节时能启动，多加 1 字节即失败。2 GiB 附近的 7 个样本全部正常退出。4 GiB 及以上的 5 个样本全部报告 Win32 错误 193，即 [ERROR_BAD_EXE_FORMAT](https://learn.microsoft.com/zh-cn/windows/win32/debug/system-error-codes--0-499-)。逐项数据、编译器版本和程序摘要见[实测记录](results.md)。

## 测试范围

程序用 MSVC x64 和静态 CRT 编译，唯一功能为返回 37。脚本将同一个程序写到 NTFS 稀疏文件中，扩展尾部到指定总长度，保持程序头和节表不变。随后通过 Python 调用 Windows 的 CreateProcessW，仅在进程成功创建且退出码为 37 时记录成功。测试不使用用户文件。

本实验考察带大块尾部数据的程序能否启动。判断时应使用 **EXE 总字节数**，包含程序、实际数据以及附加的索引或尾标。测试未覆盖 Windows 11，也未在此处测试文件还原、数字签名或资源管理器双击。微软[关于 SignTool 的说明](https://learn.microsoft.com/en-us/windows/msix/package/signing-known-issues)另列出了大型 PE 的签名限制。启动结论仅根据本机实测得出。

## 复现步骤

使用 Visual Studio 的 x64 Native Tools Command Prompt、Python 3.9 或更高版本。在 NTFS 卷上进入项目目录，执行以下命令。

```bat
python tests\probe\probe.py > probe-local.md
```

请为临时文件预留至少 7 GiB。脚本创建时会核对稀疏属性与实际占用，但在启动测试期间，系统可能为稀疏区段分配磁盘空间。复现脚本逐项检查可用空间，删除本项临时文件后才测下一项。Windows 可能暂时锁定已退出的程序，此时脚本会等待并重试清理。脚本执行完成仅表示已收集数据，请对照表格查看每个样本的实际结果。
