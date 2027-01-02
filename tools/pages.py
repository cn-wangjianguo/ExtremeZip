"""Validate the two public pages and stage only their assets in build/pages/."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
import tempfile
from xml.etree import ElementTree

from release import ROOT, SITE_DOCUMENTS, check_public_file, require, site_file


BASE = "https://cn-wangjianguo.github.io/ExtremeZip/"
PAGES = {"index.html": BASE, "en/index.html": BASE + "en/"}
MEDIA = ("demo.mp4", "pack.png", "restore.png")
# Public IndexNow ownership proof. Its keyLocation is inside the project prefix.
INDEXNOW = "e748a4a5c5c2ef8ec415c7fe43608b86"


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = []
        self.languages = {}

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        a = dict(attrs)
        if a.get("rel") == "canonical":
            self.canonical.append(a.get("href"))
        if a.get("rel") == "alternate" and a.get("hreflang"):
            lang = a["hreflang"].lower()
            require(lang not in self.languages, f"Repeated hreflang: {lang}")
            self.languages[lang] = a.get("href")


def validate(files: dict[str, bytes]) -> None:
    for name, url in PAGES.items():
        links = PageLinks()
        links.feed(files[name].decode("utf-8-sig"))
        links.close()
        require(links.canonical == [url], f"Wrong canonical URL in {name}")
        require(links.languages.get("x-default") == BASE
                and links.languages.get("en") == PAGES["en/index.html"]
                and any(links.languages.get(lang) == BASE for lang in ("zh", "zh-cn", "zh-hans")),
                f"Missing or incorrect language links in {name}")
    sitemap = ElementTree.fromstring(files["sitemap.xml"])
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    urls = [item.text for item in sitemap.findall(f"{ns}url/{ns}loc")]
    require(sitemap.tag == ns + "urlset" and len(urls) == len(PAGES)
            and set(urls) == set(PAGES.values()), "Sitemap must contain exactly the two canonical URLs")


def collect() -> dict[str, bytes]:
    site = ROOT / "docs/site"
    sources = {name: site / name for name in SITE_DOCUMENTS}
    for asset in (site / "assets").iterdir():
        require(site_file(PurePosixPath(asset.relative_to(ROOT))), f"Unknown website asset: {asset.name}")
        sources["assets/" + asset.name] = asset
    for name in MEDIA:
        require("assets/" + name not in sources, f"Duplicate website media: {name}")
        sources["assets/" + name] = ROOT / "docs/images" / name

    files = {}
    for name, source in sources.items():
        require(source.is_file() and source.resolve() == source and not source.is_symlink(),
                f"Missing or unsafe input: {name}")
        files[name] = source.read_bytes()
        check_public_file(name, files[name])
    files[INDEXNOW + ".txt"] = INDEXNOW.encode("ascii")
    validate(files)
    return files


def stage(output: Path, files: dict[str, bytes]) -> None:
    # Reject links and stale files rather than publishing or deleting unrelated content.
    require(not output.is_symlink() and output.resolve() == output, "Unsafe Pages directory")
    output.mkdir(parents=True, exist_ok=True)
    for existing in output.rglob("*"):
        name = existing.relative_to(output).as_posix()
        require(not existing.is_symlink() and existing.resolve() == existing
                and ((existing.is_dir() and name in {"assets", "en"})
                     or (existing.is_file() and name in files)),
                f"Unexpected existing path in build/pages: {name}")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        for name, data in files.items():
            dest = output / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            pending = Path(tmp) / "asset"
            pending.write_bytes(data)
            pending.replace(dest)


if __name__ == "__main__":
    files = collect()
    stage(ROOT / "build/pages", files)
    print(f"Verified canonical URLs, hreflang and sitemap. Staged {len(files)} files in build/pages.")
