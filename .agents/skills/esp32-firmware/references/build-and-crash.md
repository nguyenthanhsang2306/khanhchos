# Offline ESP-IDF build and failure analysis

## Build record

Inspect build hooks before execution. Use the existing SDK environment and
configured target. Compare `CONFIG_IDF_TARGET`, board definition, memory bus
mode, USB console and partition selection. Preserve existing build evidence.
For a configured project, choose applicable commands below and stop on error.

```text
idf.py -B build_check partition-table
idf.py -B build_check build
idf.py -B build_check size
idf.py -B build_check size-components
idf.py -B build_check size-files
```

For PlatformIO use `pio run -e camera` only if `camera` is the verified
environment and its default targets exclude upload. Check `board_build.partitions`
against the emitted table. For Arduino use the installed board profile and
compile-only action. Keep the exact ELF, map, binary, generated configuration
and partition table together. Diff IRAM, DRAM and flash by component before
trading diagnostics for size. Record largest eligible free block at runtime.

## Partition review

Illustrative CSV fragment for an OTA design, never a board-ready layout.

```csv
# Name,Type,SubType,Offset,Size,Flags
nvs,data,nvs,,0x6000,
otadata,data,ota,,0x2000,
app0,app,ota_0,,0x180000,
app1,app,ota_1,,0x180000,
```

1. Resolve the selected table filename and offset from effective config.
   Use generated offsets for blank fields. Include bootloader/table reserve,
   target alignment, PHY, encrypted data, filesystem and crash storage needs.
2. Sort half-open ranges by start. Require previous end <= next start and
   final end <= confirmed flash capacity. Check alignment against SDK output.
3. Each example slot holds 1,572,864 bytes. A 1,500,000-byte final image
   leaves 72,864 bytes before additional policy reserves. Include signing
   overhead and growth budget. Verify rollback slot and OTA metadata.
4. Diff old ranges against new. Stop on possible NVS, key or user-data loss.
   Keep migration, backup and recovery plans separate from a build.

## Crash decision tree

- Capture reset reason, first panic, task/core, PC, register dump and full
  backtrace before reset loops. Isolate brownout from software exceptions.
- Match the boot ELF digest and build ID to the archived ELF. Without a
  match, report raw addresses and request the matching symbols. Never use
  a convenient rebuild as proof of source locations.
- For PC:SP pairs decode the PCs only. Example for a matching S3 toolchain
  and two illustrative addresses follows. Use the installed target prefix.

```text
xtensa-esp32s3-elf-addr2line -pfiaC -e build_check/app.elf 0x42001234 0x42002340
idf.py -B build_check coredump-info -c core.bin
```

Inspect saved dumps locally for the faulting task, stack watermark, other
blocked tasks and locks. Validate dump format and integrity. Trace the first
application frame and check pointer lifetime, stack canary, watchdog progress
or queue starvation against a known-good trace. A panic label alone is weak
evidence. Avoid publishing RAM contents.

With installed support for the selected chip, `idf.py -B build_check qemu monitor`
can test a bounded boot or parser scenario. Use isolated emulator state,
a timeout and expected banner. Record unsupported devices and skipped paths.

Sources for workflow concepts — REPO-10 build, partition table, QEMU, decode
crash, coredump and size analysis (MIT).
