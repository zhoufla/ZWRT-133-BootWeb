# SK-D840N 实机验证（2026-12-20，通过）

## 设备与闪存信息

- 板型：`skyworth,sk-d840n`，系统 `ZWRT 25.12-SNAPSHOT r0-0dad253c`（`Linux ZWRT 7.3.9 aarch64`，`vermagic: 7.3.9 SMP preempt mod_unload aarch64`）。
- 闪存：UNIM 256 MiB SPI-NAND（`spi-nand0`），擦除块 128 KiB，页大小 2048 B，OOB 128 B。
- UBI：`mtd9`（`ubi`，196 MiB，由 `ubiconcat0` 32 MiB + `ubiconcat1` 164 MiB 拼接），`good PEBs: 1568, bad PEBs: 0, corrupted PEBs: 0`。
- Stage-1 `mtd0` 第 0 块（`0x0..0x20000`）SHA-256：`d4d7a4bf90fc26cc61c76000bb272fac3113c14525ab7119c3d10fbd477231f4`（与 `BW_BASE_D840N` 精确匹配）。
- `mtd0` 代码段（`0x0..0x180000`，块 0–11）SHA-256：`60deacaf71debde6c334260b79a16f3de8398cc59c1ce5c0958ce8c661c6f4fd`。
- `mtd3`（`others`，6 MiB）头部（`0x0..0x5c0000`，块 0–45）SHA-256：`209f9d251db6babe0e4ee912a2976d5e50c9dac17248a7dcc48a783bec4d41e1`；尾部 256 KiB（`0x5c0000..0x600000`）初始全 `0xFF`。

## 实机关键发现与修正

- **U-Boot 环境变量区为 128 KiB（不是 512 KiB）**：`mtd0+0x180000` 仅第 12 块（`0x20000`）存放环境变量，初始标准小端 CRC32 `0x694133e9` 精确匹配 `env[4:0x20000]`；第 13–15 块（`0x1a0000..0x200000`）全 `0xFF`。
  - 修正 `boards/sk-d840n.json`：`env_kib: [1536, 512]` → `[1536, 128]`。
- **面板灯效与写入解锁**：与 SK-D847N 同构，`gpio0.0` 为 Reset，`gpio4.3/4/5` 对应 LAN2/LAN3/LAN4（低电平点亮）。在 `adapter/entry.c` 中启用上述 3 颗 GPIO 灯并屏蔽 SG350H MDIO PHY 7；在 `adapter/vendor_ram.c` / `tools/build.py` 中解锁 `SK-D840N`（`BW_OFFLINE_BOARD == 2`）64 MiB 上传缓冲及写入能力（仅放行 `kernel1` / `ubiconcat0` / `ubiconcat1` / 固定自更新槽位）。

## 安装与回读校验（ZWRT Linux 免拆刷入）

- 使用针对 `linux-7.3.9` 编译的 `mtd-rw.ko` 解锁 `mtd0`/`mtd3`（`flags=0x400`）。
- 镜像：`sk-d840n-write.img`（`153,104 B`，uImage magic `0x27051956`，`data_crc=0xe14de8b3`，`whole_crc=0x909ee091`，SHA-256 `04f35a080e3d0b6793287ced6071717939e1946adf6c7d4d30a48e78c2c3dc86`）写入 `mtd3+0x5c0000`：
  - 回读 SHA-256 完全一致；`mtd3` 前 46 块 SHA-256 未改动（`209f9d25...`）。
- `mtd0+0x180000` 仅刷写 **1 个块（128 KiB）** 环境变量，唯一修改为 `bootcmd=zxboot` → `bootcmd=nand read 0x93000000 0x47c0000 0x40000; bootm 0x93000000; zxboot`（写入后新 CRC32 `0xe333733e`，SHA-256 `c39005c3...`）：
  - 回读 SHA-256 完全一致；`mtd0` 前 12 块未改动（`60deacaf...`），第 13–15 块仍全 `0xFF`。
  - 刷写后 `mtd0`/`mtd3` 均 `bad_blocks=0`、`ecc_failures=0`。
- 重启放行验证：未按 Reset 时自动进入 `ZWRT 7.3.9`（`192.168.1.1`），`ubi0: good PEBs: 1568, bad PEBs: 0, corrupted PEBs: 0`，`mtd0` 前 12 块、`bootcmd` 与 `mtd3` 尾部摘要均完好。

## 原生 BootWeb 实机验证（`http://192.168.113.1`）

通过 Reset 键触发进入原生 BootWeb（DHCP 正常，用户已实机刷过固件，本次按要求跳过 `POST /api/confirm` 实写，仅做非破坏性接口与校验测试）：

- `GET /`：`HTTP 200`，页面 `13,093 B`。
- `GET /api/state`：`HTTP 200`，`board: "skyworth_sk-d840n"`、`fingerprint_known: true`、`live: true`、`backup: true`、`can_confirm: true`、`can_reboot: true`、`env.crc_ok: true`、`env.ethaddr: "00:29:47:00:00:32"`。
- `POST /backup/boot`：`HTTP 200`，`2,097,152 B`：
  - `boot[0:0x180000]` SHA-256：`60deacaf71debde6c334260b79a16f3de8398cc59c1ce5c0958ce8c661c6f4fd` ✅ 与 Linux 只读备份完全一致
  - `boot[0x180000:0x1a0000]`：CRC32 `0x2b52a8d4` 校验通过，`bootcmd` 完整（`zxboot` 启动时自动写入 `initrd_start=0`、`initrd_end=0`）
  - `boot[0x1a0000:0x200000]`：全 `0xFF` ✅
- `POST /api/upload`（`zwrt-zte-zx279133-skyworth_sk-d840n-squashfs-sysupgrade.bin`，`28,528,908 B`，SHA-256 `be6c620fa8e1d963fbcfc9bfdad15188cfda56e74d6cc342d4828d7c2c1d3025`）：
  - `HTTP 200`，`kind: "system"`，`state: "ready"`，`can_confirm: true`，解析出 `rootfs.ubi`（`21,889,024 / 205,520,896`）与 `kernel1`（`7,576,352 / 33,554,432`）
  - `POST /api/cancel` → `HTTP 200`，`state: "idle"`
- `POST /api/upload`（自更新包 `sk-d840n-write.img`，`153,104 B`，SHA-256 `04f35a080e3d0b6793287ced6071717939e1946adf6c7d4d30a48e78c2c3dc86`）：
  - `HTTP 200`，`kind: "bootweb"`，`state: "ready"`，`can_confirm: true`，识别固定槽位 `bootweb`（`153,104 / 262,144`），`BWSELF01` 机型身份与 CRC 校验通过
  - `POST /api/cancel` → `HTTP 200`，`state: "idle"`
- `POST /api/reboot`：`HTTP 202`，正常触发重启返回 ZWRT。

## 验证边界与备注

- 本次实机验证覆盖：免拆安装与回读、正常启动放行、Reset 触发原生 BootWeb、DHCP、`GET /`、`GET /api/state`、`POST /backup/boot`、`sysupgrade.bin` 上传校验与取消、BootWeb 自更新包上传校验与取消、`POST /api/reboot`。
- 按用户要求本次未在 BootWeb 中执行 `POST /api/confirm` 全量系统刷写或自更新实写。

[早期只读记录](sk-d840n-live.txt) · [早期回归测试](sk-d840n-tests.txt)
