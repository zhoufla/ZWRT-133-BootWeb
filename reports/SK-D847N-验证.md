# SK-D847N 实机端到端验证（2026-12-20，通过）

## 设备与闪存信息

- 板型：`skyworth,sk-d847n`，系统 `ZWRT 25.12-SNAPSHOT r0-15f21c4`（`Linux ZWRT 7.3.9 aarch64`）。
- 闪存：Winbond 256 MiB SPI-NAND（`spi-nand0`），擦除块 128 KiB，页大小 2048 B，OOB 128 B。
- UBI：`mtd9`（`ubi`，196 MiB，由 `ubiconcat0` 32 MiB + `ubiconcat1` 164 MiB 拼接），`good PEBs: 1568, bad PEBs: 0, corrupted PEBs: 0`。
- Stage-1 `mtd0` 第 0 块（`0x0..0x20000`）SHA-256：`d4d7a4bf90fc26cc61c76000bb272fac3113c14525ab7119c3d10fbd477231f4`（与 `BW_BASE_D847N` 精确匹配）。
- `mtd0` 代码段（`0x0..0x180000`，块 0–11）SHA-256：`80d42fb21459de748bfd1fedf377ba74f9c192e708964cff7d8527df80a733a6`。
- `mtd3`（`others`，6 MiB）头部（`0x0..0x5c0000`，块 0–45）SHA-256：`2260b5c059fdbdc43d27c7bcb5223d532efc76ba1968ae40a9887cb04698efb0`；尾部 256 KiB（`0x5c0000..0x600000`）初始全 `0xFF`。

## 实机关键发现与修正

- **U-Boot 环境变量区为 128 KiB（不是 512 KiB）**：`mtd0+0x180000` 仅第 12 块（`0x20000`）存放环境变量，标准小端 CRC32 `0x6b0ed741` 精确匹配 `env[4:0x20000]`；第 13–15 块（`0x1a0000..0x200000`）全 `0xFF`。
  - 修正 `boards/sk-d847n.json`：`env_kib: [1536, 512]` → `[1536, 128]`。
  - 修正 `tools/boot_identity.py`：校验完整 `boot` 分区长度（`2 MiB`）而非 `end + env_size`。
- **面板灯效核验**：`gpio0.0` 为 Reset，`gpio4.3/4/5` 对应 LAN2/LAN3/LAN4（低电平点亮）。P2 构建启用上述 3 颗 GPIO 灯（250ms 快闪 → 3 次快闪 → 常亮），实机确认正常；未触碰 MDIO PHY 7。

## P1：只读候选版实机验证

- 镜像：`sk-d847n-ram-readonly.img`（`140,296 B`，SHA-256 `98a468f52d3c6ce233ccf1cda4b73babdccd5d9929dec28153f463ad21fb331a`）写入 `mtd3+0x5c0000`。
- `mtd0+0x180000` 仅刷写 **1 个块（128 KiB）** 环境变量，唯一修改为 `bootcmd=zxboot` → `bootcmd=nand read 0x93000000 0x47c0000 0x40000; bootm 0x93000000; zxboot`（新 CRC32 `0x329deccb`），第 13–15 块保持全 `0xFF`。
- `GET /api/state`：`board: "skyworth_sk-d847n"`、`fingerprint_known: true`、`live: true`、`backup: true`、`env.crc_ok: true`、`env.ethaddr: "00:29:47:00:00:32"`。
- `POST /backup/boot`：`HTTP 200`，大小 `2,097,152 B`，前 `0x180000` SHA-256 与 Linux 只读备份一致（`80d42fb2...`）。
- `POST /api/upload`（`zwrt-zte-zx279133-skyworth_sk-d847n-squashfs-sysupgrade.bin`，`30,505,227 B`）：`HTTP 200`，解析出 `rootfs.ubi`（`23,986,176 / 205,520,896`）和 `kernel1`（`7,563,216 / 33,554,432`），`state: "ready"`、`can_confirm: false`。
- `POST /api/cancel`：`HTTP 200`，回到 `state: "idle"`。

## P2：写入版实刷双段拼接 SPI-NAND UBI 验证

- 仅解锁 `SK-D847N`（`BW_OFFLINE_BOARD == 3`）的 `--vendor-ram --vendor-write`（上传缓冲提至 `64 MiB`，仅放行 `kernel1`/`ubiconcat0`/`ubiconcat1`，保护区 `boot`/`others`/`parameter tags`/`usercfg`/`middleware`/`wlan` 仍在窗口外）；`SK-D840N` 保持严格锁定。
- 更新 `mtd3+0x5c0000` 为 `sk-d847n-write.img`（`150,184 B`，SHA-256 `6975bec005d7e21bd6b078406f2a63d627f85f9b3be2bd4d7e9c677b2a6a6e7c`），`mtd0` 未改动。
- 实刷 `zwrt-zte-zx279133-skyworth_sk-d847n-squashfs-sysupgrade.bin`（`30,505,227 B`，SHA-256 `110171b7c7862ed29682b57963096e0888749d56b69eae8e257f5df8441aeeff`）：
  - `POST /api/upload` → `HTTP 200`，`id=1`
  - `POST /api/confirm` → `HTTP 202`，总耗时 **45.5 秒** → `state=success phase=complete done=2/2 err=`
  - `POST /api/reboot` → `HTTP 202`

## 重启后校验

- 系统正常启动至 `ZWRT 25.12-SNAPSHOT r0-15f21c4`（`skyworth,sk-d847n`，`192.168.1.1`）。
- **`ubi0: good PEBs: 1568, bad PEBs: 0, corrupted PEBs: 0`**（证实双段 SPI-NAND 128 B OOB 写入与 Linux `spi-nand` 完全兼容）。
- `UBIFS (ubi0:1)` `rootfs_data`（161 MiB）自动初始化并正常挂载为 overlay。
- 保护区与安装槽校验：
  - `mtd0` 前 12 块（`0x0..0x180000`）：`80d42fb21459de748bfd1fedf377ba74f9c192e708964cff7d8527df80a733a6` ✅ 未改动
  - `mtd0` `bootcmd`：`nand read 0x93000000 0x47c0000 0x40000; bootm 0x93000000; zxboot` ✅ 保留完整
  - `mtd3` 前 46 块（`0x0..0x5c0000`）：`2260b5c059fdbdc43d27c7bcb5223d532efc76ba1968ae40a9887cb04698efb0` ✅ 未改动
  - `mtd3` 尾部（`0x5c0000`, `150,184 B`）：`6975bec005d7e21bd6b078406f2a63d627f85f9b3be2bd4d7e9c677b2a6a6e7c` ✅ 完整
- 回归测试：`python3 tools/ram_candidate.py` 4/4 通过，`python3 tools/release.py` 84/84 单元测试通过。
