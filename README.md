# ZWRT-133-BootWeb

面向中兴 `ZX279133` 光猫的开源、寄生式、SecBoot 安全 **BootWeb 恢复系统**。在不替换原厂 U-Boot（`boot` 代码区严格只读）的前提下，将轻量恢复镜像寄生于 `others` 分区尾部空闲 256 KiB，内置 DHCP（`192.168.113.1/24`）与单页 HTTP Web 界面，支持原厂关键分区只读备份及 `squashfs-sysupgrade.bin` / `initramfs.itb` 校验刷写。

> 当前 **4 款机型（`F7005MV3`、`SG350H`、`SK-D840N`、`SK-D847N`）均已完成原生 BootWeb 实机验证**：前三款已完成全量读写闭环，`SK-D840N` 已完成安装、启动放行、Reset 触发、备份、`sysupgrade.bin` 与自更新包上传校验及重启验证。

## 支持机型与验证状态

| 机型 (`--board`) | 分区类别 | 状态 | 寄生槽位（物理偏移） | 环境变量区（`mtd0`） | 上传上限 | 验证报告 |
|---|---|---|---|---|---|---|
| **ZTE F7005MV3 (N22)** | `nand-ubi` | 已正式可用（读写已验证） | `others+0x1c0000` (`0x4c0000`, 256 KiB) | `+0x280000` (128 KiB) | 120 MiB | [F7005MV3-验证.md](reports/F7005MV3-验证.md) |
| **STAR SG350H** | `zxboot-ubi` 双段拼接 | 已正式可用（读写已验证） | `others+0x5c0000` (`0x47c0000`, 256 KiB) | `+0x180000` (512 KiB) | 64 MiB | [SG350H-验证.md](reports/SG350H-验证.md) |
| **Skyworth SK-D847N** | `zxboot-ubi` 双段拼接 | 已正式可用（读写已验证） | `others+0x5c0000` (`0x47c0000`, 256 KiB) | `+0x180000` (128 KiB) | 64 MiB | [SK-D847N-验证.md](reports/SK-D847N-验证.md) |
| **Skyworth SK-D840N** | `zxboot-ubi` 双段拼接 | 已实机验证（含自更新校验） | `others+0x5c0000` (`0x47c0000`, 256 KiB) | `+0x180000` (128 KiB) | 64 MiB | [SK-D840N-验证.md](reports/SK-D840N-验证.md) |

> 双段 UBI 机型（`SG350H` / `SK-D840N` / `SK-D847N`）内核写入范围仅限 `kernel1`（`0x2200000`）与 `ubiconcat0` + `ubiconcat1`；`boot`、`others`、`parameter tags`、`GN25L95_datas`、`usercfg`、`middleware`、`wlan` 等受保护分区均在写窗口之外。

## 如何进入 BootWeb

1. **连接网线**：将电脑网口直连光猫 **LAN 口**，电脑网卡设置为 **自动获取 IP（DHCP）**。
2. **按键触发**：
   - 将光猫**断电再上电**（或重启）。
   - 启动约 **3 秒** 时会进入 BootWeb 的 **3 秒等待窗口**（此时指示灯会快闪提示）。
   - 在等待窗口内**按住 Reset 键约 3 秒**，直到指示灯快闪 3 下后常亮，即进入 BootWeb 服务模式。
   - 若不按 Reset，等待窗口结束后自动放行，正常启动原有系统（原厂固件或 ZWRT）。
3. **打开网页**：电脑会自动获得 `192.168.113.100` ~ `192.168.113.110`（租期 3600 秒，无默认网关），浏览器访问：
   - **http://192.168.113.1/**

> 若电脑未获取到地址，可手动配置静态 IP `192.168.113.100` / 子网掩码 `255.255.255.0`（不填网关）。

## 如何使用 BootWeb 刷写或备份

