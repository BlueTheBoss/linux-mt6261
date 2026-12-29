# LavOS Stage 5 Implementation — Native Applications & SDK

> **Prototype inventory, not a completion claim.** This record originated on
> the now-consolidated `stage4/gui` branch. The ten app interfaces and SDK
> prototypes are present in canonical `main`, but the full functional contract
> is still open. Current acceptance gates are in
> [`product/APP_ACCEPTANCE_MATRIX.json`](product/APP_ACCEPTANCE_MATRIX.json).

- **Canonical branch**: `main` (the original `stage4/gui` branch was consolidated)
- **SDK version**: `1.0` (`userspace/lavsdk/`)
- **Packager**: `tools/lavpkg.py` (`lavos-app-v1` manifest validation & deterministic `.lavpkg` archives)
- **Runtime model**: Single shared `LavShell` LVGL process (`lav_app_desc_t` registry, up to 16 apps). Zero LVGL/font duplication in 4 MiB NOMMU PSRAM.

## Built-in Application Matrix (10 Apps)

| App | ID | Key Functionality | Status |
|---|---|---|---|
| **Files** | `lavos.files` | POSIX browser, folder icons, no `..` at `/`, mono viewer, scrollbar | `EMULATOR_VALIDATED` (binary included in guest) / `HOST_VALIDATED` |
| **Terminal** | `lavos.terminal` | `vfork()`+`execve()` + pipe to `/bin/sh`, mono input, single mode hint | `HOST_VALIDATED` |
| **System** | `lavos.system` | `MemAvailable` + `MemFree`, uptime formatting, kernel release, env badge | `HOST_VALIDATED` |
| **Settings** | `lavos.settings` | Hierarchy (`Appearance`, `Display`, `Storage`, `System`, `Developer`, `About`) | `HOST_VALIDATED` |
| **Procs** | `lavos.processes` | `/proc/<pid>/comm` list, safe `SIGTERM` confirm dialog (protects PID 1) | `HOST_VALIDATED` |
| **Notes** | `lavos.notes` | Proportional `Montserrat 10`, cursor, single mode hint, save/load, discard confirm | `HOST_VALIDATED` |
| **Calc** | `lavos.calc` | Bounded fixed-point parser; host-tested eight-result history and checked memory primitives | `IN_PROGRESS`; visible history/memory controls and native GUI acceptance remain open |
| **Packages** | `lavos.packages` | Scans `/apps/*/manifest.kv` using `lavsdk_manifest_parse_kv()`, info view | `HOST_VALIDATED` |
| **Music** | `lavos.music` | Brutalist player UI + decoupled stub (`AUDIO HW PENDING` honest state) | `HOST_VALIDATED` |
| **Clock** | `lavos.clock` | Live clock + monotonic stopwatch (`START`/`PAUSE`/`RESET`) | `HOST_VALIDATED` |

## SDK & Packaging Verification

- `build/out/test_lavsdk`: **ALL PASS** (`test_manifest_valid`, `test_manifest_rejects_traversal`, `test_manifest_rejects_over_budget`, `test_multitap_textin`).
- `tools/lavpkg.py validate userspace/lavsdk/examples/hello_lavos/manifest.kv`: **valid: true**.
- `tools/lavpkg.py pack userspace/lavsdk/examples/hello_lavos -o build/out/hello_lavos.lavpkg`: **10,240 bytes**, SHA-256 `aa7098b0d71ce12450e96be56ff6daea4e3d4e1ba8f8907311c9b501e73128c4`.
- **NOMMU Security Honesty**: Manifest `capabilities` are informational declarations only; MT6261 has no MMU and cannot enforce per-app memory isolation.

## Developer Commands (fish)

```fish
# Validate a manifest
python3 tools/lavpkg.py validate userspace/lavsdk/examples/hello_lavos/manifest.kv

# Package an application
python3 tools/lavpkg.py pack userspace/lavsdk/examples/hello_lavos -o build/out/hello_lavos.lavpkg

# Run SDK host unit tests
./build/out/test_lavsdk
```
