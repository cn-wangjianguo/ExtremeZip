"""Check an ExtremeZip Git checkout and prepare unsigned, local release assets."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.9.1-beta"
PREFIX = "ExtremeZip-v" + VERSION
NOTICES = ["LICENSE", "THIRD_PARTY_NOTICES.md",
           "third_party/zlib/LICENSE", "third_party/zstd/LICENSE"]
BUNDLE = ["START-HERE.md", *NOTICES]
REQUIRED = [
    *BUNDLE, "README.md", "README.en.md", "TEST_RESULTS.md", "CHANGELOG.md",
    "SECURITY.md", "CONTRIBUTING.md", "RELEASE_NOTES.md", ".github/workflows/windows.yml",
    "docs/images/pack.png", "docs/images/restore.png", "CMakeLists.txt", "build.ps1",
    "embed.cmake", "src/app.rc", "src/app.manifest", "src/main.cpp", "tools/release.py",
]
BINARY = {".ico", ".png", ".mp4"}
SAFE_SUFFIX = BINARY | {".md", ".hpp", ".cpp", ".c", ".h", ".manifest", ".rc",
                        ".cmake", ".ps1", ".py", ".yml", ".yaml", ".svg"}
SAFE_NAMES = {"LICENSE", ".gitignore", ".gitattributes", "CMakeLists.txt", ".editorconfig"}
SITE_DOCUMENTS = ("index.html", "en/index.html", "404.html", "sitemap.xml")
SITE_ASSETS = {".css", ".js", ".png", ".svg"}
# Catch common leaks without printing the matching value into CI logs.
SENSITIVE = re.compile(
    rb"(?i)(?:[a-z]:[/\\]+(?:users|documents and settings|temp|workspaces)[/\\]+"
    rb"|/(?:Users|home)/[A-Za-z0-9_.-]+/|gh[pousr]_[A-Za-z0-9]{30,}"
    rb"|github_pat_[a-z0-9_]{60,}|-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"
    rb"|AKIA[A-Z0-9]{16})"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_public_file(name: str, data: bytes) -> None:
    require(data, f"Empty file: {name}")
    for raw in (data, data.replace(b"\x00", b"")):
        require(not SENSITIVE.search(raw), f"Possible private data in {name}")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def site_file(rel: PurePosixPath) -> bool:
    if rel.parts[:2] != ("docs", "site"):
        return False
    return (rel.relative_to("docs/site").as_posix() in SITE_DOCUMENTS
            or (rel.parent == PurePosixPath("docs/site/assets")
                and not rel.name.startswith(".") and rel.suffix in SITE_ASSETS))


def checkout() -> dict[str, Path]:
    root = Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve()
    require(root == ROOT, "Run from a standalone ExtremeZip Git checkout")
    names = git("ls-files", "--cached", "-z").decode("utf8").rstrip("\0").split("\0")
    require(len(set(n.casefold() for n in names)) == len(names), "Duplicate or conflicting paths")
    result = {}
    for name in sorted(names):
        file = ROOT / name
        rel = PurePosixPath(name)
        require(file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(ROOT)
                and file.stat().st_mode & stat.S_IFREG, f"Unsafe tracked file: {name}")
        require(rel.name in SAFE_NAMES or rel.suffix.lower() in SAFE_SUFFIX or site_file(rel),
                f"Review file type: {name}")
        require(not set(rel.parts) & {".git", ".vs", "build", "dist", "report", "work", "outputs"},
                f"Unexpected generated path: {name}")
        require(len(rel.parts) == 1 or rel.parts[0] in
                {"src", "tests", "third_party", "docs", "tools", ".github"}, f"Review path: {name}")
        data = file.read_bytes()
        check_public_file(name, data)
        if file.suffix not in BINARY and rel.parts[0] != "third_party":
            data.decode("utf-8-sig")
        if file.suffix == ".py":
            compile(data, name, "exec")
        result[name] = file
    for name in REQUIRED:
        require(name in result, f"Required file not tracked: {name}")
    for name, file in result.items():
        if file.suffix != ".md":
            continue
        for link in re.findall(r"\]\(([^)\s]+)\)", file.read_text(encoding="utf-8-sig")):
            if link.startswith(("https://", "http://", "#", "mailto:")):
                continue
            target = (file.parent / link.split("#")[0]).resolve()
            require(target.is_relative_to(ROOT), f"Non-local link in {name}: {link}")
            relative = target.relative_to(ROOT).as_posix()
            require(relative in result or any(k.startswith(relative + "/") for k in result),
                    f"Missing link target in {name}: {link}")
    require(f'"{VERSION}\\0"' in result["src/app.rc"].read_text(encoding="utf8"),
            "Product version mismatch")
    for name in ("README.md", "README.en.md", "RELEASE_NOTES.md"):
        require("v" + VERSION in result[name].read_text(encoding="utf8"), f"Tag missing in {name}")
    print(f"Checked {len(result)} tracked files, local links, syntax and common privacy markers")
    return result


def binary(path: Path) -> bytes:
    data = path.read_bytes()
    check_public_file(path.name, data)
    require(data[:2] == b"MZ", "Missing DOS signature")
    pe, = struct.unpack_from("<I", data, 60)
    require(data[pe:pe+6] == b"PE\0\0\x64\x86" and
            struct.unpack_from("<H", data, pe + 24)[0] == 0x20b and
            struct.unpack_from("<H", data, pe + 24 + 68)[0] == 2,
            f"Expected Windows x64 GUI: {path.name}")
    require(VERSION.encode("utf-16le") in data, f"Wrong product version: {path.name}")
    for notice in NOTICES:
        if notice.endswith("LICENSE"):
            require((ROOT / notice).read_bytes() in data, f"License missing in {path.name}: {notice}")
    return data


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def archive(dest: Path, directory: str, files: dict[str, Path]) -> None:
    # Fixed member timestamps, no NTFS owner fields, never walk the build tree.
    expected = {f"{directory}/{n}": file for n, file in sorted(files.items())}
    with zipfile.ZipFile(dest, "x") as z:
        for name, file in expected.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            z.writestr(info, file.read_bytes(), zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(dest) as z:
        require(z.namelist() == list(expected) and z.testzip() is None, "ZIP inventory or CRC mismatch")
        for name, file in expected.items():
            require(hashlib.sha256(z.read(name)).hexdigest() == digest(file),
                    f"Content mismatch: {name}")
    print(f"{dest.name} verified, {len(expected)} files, {dest.stat().st_size:,} bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Only audit tracked sources")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    tracked = checkout()
    if args.check:
        return
    require(not git("status", "--porcelain", "--untracked-files=no").strip(),
            "Commit tracked changes before packaging")
    release = args.build_dir.resolve() / "Release"
    app = release / "ExtremeZip.exe"
    require(binary(release / "Reader.exe") in binary(app), "Embedded reader differs from this build")
    out = args.out_dir.resolve()
    require(out != ROOT and all(not f.resolve().is_relative_to(out) for f in tracked.values()),
            "Use a dedicated output directory")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        tmp = Path(temp)
        src = tmp / (PREFIX + "-source.zip")
        win = tmp / (PREFIX + "-windows-x64.zip")
        sums = tmp / "SHA256SUMS.txt"
        archive(src, "ExtremeZip", tracked)
        archive(win, PREFIX, {"ExtremeZip.exe": app, **{n: tracked[n] for n in BUNDLE}})
        content = "".join(f"{digest(file)}  {file.name}\n" for file in (src, win))
        sums.write_bytes(content.encode("ascii"))
        for file in [src, win, sums]:
            file.replace(out / file.name)
        print(content, end="")


if __name__ == "__main__":
    main()