1. **只读分区备份**：进入页面后，先点击对应按钮下载全部受保护原厂分区（如 `Boot`、`参数区`、`others`、`GN25L95` / `usercfg` / `middleware` / `wlan`），**妥善保管在本地，切勿公开**。
2. **上传并校验固件**：选择对应机型的 `squashfs-sysupgrade.bin` 或 `initramfs.itb`，点击 **上传并校验**。BootWeb 会严格校验包结构、头部 CRC32（`zxboot` `0x110`）、FIT 兼容性与 DTB 分区几何。
3. **确认写入**：核对校验摘要与目标写入分区后点击确认，等待擦除、写入及回读校验全部完成（通常约 30–55 秒）。**写入期间请勿断电**。
4. **重启**：完成后点击重启即可进入新系统。单次 BootWeb 会话完成一次写入后，如需再次写入，请重启并重新按住 Reset 进入 BootWeb。

## 如何安装或更新 BootWeb

> 已刷入支持自更新的新版 BootWeb 后，后续升级 BootWeb 自身可直接在 BootWeb 网页上传对应机型的 `.img` 镜像（仅允许写入 `others` 尾部 256 KiB 固定槽位，强制校验 uImage CRC、内嵌机型身份标记 `BWSELF01`、槽位零坏块与整包回读 SHA-256，不触碰 ZWRT 系统与 `others` 其余数据）。

> **重要安全提示**
> - `ZX279133` 的 DRAM 起始地址为 `0x80000000`，**严禁**使用 `0x46000000` 等无效内存地址。
> - 严禁手抄或混用其他机型的 `bootcmd` 与 `env_kib`；请务必以 `boards/<layout>.json` 为准，并在写入前后做回读校验。
> - 写入前务必确认 `others` 尾部 256 KiB（`slot_kib`）为空白或仅为旧版 BootWeb。

### 各机型标准 `bootcmd`（写入前核对）

| 机型 | 槽位物理偏移 | 已验证 `bootcmd` |
|---|---|---|
| `f7005` | `0x4c0000` | `nand read 0x93000000 0x4c0000 0x40000; bootm 0x93000000; nand read 0x88000000 0x700000 0x1000000; bootm 0x88000000` |
| `sg350h` | `0x47c0000` | `nand read 0x93000000 0x47c0000 0x40000; bootm 0x93000000; zxboot` |
| `sk-d840n` | `0x47c0000` | `nand read 0x93000000 0x47c0000 0x40000; bootm 0x93000000; zxboot` |
| `sk-d847n` | `0x47c0000` | `nand read 0x93000000 0x47c0000 0x40000; bootm 0x93000000; zxboot` |

### 方式一：通过 U-Boot 串口（TTL）首次安装或更新

适用于原厂未开 SSH/Telnet 的设备，或需要从 U-Boot 救援的场景（波特率 `115200 8N1`）。

1. 上电中断进入 U-Boot（`=> `），先核对 NAND 信息、`nand bad` 及目标槽位状态。
2. 将镜像传到 DRAM `0x93000000`（二选一）：
   - **YMODEM-1K**（无需配网，不受防火墙影响）：`loady 0x93000000`
   - **TFTP**：`tftpboot 0x93000000 <image>.img`
3. 校验内存 CRC32（与构建产物的 CRC32 一致）并按 `2048 B` 页边界补 `0xFF`。以 `sk-d847n-write.img`（假设长度 `0x24aa8`，向上对齐为 `0x25000`，需补 `0x558` 字节）为例：
   ```text
   crc32 0x93000000 0x24aa8
   mw.b 0x93024aa8 0xff 0x558
   ```
   *(建议首次在新 U-Boot 版本上先运行一次无写入 `bootm 0x93000000`，确认能识别 Reset 并返回 `=> ` 后，再重新传回干净镜像执行写入。)*
4. 擦除、写入槽位并**从另一内存地址回读校验**：
   ```text
   nand erase 0x47c0000 0x40000
   nand write 0x93000000 0x47c0000 0x25000
   nand read 0x93100000 0x47c0000 0x25000
   crc32 0x93100000 0x24aa8
   ```
5. 首次安装需更新并保存 `bootcmd`（**更新旧版 BootWeb 且 `bootcmd` 已正确时无需再改 env**）：
   ```text
   setenv bootcmd 'nand read 0x93000000 0x47c0000 0x40000; bootm 0x93000000; zxboot'
   printenv bootcmd
   saveenv
   ```
6. 执行 `reset`，确认日志中已从槽位加载 BootWeb 并正常放行启动。

