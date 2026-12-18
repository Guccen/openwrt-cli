# 上游版本同步记录

## 2026-12-18：常规上游源码、软件源与 N1 内核同步

因 `ophub/kernel` `kernel_stable` 滚动清理了旧版 `6.18.59` 内核归档导致 N1 打包下载返回 404，本次将 `configs/sources.json` 中的全部上游源码、feeds、ophub 打包器依赖及 N1 内核同步到当前对应维护分支的最新提交/发布版本，并核对了现有默认包精简、`odhcpd` 补丁、`btrfs-progs` 补丁与 `remake` 钩子的兼容性。

| 组件                          | 维护分支 / 渠道                   | 新锁定值                                                                   |
| ----------------------------- | --------------------------------- | -------------------------------------------------------------------------- |
| AX1800 LiBwrt                 | `25.12-nss`                       | `0baf5dbda5951e2b907e8245492ff1e15cfd7bb1`                                 |
| N1 ImmortalWrt                | `openwrt-25.12`                   | `8801380bef723c416a802c27d1d7fd09a87167bf`                                 |
| packages feed                 | `openwrt-25.12`                   | `8d87bed9f6714dfdafe807aedf63f0a35e36b8cc`                                 |
| NSS packages feed             | `NSS-LibWrt`                      | `f9cb6823d1f182990a3bf508af0999ce3f241305`                                 |
| N1 ophub 打包器               | `main`                            | `0e7165b97d1de58dea635c05cb724f6fece22b0f`                                 |
| N1 内核包                     | `kernel_stable` 6.18.59 → 6.18.68 | SHA-256 `e20881ba970e83245bbbaa58590fe8bdf4898b112b314e0686c5ed358c28a89c` |
| `ophub/u-boot`                | `main`                            | `8bd482373bbcb28b5b663277bb228bbcd6867597`                                 |
| `ophub/firmware`              | `main`                            | `5f5a4746995dac6d02c59bc7d4d6073dad5ee283`                                 |
| `ophub/amlogic-s9xxx-armbian` | `main`                            | `39ddbaef0d21087ed8efed95205db1b8b67fe9d6`                                 |
| `ophub/luci-app-amlogic`      | `main`                            | `006da042e401d381f793f48c4db0fbf3db7106ab`                                 |

## 2026-12-06：直接升级源码以更新 dnsmasq

两台设备分别更新到原有维护分支在核对时的最新提交，直接使用上游提供的 `dnsmasq 2.93-r4`，项目不额外维护或应用 dnsmasq 回补补丁。

