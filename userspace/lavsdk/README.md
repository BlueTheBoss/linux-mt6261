# LavOS Application SDK (v1.0)

Lightweight C SDK for building LavOS applications targeting the MediaTek MT6261 (ARMv5TEJ, NOMMU, 4 MiB PSRAM, 128 × 160 RGB565).

## Quick Start

1. Include [`include/lavsdk.h`](include/lavsdk.h).
2. Implement a `lav_app_desc_t` descriptor with `on_enter`, `on_render`, `on_key`, `on_tick`, and `on_exit` callbacks.
3. Reuse components from `lavui_widgets.h` and multi-tap input from `lavui_textin.h` so both **Obsidian** and **Paper** themes and physical keypad focus work consistently.
4. Register built-in apps in `userspace/lavshell/src/lavshell_shell.c`, or package standalone `.bflt` tools with `tools/lavos_app_package.py`.

## Manifest Format

Compatible with `lavos-app-v1` (`docs/applications/PACKAGE_FORMAT.md`):
- `format`: `"lavos-app-v1"`
- `app_id`: lowercase reverse-DNS ID (e.g. `lavos.notes`)
- `name`, `version`, `entry`, `license`
- Optional: `sdk_version`, `app_type` (`builtin` | `native-bflt` | `script`), `memory_limit_kib` (capped at `2048` KiB on NOMMU), `storage_limit_kib`, `capabilities`

> **NOMMU note:** Declared `capabilities` are informational metadata only. The MT6261 has no MMU and no kernel-enforced memory isolation between processes.

The native `manifest.kv` parser is exposed through the LVGL-independent
[`include/lavsdk_manifest.h`](include/lavsdk_manifest.h), so host tests can
validate metadata without a GUI dependency. It rejects duplicate or unknown
keys, overlong lines and values, malformed unsigned limits, unsupported
capabilities, and unknown application types.

Run its standalone host checks with:

```sh
python3 tools/mt6261/test_lavsdk_manifest.py
```

## Host Validation

```sh
gcc -O2 -Wall -Iuserspace/lavui -Iuserspace/lavui/include -Iuserspace/lavsdk/include \
  -Ibuild/deps/lvgl-8.3.11 -DLV_CONF_INCLUDE_SIMPLE \
  userspace/lavsdk/tests/test_lavsdk.c userspace/lavsdk/src/lavsdk_manifest.c \
  userspace/lavui/src/lavui_textin.c -o build/out/test_lavsdk
./build/out/test_lavsdk
```

## Example App

See [`examples/hello_lavos/`](examples/hello_lavos/).

## Native bFLT build helper

`tools/mt6261/toolchain/lavos-cc` links source files against the installed
ARMv5TEJ NOMMU sysroot and audits the resulting bFLT. Use `-I DIR` or
`-IDIR` for project headers and `-s BYTES` to set the process stack size. For
example:

```sh
tools/mt6261/toolchain/lavos-cc -I userspace/lavshell/include -s 8192 \
  -o build/out/lavcalc-test.bflt \
  userspace/lavshell/src/lavcalc.c userspace/lavshell/tests/lavcalc_test.c
```
