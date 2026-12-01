# -*- coding: utf-8 -*-
"""Build the exe and publish a GitHub release for one platform milestone.

Usage:  python tools/release.py v1.1.0 "标题" "说明"
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "ERunnn/ncm-watch"


def sh(args, **kw):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, **kw)


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, timeout=30).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("no github token")


def api(url, method="GET", data=None, headers=None):
    h = {"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json",
         "User-Agent": "ncm-release"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    return urllib.request.urlopen(req, timeout=120)


def main() -> None:
    version, title, notes = sys.argv[1], sys.argv[2], sys.argv[3]
    tag = version

    print(f"== build {version} ==")
    # PyInstaller wants to delete the previous exe; move it aside instead so the
    # sandbox's trash policy does not block the build.
    old_exe = ROOT / "dist" / "ncm-watch.exe"
    if old_exe.exists():
        for i in range(20):
            candidate = ROOT / "dist" / f"ncm-watch.old{i}.exe"
            if candidate.exists():
                continue
            try:
                old_exe.rename(candidate)
            except OSError:
                pass
            break
    build = sh([sys.executable, "-m", "PyInstaller", "--noconfirm",
                "--onefile", "--noconsole", "--name", "ncm-watch",
                "--icon", "assets/ncm-watch.ico", "--paths", "vendor",
                "--add-data", "compat;compat",
                "--add-data", "assets/icon32.b64;assets",
                "--add-data", "assets/qr_wechat.png;assets",
                "--add-data", "assets/qr_alipay.png;assets",
                "--add-data", "vendor/music_unlock/assets;music_unlock/assets",
                "--add-binary", "lib/libsndfile_x64.dll;lib",
                "--exclude-module", "rich", "--exclude-module", "markdown_it",
                "--exclude-module", "mdurl", "--exclude-module", "pygments",
                "--exclude-module", "PIL", "ncm_watch.py"])
    if build.returncode != 0:
        print(build.stdout[-2000:], build.stderr[-2000:])
        raise SystemExit("build failed")
    shutil_copy = subprocess.run(["cmd", "/c", "copy", "/Y", "config.json", "dist\\config.json"],
                                  cwd=ROOT, capture_output=True, text=True)
    exe = ROOT / "dist" / "ncm-watch.exe"
    print(f"   exe: {exe.stat().st_size} bytes")

    print("== push ==")
    push = sh(["git", "push", "origin", "main"])
    print(push.stdout.strip() or push.stderr.strip())
    push_tag = sh(["git", "tag", "-f", tag, "-m", f"{version} {title}"])
    if push_tag.returncode != 0:
        raise SystemExit("tag failed")
    push_tag = sh(["git", "push", "origin", tag, "--force"])
    print(push_tag.stdout.strip() or push_tag.stderr.strip())

    print("== release ==")
    # replace an existing release with the same tag
    try:
        rel = json.load(api(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}"))
        api(f"https://api.github.com/repos/{REPO}/releases/{rel['id']}", "DELETE")
        print("   deleted existing release")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise

    payload = json.dumps({
        "tag_name": tag, "name": f"{version} · {title}",
        "body": notes, "draft": False, "prerelease": False,
    }).encode("utf-8")
    created = json.load(api(f"https://api.github.com/repos/{REPO}/releases", "POST", payload,
                            {"Content-Type": "application/json"}))
    print(f"   release: {created['html_url']}")

    # upload the exe
    cfg = ROOT / ".tmp-curl.cfg"
    cfg.write_text(
        f'header = "Authorization: Bearer {token()}"\n'
        'header = "Accept: application/vnd.github+json"\n'
        'header = "Content-Type: application/octet-stream"\n'
        'header = "User-Agent: ncm-release"\n'
        'silent\nshow-error\n', encoding="utf-8")
    url = (f"https://uploads.github.com/repos/{REPO}/releases/{created['id']}/assets"
           "?name=ncm-watch.exe")
    rc = subprocess.call(["curl", "--config", str(cfg), "-X", "POST",
                          "--data-binary", f"@{exe}", url, "-o", ".tmp-up.json",
                          "-w", "   HTTP %{http_code} in %{time_total}s\n"])
    cfg.unlink(missing_ok=True)
    out = ROOT / ".tmp-up.json"
    if out.exists():
        d = json.loads(out.read_text("utf-8"))
        print(f"   asset: {d.get('name')} {d.get('size')} bytes")
        out.unlink()
    print(f"== done {version} ==")


if __name__ == "__main__":
    main()
