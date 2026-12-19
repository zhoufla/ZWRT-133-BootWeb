# SK-D840N 只读验证

通过 Wi-Fi 连接 192.168.10.1。LuCI、SSH 和设备树确认设备为 Skyworth SK-D840N，Linux 7.3.9，ZWRT r0-291d625。未重启、未刷写、未更改网络和启动配置。测试结束后关闭 SSH 复用会话。

## 通过的检查

- UNIM SPI NAND，256 MiB，页 2048 B，擦除块 128 KiB，OOB 128 B。9 个物理分区及拼接卷均与机型配置一致。UBI 共 32 + 164 MiB，1568 个可用物理好块（含保留块），坏块和损坏块均为 0。检查结束时系统报告所有分区 ECC 失败为 0，boot 与 usercfg 的已纠正计数分别为 30、3。
- boot、others、kernel1 分别完成两次读取及摘要比对。others 末尾 256 KiB 全为 0xFF。设备端 BusyBox 预检通过，未授予写权限。
- kernel1 内 FIT 起点为 480 字节，默认配置 conf@133。C 校验器核验了镜像引用、设备树兼容标识、分区几何、只读标记及双段拼接关系。
- boot 与 pre-sysupgrade 备份仅第 12 号擦除块（从 0 计）不同，位于环境区。前 1536 KiB 一致。代码摘要仅匹配 D840N，未匹配 D847N 或 SG350H。识别结果不代表运行时 ABI 已验证。
- 电脑本地 Web 服务通过 SSH 双读 boot 和 wlan。4 MiB WLAN 分区与原始 mtd7_wlan.bin 的 SHA256 完全一致。确认写入及请求非备份分区均被拒绝。未保存分区原始内容。

## 验证边界

当前验证为运行中的 Linux 系统和电脑上的只读网页。没有进入原生 BootWeb，未验收新版 U-Boot 网络、Reset、DHCP、真实跨段刷写或回退。该设备是当前无线网关，请保留正常启动路径。

[只读检查记录](sk-d840n-live.txt) · [回归测试](sk-d840n-tests.txt)
