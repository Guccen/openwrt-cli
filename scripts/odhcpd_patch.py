"""为固定版本的地址分配服务安装断链恢复补丁，供固件与仿真共用。"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil


ROOT = Path(__file__).resolve().parent.parent
PATCH = ROOT / "patches/odhcpd/900-keep-configured-interfaces.patch"
# 已人工核对 src/config.c 未移除 IFF_RUNNING 限制且补丁兼容的上游提交。
REVISIONS = (
    "5d7be43f8b9dec0eb47e245cfab81108bb131273",
    "f2d9ebda9e0c3c4d6c725157ea8f09587103a7c5",
)


def prepare(package):
    makefile = package / "Makefile"
    text = makefile.read_text(encoding="utf-8")
    match = re.search(r"(?m)^PKG_SOURCE_VERSION\s*:?=\s*([a-f0-9]{40})[ \t]*$", text)
    if not match or match[1] not in REVISIONS:
        raise ValueError("地址分配服务上游版本已变化，需要重新审核断链恢复补丁")
    revision = match[1]
    # 使用独立修订号，避免仿真安装时仍沿用官方未修正的软件包。
    text, count = re.subn(r"(?m)^PKG_RELEASE\s*:?=\s*1[ \t]*$", "PKG_RELEASE:=2", text)
    if count != 1:
        raise ValueError("地址分配服务修订号已变化，需要重新审核补丁")
    destination = package / "patches" / PATCH.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PATCH, destination)
    makefile.write_text(text, encoding="utf-8", newline="\n")
    return {"revision": revision, "release": 2, "patch_sha256": hashlib.sha256(PATCH.read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--metadata", type=Path)
    args = parser.parse_args()
    metadata = prepare(args.package.resolve())
    if args.metadata:
        args.metadata.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