| 设备   | 维护分支                    | 新锁定提交                                                                                               | 相比原锁定值    |
| ------ | --------------------------- | -------------------------------------------------------------------------------------------------------- | --------------- |
| AX1800 | LiBwrt `25.12-nss`          | [`4923bfe4`](https://github.com/LiBwrt/LibWrt/commit/4923bfe4d1a6f62966b476d1441fe1c781f6e26e)           | 前进 127 个提交 |
| N1     | ImmortalWrt `openwrt-25.12` | [`7e9c221a`](https://github.com/immortalwrt/immortalwrt/commit/7e9c221aed5a738a24d2665dc80184a84c9ec595) | 前进 110 个提交 |

`2.93-r4` 的 `r4` 是发行版的软件包修订号，dnsmasq 本体版本仍为 `2.93`；安全修复由上游源码自带的包补丁提供。项目无需重复回补，但也不能仅修改旧包的修订号来取得修复。更新 `packages` feed 不会更新位于主源码树的 dnsmasq。

本次保留现有 feeds、NSS feed、ophub 打包器及 N1 内核锁定值。整棵源码前进会同时带入维护分支的其他变更。已核对固定提交中的 dnsmasq Makefile 为 `2.93-r4`、AX1800 板型及 eMMC 镜像定义仍存在，现有默认包精简和 odhcpd 回补逻辑可应用于新源码；odhcpd 的源版本和修订号没有变化。

使用新提交中的真实文件验证了三种模式的源码与配置准备流程，dnsmasq Makefile 保持上游原样。本地脚本回归运行 57 项，无失败；另有 7 个依赖真实 ucode 的测试组因本机缺少解释器跳过。

本地脚本检查不代替 Linux 上的 `make defconfig`、完整固件编译和实机验收；本轮未执行这些步骤，已有设备也不会自动更新。后续构建应核对 `.manifest` 中的 dnsmasq 为 `2.93-r4`，再按设备对应的方式升级。

## 2026-10-29：整体版本核对

核对时间：2026-10-29（Asia/Shanghai）。以下“最新”指该时刻对应设备兼容分支或 stable 发布渠道的最新版本；后续构建继续锁定完整提交和 SHA-256，不动态跟随分支。

| 组件                            | 本次结果                                                                             | 锁定版本                                                                   |
| ------------------------------- | ------------------------------------------------------------------------------------ | -------------------------------------------------------------------------- |
| AX1800 LiBwrt                   | 更新到 `25.12-nss` 最新提交，较原锁定版本前进 102 个提交                             | `a151272502f075bfc5b708e8e696870aa2c48868`                                 |
| AX1800 packages                 | `openwrt-25.12` 已是最新，保留                                                       | `6f8f6461e8a6a0bbc134592d12353700fe698506`                                 |
| NSS packages                    | 切换到 LiBwrt 当前指定的 `NSS-LibWrt` 配套分支                                       | `c425674d8feab34a3dc8045f9f4f4890d8fb6ca9`                                 |
| N1 ImmortalWrt                  | 从 `v25.12.2` 更新到 `openwrt-25.12` 维护分支最新提交，包含发布标签之后的 127 个提交 | `84b665b5de552e297d0f7d755b88a46fc0cfeb13`                                 |
| N1 packages                     | 从发布标签的旧快照更新到 `openwrt-25.12` 最新提交                                    | `6f8f6461e8a6a0bbc134592d12353700fe698506`                                 |
| N1 ophub 打包器                 | `main` 已是最新，保留                                                                | `52ad5239e6720f5b56c9afafcd7080cbe3cf2881`                                 |
| N1 内核包                       | `kernel_stable` 最新版本，6.18.58 → 6.18.59                                          | SHA-256 `89a35f09f23ef406eafc630cf2415ea2131184a034ab748b1aaf52772f866cba` |
| OpenWrt 测试 SDK / ImageBuilder | 25.12.2 → 25.12.6                                                                    | 文件名与官方 SHA-256 见 `configs/simulation.json`                          |

ophub 打包器的四个依赖也已核对，当前锁定值均等于其默认分支最新提交：

| 依赖                          | 提交                                       |
| ----------------------------- | ------------------------------------------ |
| `ophub/u-boot`                | `e06036570fc7a3ff810d7d5e8b4cb32f3a925f31` |
| `ophub/firmware`              | `a9d0e8337cc8aa2ca4b482acd7b19c74ce05860f` |
| `ophub/amlogic-s9xxx-armbian` | `72621c6f32942e40757deb1a5de63dca575c7658` |
| `ophub/luci-app-amlogic`      | `869a7ae501d54d9b94742a1165df374b2a4d0e69` |

## 兼容范围与检查

N1 采用 25.12 维护分支的固定快照，并非新建一个名为 `25.12.6` 的 ImmortalWrt 正式发布。AX1800 保留 LiBwrt 配套的 ath11k、无线固件、NSS 驱动及内核补丁；没有用主线 ath11k 或另一个内核版本单独替换其中组件。软件包源沿用维护分支，不切到开发中的 master。

2026-10-29 将 AX1800 源码更新到 LiBwrt `25.12-nss` 分支头。该版本把 mac80211 从 6.18.39 更新至 6.18.55，并维护 ath11k NSS 补丁；上游 `feeds.conf.default` 指定 NSS 软件源为 `laipeng668/nss-packages` 的 `NSS-LibWrt` 分支。项目继续只固定构建所需的软件源，AX1800 packages 提交未变化。本次同步仅更新版本锁和记录，尚未针对新提交运行配置检查或完整编译；先前已取消的构建不会自动重启。

随后核对到 ophub `kernel_stable` 发布了 6.18.59，项目已更新内核版本及对应 SHA-256；`ophub/luci-app-amlogic` 也更新到 `869a7ae`，修复备份创建的 ubus RPC 超时。本次仅更新锁定值和文档，未下载或构建新内核镜像；设备上已验收的 6.18.58 仍是旧镜像结果。

ophub 的 N1 板型条目为 `s905d`、`stable/all`，明确包含 6.18 系列。本地已下载完整的 6.18.58 内核包，复核 123,598,556 字节文件的 SHA-256，并检查嵌套归档中存在 `meson-gxl-s905d-phicomm-n1.dtb` 和 `r8152.ko`。这只能证明必要文件存在，实际 USB 启动、网卡、温度与吞吐仍需要实机验收。

最新 N1 源码的 `include/target.mk`、armsr 目标及 generic 镜像定义已通过本项目精简补丁检查。本地 54 项前端测试、45 项固件/脚本测试、TypeScript、格式、构建及资源预算检查通过。`router-ui` 更新为 `0.8.0-r2`，包含概览双列卡片等高修正。新的源码配置、25.12.6 模拟安装和完整固件编译结果见[开发进度](development-status.md)。

## 核对来源

- [LiBwrt 25.12-nss](https://github.com/LiBwrt/LibWrt/tree/25.12-nss)、[固定源码的 feeds 配置](https://github.com/LiBwrt/LibWrt/blob/a151272502f075bfc5b708e8e696870aa2c48868/feeds.conf.default)
- [ImmortalWrt 25.12 维护分支](https://github.com/immortalwrt/immortalwrt/tree/openwrt-25.12)、[软件包维护分支](https://github.com/immortalwrt/packages/tree/openwrt-25.12)
- [NSS packages](https://github.com/laipeng668/nss-packages/tree/NSS-LibWrt)
- [ophub N1 支持表](https://github.com/ophub/amlogic-s9xxx-openwrt/blob/52ad5239e6720f5b56c9afafcd7080cbe3cf2881/make-openwrt/openwrt-files/common-files/etc/model_database.conf)、[stable 内核发布](https://github.com/ophub/kernel/releases/tag/kernel_stable)、[luci-app-amlogic 更新](https://github.com/ophub/luci-app-amlogic/commit/869a7ae501d54d9b94742a1165df374b2a4d0e69)
- [OpenWrt 25.12.6 发布](https://github.com/openwrt/openwrt/releases/tag/v25.12.6)、[官方文件校验和](https://downloads.openwrt.org/releases/25.12.6/targets/armsr/armv8/sha256sums)
