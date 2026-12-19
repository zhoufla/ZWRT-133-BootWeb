# ZWRT-133-BootWeb 离线开发版

**请勿刷机。** 当前可在 Linux 或 WSL 上运行 Web 恢复模拟、检查升级包、验证 UBI 拼接和模拟安装回滚。四款 ARM64 uImage 是离线构建产物。入口调用未验证平台适配器时会返回失败，无法在光猫上提供网页或 DHCP。硬件写入不接受配置解锁。

## 只读真机工具

已验证 [SG350H 的 Linux 只读检查](reports/SG350H-验证.md)。服务只绑定电脑回环地址，设备端需要已核实的 SSH 主机密钥和已获授权的非交互登录。设置 BOOTWEB_HOSTS 为该设备独立的 known_hosts 文件路径。默认目标为 192.168.1.1。先按下文完成构建。

    python3 tools/live_board.py sg350h
    python3 tools/test_live_web.py sg350h
    python3 tools/serve_demo.py --layout sg350h --linux-readonly

此模式不会向设备上传固件。网页读取真实只读分区，设备身份或几何不匹配、坏块、ECC 错误或摘要不一致均拒绝下载。备份含设备私密信息，请勿公开。设备 BusyBox 环境下执行 sh zwrt-bootweb-ctl.sh check 可直接检查分区，无需 Python。该命令检查槽位是否为空，不能证明适合写入。

## F7005 N22 实验产物

执行 python3 tools/ram_candidate.py 生成 dist/experimental 下单独的 RAM 候选版。它只编入上游 F7005 的读路径，要求 N22 指纹，写入、擦除、重启均锁定。它仍依赖历史板级常量，尚未完成动态 ABI 适配和真机 RAM 启动验证。不要在设备上安装此镜像。原有恢复环境和实验产物必须分别验收。

## 构建与复验

在 x86_64 Linux 上安装 Python 3、curl 和 tar。在仓库根目录运行以下命令。首次获取 Zig 需要网络，也可按 tools/dependencies.lock.json 预置 .build/toolchain/zig-x86_64-linux-0.14.1/zig 及配套库。仓库含 lwIP 2.2.0 所需源码。

    bash tools/get-zig.sh
    python3 tools/release.py
    (cd dist && sha256sum -c SHA256SUMS)

构建会校验编译器和 lwIP，生成四款镜像和校验文件，运行带 UBSan 的主机测试。仅在全部步骤成功后使用本轮产物。GitHub Actions 的 offline.yml 还会重编译并比较裸二进制。上游文档、旧报告和历史硬件源码仅供追溯，不适用于本分支。

## 本机网页

    python3 tools/serve_demo.py --layout sg350h --simulate-writes

打开 http://127.0.0.1:8088 ，选择对应机型的 sysupgrade.bin，检查校验摘要后确认，等待模拟读回完成。省略 --simulate-writes 可只校验。默认模拟使用合成数据，下载的备份不能用于真机。结束后按 Ctrl+C，内存状态随进程释放。DHCP 测试使用内存以太网帧，不占用电脑网卡。设计网段为 192.168.113.0/24，服务地址 .1，地址池 .100 到 .110，租期 3600 秒，不通告默认网关。

| --layout | 内核起点与容量（MiB） | UBI 起点与容量（MiB） |
|---|---|---|
| f7005 | 7 + 16 | 23 + 233 |
| sg350h | 34 + 32 | 2 + 32，76 + 179 |
| sk-d840n | 34 + 32 | 2 + 32，92 + 164 |
| sk-d847n | 34 + 32 | 2 + 32，92 + 164 |

双段 UBI 在 C 内核使用 0x10000000 作为虚拟起点，实际操作前映射到物理段。此值不能作物理写入地址。检查 CONTROL、固件元数据、FIT 兼容性与包完整性不等同于验证发布者身份。

## 离线工具

    python3 tools/web_replay.py sg350h /path/to/sysupgrade.bin
    python3 tools/backup_check.py /mnt/f/Documents/光猫
    ./zwrt-bootweb-ctl.sh check sg350h dist/zwrt-bootweb-sg350h.img
    ./zwrt-bootweb-ctl.sh simulate sg350h dist/zwrt-bootweb-sg350h.img

web_replay 通过本机 HTTP 上传并确认。backup_check 只读取原目录结构的创维和 SG350H 备份，检查已知 Boot 摘要并报告 others 尾部状态。check 检查镜像、机型和模拟槽，simulate 在内存保存环境、安装、读回、回滚并比较原状态。install 和 rollback 的真机命令均拒绝执行。模拟环境标记不包含真实启动命令。

## 新机型接入与验收

1. boards/schema.json 定义字段。更改 JSON 后运行 python3 tools/device_ctl.py 更新设备端预检，再运行全套测试。先核对独立备份、DTS、擦除块和保护范围，在 boards 增加 JSON。同步审核 tools/boards.py 的标识和几何白名单、布局枚举、host/core.py、服务端名称及 Web 文案。
2. 复核 src/mtd_concat.c、src/flash.c、host/simulator.py 的物理边界和受保护区。用异机固件、坏块、跨段写入和回滚失败测试拒绝路径。新布局不能只靠 JSON 获得写权限。
3. 真机前先核实启动环境、网口、内存、ECC、坏块、看门狗及正常启动回退。快照识别不代表已完成动态 ABI 适配。两款创维的首块相同，必须区分完整镜像。
4. F7005MV3 需复验网络、升级与启动。SG350H 需复验 Reset、跨段升级和 overlay 容量。创维两款需先核实网口、Reset、MTD 和 PHY LED，并比较无线校准区。四款均需验证断电重启和回滚。上述事项不在本次实机操作范围内。

项目沿用上游 GPL-2.0-only，lwIP 的许可证见 third_party/lwip/COPYING。

### SK-D840N 实机检查

见 [SK-D840N 验证报告](reports/SK-D840N-验证.md)。可通过 BOOTWEB_HOST 指定 IPv4 地址，通过 BOOTWEB_SOCKET 指定已验证目标的 OpenSSH 复用套接字。仅使用本人控制、对应当前设备的会话和 BOOTWEB_HOSTS 文件。工具不保存登录密码。tools/live_board.py 将完整快照和环境区之前的启动代码分开核验，后者只作为识别证据。

### SK-D847N 无线校准核验

查看 [SK-D847N 实机报告](reports/SK-D847N-验证.md)。在仓库根目录按上文设置已验证的 SSH 连接，运行 python3 -m tools.check_wlan sk-d847n /mnt/f/Documents/光猫/SK-D847N 。工具要求恰好一份全片备份中的 WLAN 区域与实机一致，并核对提取文件和两个 PHY 的 EEPROM。若调试文件不可读，检查会停止，不会改变挂载或权限。对于 sk-d840n，只比对独立 WLAN 备份。