### 方式二：在 ZWRT Linux 中免拆热更新 BootWeb

适用于**已经安装过 BootWeb 并运行 ZWRT** 的设备。仅更新 `others` 尾部 256 KiB 槽位，不触碰 `mtd0` 环境变量区。

1. 先核对 `/proc/mtd` 中 `others` 的 MTD 编号（以下以 `mtd3`、偏移 `0x5c0000` 为例；`F7005MV3` 通常为 `mtd1`、偏移 `0x1c0000`）以及当前版本匹配的 `mtd-rw.ko`（`vermagic` 需与 `uname -r` 一致）。
2. 加载 `mtd-rw.ko` 解锁只读分区，擦除并写入槽位，随后**回读比对 SHA-256**：
   ```sh
   insmod mtd-rw.ko i_want_a_brick=1
   flash_erase /dev/mtd3 0x5c0000 2
   nandwrite -p -s 0x5c0000 /dev/mtd3 /tmp/sk-d847n-write.img
   # 回读前 LEN 字节并与本地镜像 sha256sum 核对（LEN 为镜像精确字节数）
   dd if=/dev/mtd3 bs=1 skip=6029312 count=LEN 2>/dev/null | sha256sum
   sha256sum /tmp/sk-d847n-write.img
   ```
   确认两侧 SHA-256 **完全一致**后再重启。

## 从源码构建与测试

在 `x86_64` Linux / WSL 上安装 Python 3、`curl`、`tar`（仓库已内置 lwIP 2.2.0 源码）：

```sh
bash tools/get-zig.sh
python3 tools/release.py
(cd dist && sha256sum -c SHA256SUMS)
```

`tools/release.py` 会校验工具链、编译四款离线镜像并运行包含 UBSan 的主机回归测试。

### 构建可写入的真机 BootWeb 镜像

对已解锁机型（`f7005`、`sg350h`、`sk-d840n`、`sk-d847n`），使用 `--vendor-ram --vendor-write` 构建并封装 uImage：

```sh
# 以 sk-d847n 为例，可替换为 f7005 / sg350h
python3 tools/build.py --vendor-ram --vendor-write --board sk-d847n --ubsan
python3 tools/mk_f7005_img.py \
  --bin .build/ram-write-sk-d847n.bin \
  --elf .build/ram-write-sk-d847n.elf \
  --name BOOTWEB-SK-D847N \
  --timestamp 0 \
  --out dist/experimental/sk-d847n-write.img
```

如需构建严格只读的 RAM 探测候选版（写入/擦除/重启均锁定），运行：

```sh
python3 tools/ram_candidate.py
```

## 本机模拟与调试工具

无需连接光猫即可在电脑上验证网页流程与固件包：

```sh
python3 tools/serve_demo.py --layout sg350h --simulate-writes
```

访问 `http://127.0.0.1:8088` 即可测试上传、校验与模拟写入。其他常用工具：

- `python3 tools/web_replay.py <layout> /path/to/sysupgrade.bin`：通过本机 HTTP 回放上传与确认。
- `python3 tools/live_board.py <layout>` / `python3 tools/test_live_web.py <layout>`：在已核实 SSH 的设备上做只读诊断与分区检查。
- `python3 tools/backup_check.py <backup_dir>`：检查备份目录的 Boot 摘要与 `others` 尾部状态。
- `./zwrt-bootweb-ctl.sh check <layout> <image>`：检查镜像与布局匹配情况。

## 新机型接入

1. 在 `boards/` 中新增 JSON（遵循 `boards/schema.json`），核实 DTS、擦除块、坏块、受保护分区、`env_kib` 与 `slot_kib`。
2. 同步审核 `tools/boards.py`、`src/mtd_concat.c`、`src/flash.c`、`adapter/vendor_ram.c` 与 `adapter/entry.c`。
3. 先构建并实机通过 P1 只读验证（启动放行、Reset 触发、备份下载、上传校验与取消），再单独解锁 P2 写入并提交验证报告。

## 开源协议

- 主项目：`GPL-2.0-only`
- 内嵌网络栈 `lwIP 2.2.0`：`BSD-3-Clause`
