# SK-D847N 实机只读验证

通过 WLAN 访问 192.168.1.1。SSH 报告 skyworth,sk-d847n，Linux 7.3.9 aarch64，ZWRT 构建 r0-15f21c4。全程无重启、无闪存写入、无配置更改。已关闭 SSH 复用连接。未保存密码、分区原文或 EEPROM 内容。

## Linux 运行态与固件

- Winbond SPI NAND 256 MiB。擦除块 128 KiB，页 2048 B，OOB 128 B。9 个物理分区和合并卷符合机型配置。UBI 两段合计 196 MiB（32 + 164），报告 1568 个好块、0 个坏块、0 个损坏块。检查后所有分区 ECC 失败计数均为 0。
- boot、others、kernel1 分别两次读回一致。others 末尾 256 KiB 全为 0xFF。设备端 BusyBox 预检通过，未授予写入权限。
- 两份全片备份的 boot 均与实机仅在第 12 号块有差异（从 0 编号）。前 1536 KiB 启动代码仅命中 D847N。完整快照不匹配，不能把它当成已经验证的运行时 ABI。
- FIT 起点为 480 字节，配置为 conf@133，内嵌设备树分区和拼接检查通过。实机 FIT 与本地 SK-D847N/build/zwrt-zxboot-ubi 下 sysupgrade.bin 的内核 FIT 摘要一致。只读 rootfs 前 22937600 字节与同一包的 root 摘要一致。未比较可写 overlay。

## MT7916 校准数据

本机 Web 服务通过 SSH 双读 Boot 和 4 MiB WLAN，写入确认及非备份分区下载被拒绝。WLAN 与两份整片备份按路径排序的第 2 份（目录尾号 FC24）在偏移 88 MiB 的内容一致。另一份不匹配，不应互换校准数据。

启动日志中驱动先报告 EEPROM 加载失败，随后系统从 wlan 提取 4096 字节的校准文件。运行中的 phy0 和 phy1 读取到的 EEPROM 均为 4096 字节，两个摘要与提取文件相同。此项验证数据一致性，未测试射频性能。

## 仍待验证

当前通过无线网络连接，4 个 LAN 口采样时均未连接。未验证新 BootWeb 在 U-Boot 阶段的以太网、DHCP、按键、启动回退或真实刷写。本次未安装任何镜像。

[检查记录](sk-d847n-live.txt) · [回归测试](sk-d847n-tests.txt)
