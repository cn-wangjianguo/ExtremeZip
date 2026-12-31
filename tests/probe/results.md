# PE launch probe

Historical probe, December 2026
Windows 10.0.19045.6456, AMD64, Python 3.12.10<br>
MSVC 用于 x64 的 Microsoft (R) C/C++ 优化编译器 19.44.35222 版<br>
PE x64, 108032 bytes, SHA-256 d6e95f07d5fccaf81abe1c0f84f7c4ceb177c929da2a6f633cc6ace10838d817

NTFS sparse overlay. Only the file size changes. Success requires exit code 37.<br>
This measures local launch only. It does not test payload storage or recovery.

| Total PE bytes | Relative to boundary | CreateProcessW result |
| ---: | --- | --- |
| 108032 | stub | Exit 37 (OK) |
| 4296015872 | 4 GiB +1048576 B | CreateProcessW failed: Win32 193 |
| 4563402752 | 4 GiB +268435456 B | CreateProcessW failed: Win32 193 |
| 4293918720 | 4 GiB -1048576 B | Exit 37 (OK) |
| 4294967295 | 4 GiB -1 B | Exit 37 (OK) |
| 4294967296 | 4 GiB +0 B | CreateProcessW failed: Win32 193 |
| 4294967297 | 4 GiB +1 B | CreateProcessW failed: Win32 193 |
| 4295032832 | 4 GiB +65536 B | CreateProcessW failed: Win32 193 |
| 2148532224 | 2 GiB +1048576 B | Exit 37 (OK) |
| 2415919104 | 2 GiB +268435456 B | Exit 37 (OK) |
| 2146435072 | 2 GiB -1048576 B | Exit 37 (OK) |
| 2147483647 | 2 GiB -1 B | Exit 37 (OK) |
| 2147483648 | 2 GiB +0 B | Exit 37 (OK) |
| 2147483649 | 2 GiB +1 B | Exit 37 (OK) |
| 2147549184 | 2 GiB +65536 B | Exit 37 (OK) |
