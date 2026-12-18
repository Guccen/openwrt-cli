"""检查并更新前端包、Bun 与固件上游锁定依赖，并在写入前校验补丁兼容性。"""

import argparse
import base64
import copy
import hashlib
import json
import os
import re
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

import firmware
import n1_packer
import n1_storage
import odhcpd_patch

ROOT = Path(__file__).resolve().parent.parent
GITHUB_API = "https://api.github.com"
NPM_REGISTRY = os.environ.get("NPM_REGISTRY", "https://registry.npmjs.org").rstrip("/")
FEED_BRANCHES = {
    ("packages", "immortalwrt/packages"): "openwrt-25.12",
    ("nss_packages", "laipeng668/nss-packages"): "NSS-LibWrt",
}
HEX40 = re.compile(r"^[a-f0-9]{40}$")
HEX64 = re.compile(r"^[a-f0-9]{64}$")
BUN_TAG = re.compile(r"^bun-v(\d+\.\d+\.\d+)$")
SEMVER_PIN = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")


def github_headers():
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "openwrt-cli-dependency-updater",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_json(url, headers=None, timeout=30):
    request = urllib.request.Request(url, headers=headers or {"User-Agent": "openwrt-cli-dependency-updater"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def parse_github_repo(url):
    match = re.fullmatch(r"https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?", url)
    if not match:
        raise ValueError(f"无法解析 GitHub 仓库地址：{url}")
    return match[1]


def fetch_github_commit(repo, branch, get_json=fetch_json):
    encoded_branch = urllib.parse.quote(branch, safe="")
    data = get_json(f"{GITHUB_API}/repos/{repo}/commits/{encoded_branch}", headers=github_headers())
    sha = data.get("sha", "")
    if not HEX40.fullmatch(sha):
        raise ValueError(f"仓库 {repo}@{branch} 返回的提交哈希无效：{sha!r}")
    return sha


def fetch_github_file(repo, path, ref, get_json=fetch_json):
    encoded_path = urllib.parse.quote(path, safe="/")
    encoded_ref = urllib.parse.quote(ref, safe="")
    data = get_json(
        f"{GITHUB_API}/repos/{repo}/contents/{encoded_path}?ref={encoded_ref}",
        headers=github_headers(),
    )
    return base64.b64decode(data["content"]).decode("utf-8")


def fetch_npm_latest(name, get_json=fetch_json, registry=NPM_REGISTRY):
    encoded = urllib.parse.quote(name, safe="@/")
    headers = {
        "Accept": "application/vnd.npm.install-v1+json",
        "User-Agent": "openwrt-cli-dependency-updater",
    }
    data = get_json(f"{registry}/{encoded}", headers=headers)
    version = data.get("dist-tags", {}).get("latest", "")
    if not SEMVER_PIN.fullmatch(version):
        raise ValueError(f"npm 包 {name} 返回的最新版本无效：{version!r}")
    return version


def fetch_bun_latest(get_json=fetch_json):
    data = get_json(f"{GITHUB_API}/repos/oven-sh/bun/releases/latest", headers=github_headers())
    tag = data.get("tag_name", "")
    match = BUN_TAG.fullmatch(tag)
    if not match:
        raise ValueError(f"无法解析 Bun 最新发布标签：{tag!r}")
    return match[1]


def sha256_url(url, timeout=120):
    request = urllib.request.Request(url, headers={"User-Agent": "openwrt-cli-dependency-updater"})
    digest = hashlib.sha256()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def select_latest_kernel(current_kernel, release, hash_url=sha256_url):
    series_match = re.fullmatch(r"(\d+\.\d+)\.\d+", current_kernel)
    if not series_match:
        raise ValueError(f"无法解析当前 N1 内核版本系列：{current_kernel!r}")
    series = series_match[1]
    pattern = re.compile(rf"^{re.escape(series)}\.(\d+)\.tar\.gz$")
    candidates = []
    for asset in release.get("assets", []):
        match = pattern.fullmatch(asset.get("name", ""))
        if match:
            candidates.append((int(match[1]), f"{series}.{match[1]}", asset))
    if not candidates:
        raise ValueError(f"未在 kernel_stable 中找到 {series}.x 系列内核归档")
    _, version, asset = max(candidates, key=lambda item: item[0])
    raw_digest = asset.get("digest") or ""
    if raw_digest.startswith("sha256:"):
        digest = raw_digest.removeprefix("sha256:")
    else:
        download_url = asset.get("browser_download_url", "")
        if not download_url:
            raise ValueError(f"内核归档 {version} 缺少校验和与下载地址")
        digest = hash_url(download_url)
    if not HEX64.fullmatch(digest):
        raise ValueError(f"内核归档 {version} 的 SHA-256 无效：{digest!r}")
    return version, digest


def update_package_manifest(package_data, get_json=fetch_json, registry=NPM_REGISTRY):
    updated = copy.deepcopy(package_data)
    changes = []
    for section in ("dependencies", "devDependencies"):
        packages = updated.get(section, {})
        for name, current in packages.items():
            latest = fetch_npm_latest(name, get_json=get_json, registry=registry)
            if latest != current:
                packages[name] = latest
                changes.append((f"{section}:{name}", current, latest))
    manager = updated.get("packageManager", "")
    if manager.startswith("bun@"):
        current_bun = manager.removeprefix("bun@")
        latest_bun = fetch_bun_latest(get_json=get_json)
        if latest_bun != current_bun:
            updated["packageManager"] = f"bun@{latest_bun}"
            changes.append(("packageManager:bun", current_bun, latest_bun))
    return updated, changes


def verify_firmware_compatibility(candidate_sources, get_file=fetch_github_file):
    ax = candidate_sources["jdcloud-ax1800"]
    n1 = candidate_sources["phicomm-n1"]
    ax_repo = parse_github_repo(ax["url"])
    n1_repo = parse_github_repo(n1["url"])
    packages_feed = n1["feeds"]["packages"]
    packages_repo = parse_github_repo(packages_feed["url"])
    packer = candidate_sources["n1_packager"]
    packer_repo = parse_github_repo(packer["url"])

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        ax_dir = root / "ax"
        for rel in (
            "include/target.mk",
            "target/linux/qualcommax/Makefile",
            "target/linux/qualcommax/ipq60xx/target.mk",
            "package/network/services/odhcpd/Makefile",
        ):
            target = ax_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(get_file(ax_repo, rel, ax["revision"]), encoding="utf-8", newline="\n")
        firmware.patch_defaults(ax_dir, "jdcloud-ax1800", "router")
        odhcpd_patch.prepare(ax_dir / "package/network/services/odhcpd")

        n1_dir = root / "n1"
        for rel in (
            "include/target.mk",
            "target/linux/armsr/Makefile",
            "target/linux/armsr/image/Makefile",
            "package/network/services/odhcpd/Makefile",
        ):
            target = n1_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(get_file(n1_repo, rel, n1["revision"]), encoding="utf-8", newline="\n")
        btrfs_target = n1_dir / "feeds/packages/utils/btrfs-progs/Makefile"
        btrfs_target.parent.mkdir(parents=True, exist_ok=True)
        btrfs_target.write_text(
            get_file(packages_repo, "utils/btrfs-progs/Makefile", packages_feed["revision"]),
            encoding="utf-8",
            newline="\n",
        )
        firmware.patch_defaults(n1_dir, "phicomm-n1", "router")
        odhcpd_patch.prepare(n1_dir / "package/network/services/odhcpd")
        n1_storage.prepare(n1_dir)

        packer_dir = root / "packer"
        packer_dir.mkdir(parents=True, exist_ok=True)
        (packer_dir / "remake").write_text(
            get_file(packer_repo, "remake", packer["revision"]),
            encoding="utf-8",
            newline="\n",
        )
        previous_sources = n1_packer.SOURCES
        try:
            n1_packer.SOURCES = candidate_sources
            n1_packer.patch_packer(packer_dir, root / "overlay")
        finally:
            n1_packer.SOURCES = previous_sources


def update_firmware_sources(
    sources_data,
    get_json=fetch_json,
    get_file=fetch_github_file,
    hash_url=sha256_url,
    verify=True,
):
    updated = copy.deepcopy(sources_data)
    changes = []
    commit_cache = {}

    def resolve_commit(repo, branch):
        key = (repo, branch)
        if key not in commit_cache:
            commit_cache[key] = fetch_github_commit(repo, branch, get_json=get_json)
        return commit_cache[key]

    for device in firmware.DEVICES:
        entry = updated[device]
        repo = parse_github_repo(entry["url"])
        latest = resolve_commit(repo, entry["version"])
        if latest != entry["revision"]:
            changes.append((f"{device} ({repo}@{entry['version']})", entry["revision"][:8], latest[:8]))
            entry["revision"] = latest
        for feed_name, feed in entry["feeds"].items():
            feed_repo = parse_github_repo(feed["url"])
            branch = FEED_BRANCHES.get((feed_name, feed_repo))
            if not branch:
                raise ValueError(f"未配置软件源分支映射：{feed_name} ({feed_repo})")
            feed_latest = resolve_commit(feed_repo, branch)
            if feed_latest != feed["revision"]:
                changes.append((f"{device}/feed:{feed_name} ({feed_repo}@{branch})", feed["revision"][:8], feed_latest[:8]))
                feed["revision"] = feed_latest

    packer = updated["n1_packager"]
    packer_repo = parse_github_repo(packer["url"])
    packer_latest = resolve_commit(packer_repo, "main")
    if packer_latest != packer["revision"]:
        changes.append((f"n1_packager ({packer_repo}@main)", packer["revision"][:8], packer_latest[:8]))
        packer["revision"] = packer_latest

    release = get_json(f"{GITHUB_API}/repos/ophub/kernel/releases/tags/kernel_stable", headers=github_headers())
    latest_kernel, latest_sha256 = select_latest_kernel(packer["kernel"], release, hash_url=hash_url)
    if latest_kernel != packer["kernel"] or latest_sha256 != packer["kernel_sha256"]:
        changes.append(("n1_packager:kernel", packer["kernel"], latest_kernel))
        packer["kernel"] = latest_kernel
        packer["kernel_sha256"] = latest_sha256

    for dep_url, current_rev in list(packer["dependencies"].items()):
        dep_repo = parse_github_repo(dep_url)
        dep_latest = resolve_commit(dep_repo, "main")
        if dep_latest != current_rev:
            changes.append((f"n1_packager:{dep_repo}", current_rev[:8], dep_latest[:8]))
            packer["dependencies"][dep_url] = dep_latest

    if verify and changes:
        verify_firmware_compatibility(updated, get_file=get_file)
    return updated, changes


def format_summary(npm_changes, firmware_changes):
    sections = []
    if npm_changes:
        lines = ["### 前端与工具链依赖", "", "| 依赖项 | 原版本 | 新版本 |", "| --- | --- | --- |"]
        for name, old, new in npm_changes:
            lines.append(f"| `{name}` | `{old}` | `{new}` |")
        sections.append("\n".join(lines))
    if firmware_changes:
        lines = ["### 固件上游源码与 N1 内核", "", "| 组件 | 原锁定值 | 新锁定值 |", "| --- | --- | --- |"]
        for name, old, new in firmware_changes:
            lines.append(f"| `{name}` | `{old}` | `{new}` |")
        sections.append("\n".join(lines))
    if not sections:
        return "所有依赖均已是最新版本，无需更新。\n"
    return "\n\n".join(sections) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("all", "npm", "firmware"), default="all")
    parser.add_argument("--check", action="store_true", help="仅检查更新，不写入文件")
    parser.add_argument("--summary-file", type=Path, help="输出 Markdown 变更摘要到指定文件")
    args = parser.parse_args()

    npm_changes = []
    firmware_changes = []
    package_path = ROOT / "package.json"
    sources_path = ROOT / "configs/sources.json"

    if args.scope in ("all", "npm"):
        package_data = json.loads(package_path.read_text(encoding="utf-8"))
        updated_package, npm_changes = update_package_manifest(package_data)
        if npm_changes and not args.check:
            package_path.write_text(json.dumps(updated_package, indent=2) + "\n", encoding="utf-8", newline="\n")

    if args.scope in ("all", "firmware"):
        sources_data = json.loads(sources_path.read_text(encoding="utf-8"))
        updated_sources, firmware_changes = update_firmware_sources(sources_data)
        if firmware_changes and not args.check:
            sources_path.write_text(json.dumps(updated_sources, indent=2) + "\n", encoding="utf-8", newline="\n")

    summary = format_summary(npm_changes, firmware_changes)
    if args.summary_file:
        args.summary_file.parent.mkdir(parents=True, exist_ok=True)
        args.summary_file.write_text(summary, encoding="utf-8", newline="\n")
    print(summary, end="")


if __name__ == "__main__":
    main()

