# OPT-04 — Kernel Execute In Place (XIP) Research (`S3-20`)

Date: 2026-12-27  
Status: **`SOURCE_SUPPORTED`** (exact ELF section budget measured from live `minimal-recovery` `vmlinux`).

## Exact Section-by-Section Memory Budget (`minimal-recovery`)

Measured directly via `arm-none-eabi-size -A build/out/mt6261-stage0-3-minimal-recovery/vmlinux`:

| Section | Size (B) | Placement | XIP Eligible? |
|---|---:|---|---|
| `.head.text` | `296` | `0x00008000` | Yes (entry stub) |
| **`.text`** | **`1,113,856`** | `0x00008120` | **Yes** |
| **`.rodata`** | **`266,288`** | `0x00119000` | **Yes** |
| `__bug_table` / `__param` / `__modver` | `12,240` | `0x0015a000` | Yes (read-only) |
| `.ARM.unwind_idx` + `.ARM.unwind_tab` | `46,964` | `0x0015cf00` | Yes (read-only) |
| `.vectors` + `.stubs` | `716` | `0x00000000` / `0x1000` | No (must be RAM) |
| `.init.text` + `.init.data` | `83,088` | `0x00169210` | Partial (freed after boot in RAM; stays in NOR if XIP) |
| **`.data`** | **`67,936`** | `0x0017e000` | **No (copied NOR → PSRAM)** |
| **`.bss`** | **`90,904`** | `0x0018e960` | **No (zeroed in PSRAM)** |

### Net Impact Summary
- **Total read-only XIP-eligible (`.text` + `.rodata` + tables):** **`~1,439,700` B (`~1.37 MiB`)**.
- **Required writable PSRAM (`.data` + `.bss`):** **`158,840` B (`155.1 KiB`)**.
- **NOR slot fit:** `0x00A000..0x1FC000` holds **`2,039,808` B** (`1.95 MiB`), so the entire kernel + initial `.data` copy fits comfortably inside the verified persistent NOR slot **with ~440 KiB headroom**.
- **Estimated PSRAM gain:** freeing `~1.37 MiB` of kernel text/rodata raises `MemAvailable` from **`~1.44 MiB` → `~2.8 MiB`** (nearly **2×** usable RAM for Stage 4!).
- **Performance requirement:** XIP from uncached SPI NOR is slower than PSRAM execution; pairing XIP with the verified AHB NOR cache region (`OPT-02`: `MPU_RSTART(1)=0x10000180`, `MPU_REND(1)=0x10200000`, `CACHE_OP=3`, `CACHE_CON|=0x0D`) is essential for good runtime speed.

## Configuration B Actual Guest Measurement (`EMULATOR_VALIDATED`, 2026-12-27)

- **Patch:** `patches/0043-arm-mt6261-allow-xip-kernel-lds.patch`
- **Artifact:** `build/out/virt-only/mt6261-xip-b/arch/arm/boot/xipImage` (`1,596,172` B, SHA-256 `402061b0a050048a46998761ed69b7e2c7f9e82d5512e76bd77153c69a1340de`)
- **Evidence JSON:** [config-b-xip-measured.json](../evidence/optimization/config-b-xip-measured.json)

| Metric | Config A (RAM-copy) | Config B (NOR XIP `0x1000A5B0`) | Measured Delta |
|---|---:|---:|---:|
| Kernel RAM residency | `1,690,744` B (`1.61 MiB`) | **`171,128` B (`167.1 KiB`)** | **`-1,519,616` B (`-89.9%`)** |
| **`MemTotal`** | `2,400 KiB` | **`3,808 KiB`** (`952` pages) | **`+1,408 KiB` (`+58.7%`)** |
| **`MemFree`** | `1,660 KiB` | **`3,012 KiB`** (`753` pages) | **`+1,352 KiB` (`+81.4%`)** |
| Instruction fetch range | `0x00008000..` (PSRAM) | **`0x1000A5B0..0x1016A798` (NOR)** | `nor_pc_confirmed: true` |
| Reached `lavos# `? | Yes | **Yes (`70,005,920` insts, 0 faults)** | Verified |
