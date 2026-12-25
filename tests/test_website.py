import re
import subprocess
from pathlib import Path

from palmpad.pairing import WEBSITE

ROOT = Path(__file__).parent.parent


def test_build_is_complete():
    subprocess.run(["sh", ROOT / "website/build.sh"], check=True)
    dist = ROOT / "dist"
    page = (dist / "index.html").read_text()
    site = re.search(r'rel="canonical" href="([^"]+)"', page)[1]
    assert WEBSITE == f"{site}app/"
    assert f'WEBSITE = "{WEBSITE}"' in (dist / "app/link.js").read_text()

    for link in re.findall(
        r'(?:href|src|content)="(/[^"#]*|' + re.escape(site) + r'[^"#]*)"', page
    ):
        path = dist / link.removeprefix(site).lstrip("/")
        assert (path / "index.html" if path.is_dir() else path).is_file(), link
    for anchor in re.findall(r'href="#([^"]+)"', page):
        assert f'id="{anchor}"' in page
    assert site in (dist / "sitemap.xml").read_text()
    assert 'VERSION = "development"' not in (dist / "app/sw.js").read_text()


def test_the_offline_copy_has_every_file():
    web = ROOT / "palmpad/web"
    listed = re.search(r"const FILES = \[(.*?)\];", (web / "sw.js").read_text(), re.S)[1]
    needed = {path.name for path in web.iterdir()} - {"index.html", "sw.js"} | {"./"}
    assert set(re.findall(r'"([^"]+)"', listed)) == needed


def test_install_commands_match_the_installers():
    page = (ROOT / "website/index.html").read_text()
    for script in ("install.sh", "install.ps1"):
        text = (ROOT / "website" / script).read_text()
        command = re.search(r"^#   (.*palmpad\.vercel\.app/install.*)$", text, re.M)[1]
        assert f"<code>{command}</code>" in page
