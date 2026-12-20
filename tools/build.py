#!/usr/bin/env python3
"""Build the exact C validator for the host, plus an unadapted AArch64 ELF.

Use a local Zig 0.14.1 path; nothing is installed system-wide or downloaded.
The separate synthetic test DLL can NEVER be linked into the AArch64 output.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / "src" / (name + ".c") for name in
           ("uboot_probe", "mtd_concat", "hash", "json", "fdt", "layout", "package", "ubi", "flash", "env", "task", "http", "entry_gate")]
def lwip_sources(path):
    core = [path / ("core/" + x + ".c") for x in
            ("init", "def", "inet_chksum", "ip", "mem", "memp", "netif", "pbuf",
             "stats", "sys", "tcp", "tcp_in", "tcp_out", "udp", "timeouts")]
    return (core + [path / ("core/ipv4/" + x + ".c") for x in ("etharp", "icmp", "ip4", "ip4_addr")]
            + [path / "netif/ethernet.c", ROOT / "adapter/lwip/bridge.c", ROOT / "adapter/lwip/dhcpd.c"])


def main():
    default_zig = (ROOT / ".build/toolchain/zig-x86_64-windows-0.14.1/zig.exe"
                   if sys.platform == "win32"
                   else ROOT / ".build/toolchain/zig-x86_64-linux-0.14.1/zig")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", type=Path, default=default_zig)
    parser.add_argument("--board", choices=("f7005", "sg350h","sk-d840n","sk-d847n"), default="f7005",
                        help="select native adapter constants/output name")
    parser.add_argument("--host-only", action="store_true")
    parser.add_argument("--test-core", action="store_true", help="also build isolated synthetic-NAND test DLL")
    parser.add_argument("--test-net", action="store_true", help="also build the in-memory Ethernet/TCP test DLL")
    parser.add_argument("--test-service", action="store_true", help="also build the isolated native HTTP service test DLL")
    parser.add_argument("--ubsan", action="store_true", help="trap undefined behavior in HOST libraries only")
    parser.add_argument("--lwip-dir", type=Path, default=ROOT / "third_party/lwip/src",
                        help="pinned BSD lwIP source tree only; no foreign board drivers are used")
    parser.add_argument("--vendor-ram", action="store_true",
                        help="link the gate-locked read-only attach (BW_VENDOR_RAM_ENABLE=1); "
                             "default stays the unconditional hard stop")
    parser.add_argument("--vendor-write", action="store_true",
                        help="ALSO enable the measured erase/page-write/reset callbacks "
                             "(BW_VENDOR_WRITE_ENABLE=1; implies --vendor-ram; root+kernel only)")
    parser.add_argument("--f7005-base", metavar="SHA256", default="",
                        help="expected SHA256 of the F7005 read-only 0x0..0x20000 block. "
                             "Empty logs the measured value and fails closed")
    parser.add_argument("--sg350h-base", metavar="SHA256", default="",
                        help="expected SHA256 of the SG350H boot 0x0..0x20000 block. "
                             "Empty logs the measured value and fails closed")
    parser.add_argument("--f7005-write-test", action="store_true",
                        help="ALSO enable the F7005 erase/page-write path and run a single-block "
                             "erase/write/verify/erase test inside the kernel window, choosing "
                             "only an already-erased block "
                             "(BW_F7005_WRITE_TEST=1; requires --vendor-ram)")
    args = parser.parse_args()
    if args.f7005_write_test:
        parser.error("hardware writes disabled in this branch")
    if args.vendor_write and not (args.vendor_ram and args.board in ("f7005", "sg350h", "sk-d840n", "sk-d847n")):
        parser.error("hardware writes disabled for this board/mode")
    if args.vendor_ram and (args.host_only or args.f7005_base or args.sg350h_base):
        parser.error("RAM-only adapter requires a reviewed board profile, no overrides")
    zig = args.zig.resolve()
    if not zig.is_file():
        parser.error("provide --zig; no compiler was found")
    build = ROOT / ".build"
    build.mkdir(exist_ok=True)
    from boards import generate
    generate(build)
    flags = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-builtin",
             "-I" + str(ROOT / "include"), "-I" + str(ROOT / "src"), "-I" + str(build)]
    suffix = ".dll" if sys.platform == "win32" else ".so"
    fake_f7005 = hashlib.sha256(b"B" * 0x20000).hexdigest()
    fake_sg350h = hashlib.sha256(b"S" * 0x20000).hexdigest()
    host_flags = [*flags, *(["-fsanitize=undefined", "-fsanitize-trap=undefined"] if args.ubsan else [])]
    command = [str(zig), "cc", *host_flags, *map(str, SOURCES), "-shared"]
    if sys.platform != "win32":
        command += ["-fPIC"]
    subprocess.run([*command, '-DBW_BASE_F7005="' + args.f7005_base + '"',
                    '-DBW_BASE_SG350H="' + args.sg350h_base + '"',
                    "-o", str(build / ("bootweb" + suffix))], check=True)
    if args.test_core:
        subprocess.run([*command, '-DBW_TEST_BASE="' + fake_f7005 + '"',
                        '-DBW_TEST_BASE_F7005="' + fake_f7005 + '"',
                        '-DBW_TEST_BASE_SG350H="' + fake_sg350h + '"', "-o",
                        str(build / ("bootweb-test" + suffix))], check=True)
    if not args.host_only or args.test_service:
        html = (ROOT / "web/index.html").read_bytes()
        if len(html) > 32768:
            parser.error("single-file page exceeds 32 KiB")
        (build / "web.inc").write_text(
            "static const unsigned char bw_page[]={" + ",".join(map(str, html)) + "};\n",
            encoding="utf-8", newline="\n")
    if args.test_service:
        subprocess.run([*command, str(ROOT / "src/service.c"),
                        '-DBW_TEST_BASE="' + fake_f7005 + '"',
                        '-DBW_TEST_BASE_F7005="' + fake_f7005 + '"',
                        '-DBW_TEST_BASE_SG350H="' + fake_sg350h + '"',
                        "-o", str(build / ("bootweb-service-test" + suffix))], check=True)
    if not args.host_only or args.test_net:
        lwip = args.lwip_dir.resolve()
        net_sources = lwip_sources(lwip)
        if not all(p.is_file() for p in net_sources):
            parser.error("provide --lwip-dir pointing to a complete lwIP src/ directory")
    if args.test_net:
        subprocess.run([str(zig), "cc", *host_flags, "-I" + str(ROOT / "adapter/lwip"),
                        "-I" + str(lwip / "include"), *map(str, net_sources),
                        str(ROOT / "src/hash.c"), "-shared", *([] if sys.platform == "win32" else ["-fPIC"]),
                        "-o", str(build / ("bootweb-net-test" + suffix))], check=True)
    if not args.host_only:
        from boards import NAMES
        name = "offline-" + args.board
        attach = [str(ROOT / "adapter/vendor_unverified.c"), "-DBW_OFFLINE_BOARD="+str(NAMES.index(args.board))]
        entry = ROOT / "adapter/offline_entry.c"
        if args.vendor_ram:
            idx = NAMES.index(args.board)
            ram_bases = {
                "f7005": "-DBW_BASE_F7005=BW_BASE_F7005_N22",
                "sg350h": '-DBW_BASE_SG350H="2ddcc300c1116a019e66a3cff88c836002dd6c26ed37f11cd2b26607c3656b39"',
                "sk-d840n": '-DBW_BASE_D840N="d4d7a4bf90fc26cc61c76000bb272fac3113c14525ab7119c3d10fbd477231f4"',
                "sk-d847n": '-DBW_BASE_D847N="d4d7a4bf90fc26cc61c76000bb272fac3113c14525ab7119c3d10fbd477231f4"',
            }
            write_flag = 1 if (args.vendor_write and args.board in ("f7005", "sg350h", "sk-d840n", "sk-d847n")) else 0
            name = ("ram-write-" if write_flag else "ram-readonly-") + args.board
            entry = ROOT / "adapter/entry.c"
            attach = [str(ROOT / "adapter/vendor_ram.c"), f"-DBW_OFFLINE_BOARD={idx}",
                      "-DBW_VENDOR_RAM_ENABLE=1", f"-DBW_VENDOR_WRITE_ENABLE={write_flag}",
                      "-DBW_F7005_WRITE_TEST=0", ram_bases[args.board]]
        elf = build / (name + ".elf")
        link = ["-Wl,-T," + str(ROOT / "adapter/standalone.ld"), "-Wl,-e,bootweb_standalone"]
        subprocess.run([str(zig), "cc", *flags, "-target", "aarch64-freestanding-none",
                        "-ffreestanding", "-ffixed-x18", "-fno-stack-protector", "-mno-outline-atomics", "-nostdlib",
                        "-I" + str(ROOT / "adapter/lwip"), "-I" + str(lwip / "include"),
                        *map(str, net_sources),
                        *map(str, SOURCES), str(ROOT / "src/service.c"),
                        *attach, str(entry),
                        *link, "-o", str(elf)], check=True)
        subprocess.run([str(zig), "objcopy", "--output-target", "binary", str(elf),
                        str(build / (name + ".bin"))], check=True)
    if args.vendor_ram and args.vendor_write:
        print(f"{args.board} write-enabled build (protected partitions locked).")
    elif args.vendor_ram:
        print(f"{args.board} read-only RAM candidate, untested.")
    else:
        print("Offline build complete. Hardware adapter locked.")

if __name__ == "__main__":
    main()
