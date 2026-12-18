"""验证定时依赖更新脚本的版本解析、内核筛选与兼容性门禁。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import update_dependencies as updater


class UpdateDependenciesTests(unittest.TestCase):
    def test_select_latest_kernel_stays_within_series_and_uses_numeric_order(self):
        sha_68 = "a" * 64
        sha_100 = "b" * 64
        release = {
            "assets": [
                {"name": "6.12.122.tar.gz", "digest": f"sha256:{'c' * 64}"},
                {"name": "deb-6.18.100.tar.gz", "digest": f"sha256:{'d' * 64}"},
                {"name": "6.18.68.tar.gz", "digest": f"sha256:{sha_68}"},
                {"name": "6.18.100.tar.gz", "digest": f"sha256:{sha_100}"},
                {"name": "6.18.9.tar.gz", "digest": f"sha256:{'e' * 64}"},
            ]
        }
        version, digest = updater.select_latest_kernel("6.18.59", release)
        self.assertEqual(version, "6.18.100")
        self.assertEqual(digest, sha_100)

    def test_select_latest_kernel_falls_back_to_download_hash_when_digest_missing(self):
        expected = "f" * 64
        called = []

        def fake_hash(url):
            called.append(url)
            return expected

        release = {
            "assets": [
                {
                    "name": "6.18.68.tar.gz",
                    "browser_download_url": "https://example.invalid/6.18.68.tar.gz",
                }
            ]
        }
        version, digest = updater.select_latest_kernel("6.18.65", release, hash_url=fake_hash)
        self.assertEqual((version, digest), ("6.18.68", expected))
        self.assertEqual(called, ["https://example.invalid/6.18.68.tar.gz"])

    def test_select_latest_kernel_rejects_missing_series_or_invalid_digest(self):
        with self.assertRaisesRegex(ValueError, "6.18.x"):
            updater.select_latest_kernel("6.18.59", {"assets": [{"name": "6.12.122.tar.gz"}]})
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            updater.select_latest_kernel(
                "6.18.59",
                {"assets": [{"name": "6.18.68.tar.gz", "digest": "sha256:not-a-valid-hash"}]},
            )

    def test_update_package_manifest_preserves_exact_pins_and_updates_bun(self):
        manifest = {
            "dependencies": {"axios": "1.21.0", "react": "19.3.1"},
            "devDependencies": {"@types/node": "26.6.6"},
            "packageManager": "bun@1.4.4",
        }
        responses = {
            "https://registry.npmjs.org/axios": {"dist-tags": {"latest": "1.22.0"}},
            "https://registry.npmjs.org/react": {"dist-tags": {"latest": "19.3.1"}},
            "https://registry.npmjs.org/@types/node": {"dist-tags": {"latest": "26.6.12"}},
            "https://api.github.com/repos/oven-sh/bun/releases/latest": {"tag_name": "bun-v1.4.5"},
        }
        updated, changes = updater.update_package_manifest(
            manifest,
            get_json=lambda url, headers=None: responses[url],
            registry="https://registry.npmjs.org",
        )
        self.assertEqual(updated["dependencies"]["axios"], "1.22.0")
        self.assertEqual(updated["dependencies"]["react"], "19.3.1")
        self.assertEqual(updated["devDependencies"]["@types/node"], "26.6.12")
        self.assertEqual(updated["packageManager"], "bun@1.4.5")
        self.assertEqual(
            changes,
            [
                ("dependencies:axios", "1.21.0", "1.22.0"),
                ("devDependencies:@types/node", "26.6.6", "26.6.12"),
                ("packageManager:bun", "1.4.4", "1.4.5"),
            ],
        )

    def test_update_firmware_sources_resolves_revisions_and_runs_compatibility_check(self):
        old_sha = "1" * 40
        new_shas = {
            "LiBwrt/LibWrt@25.12-nss": "2" * 40,
            "immortalwrt/immortalwrt@openwrt-25.12": "3" * 40,
            "immortalwrt/packages@openwrt-25.12": "4" * 40,
            "laipeng668/nss-packages@NSS-LibWrt": "5" * 40,
            "ophub/amlogic-s9xxx-openwrt@main": "6" * 40,
            "ophub/u-boot@main": "7" * 40,
        }
        sources = {
            "jdcloud-ax1800": {
                "url": "https://github.com/LiBwrt/LibWrt.git",
                "revision": old_sha,
                "version": "25.12-nss",
                "feeds": {
                    "packages": {
                        "url": "https://github.com/immortalwrt/packages.git",
                        "revision": old_sha,
                    },
                    "nss_packages": {
                        "url": "https://github.com/laipeng668/nss-packages.git",
                        "revision": old_sha,
                    },
                },
            },
            "phicomm-n1": {
                "url": "https://github.com/immortalwrt/immortalwrt.git",
                "revision": old_sha,
                "version": "openwrt-25.12",
                "feeds": {
                    "packages": {
                        "url": "https://github.com/immortalwrt/packages.git",
                        "revision": old_sha,
                    },
                },
            },
            "n1_packager": {
                "url": "https://github.com/ophub/amlogic-s9xxx-openwrt.git",
                "revision": old_sha,
                "kernel": "6.18.59",
                "kernel_sha256": "8" * 64,
                "dependencies": {
                    "https://github.com/ophub/u-boot": old_sha,
                },
            },
        }
        kernel_sha = "9" * 64

        def fake_json(url, headers=None):
            if url.endswith("/repos/ophub/kernel/releases/tags/kernel_stable"):
                return {"assets": [{"name": "6.18.68.tar.gz", "digest": f"sha256:{kernel_sha}"}]}
            for key, sha in new_shas.items():
                repo, branch = key.split("@")
                if url == f"https://api.github.com/repos/{repo}/commits/{branch}":
                    return {"sha": sha}
            raise AssertionError(f"意外请求：{url}")

        updated, changes = updater.update_firmware_sources(sources, get_json=fake_json, verify=False)
        self.assertEqual(updated["jdcloud-ax1800"]["revision"], "2" * 40)
        self.assertEqual(updated["phicomm-n1"]["revision"], "3" * 40)
        self.assertEqual(updated["jdcloud-ax1800"]["feeds"]["packages"]["revision"], "4" * 40)
        self.assertEqual(updated["phicomm-n1"]["feeds"]["packages"]["revision"], "4" * 40)
        self.assertEqual(updated["jdcloud-ax1800"]["feeds"]["nss_packages"]["revision"], "5" * 40)
        self.assertEqual(updated["n1_packager"]["revision"], "6" * 40)
        self.assertEqual(updated["n1_packager"]["dependencies"]["https://github.com/ophub/u-boot"], "7" * 40)
        self.assertEqual(updated["n1_packager"]["kernel"], "6.18.68")
        self.assertEqual(updated["n1_packager"]["kernel_sha256"], kernel_sha)
        self.assertEqual(len(changes), 8)

    def test_format_summary_renders_empty_and_tables(self):
        self.assertIn("无需更新", updater.format_summary([], []))
        text = updater.format_summary(
            [("dependencies:axios", "1.21.0", "1.22.0")],
            [("n1_packager:kernel", "6.18.59", "6.18.68")],
        )
        self.assertIn("`dependencies:axios`", text)
        self.assertIn("`n1_packager:kernel`", text)


if __name__ == "__main__":
    unittest.main()

