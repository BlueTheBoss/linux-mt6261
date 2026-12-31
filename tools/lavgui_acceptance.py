#!/usr/bin/env python3
"""Unified Stage 4-5 acceptance runner for LavOS (MT6261 GUI, Apps, and SDK).

Produces structured evidence under build/out/acceptance-gui/:
  - report.json
  - report.md
  - measurements.csv

Never claims physical hardware verification; distinguishes HOST_VALIDATED,
EMULATOR_VALIDATED, and HARDWARE_PENDING honestly.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "build" / "out"
ACCEPT_DIR = OUT_DIR / "acceptance-gui"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd: list[str], cwd: Path = ROOT, timeout: int = 120) -> tuple[int, str]:
    try:
        res = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout
        )
        return res.returncode, (res.stdout + res.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, f"TIMEOUT after {timeout}s"


def git_rev() -> str:
    rc, out = run_cmd(["git", "rev-parse", "--short", "HEAD"])
    return out.strip() if rc == 0 else "unknown"


def check_item(
    req_id: str,
    test_id: str,
    env: str,
    status: str,
    detail: str,
    measurements: dict | None = None,
    artifact: str = "",
) -> dict:
    return {
        "requirement": req_id,
        "test": test_id,
        "source_revision": git_rev(),
        "environment": env,
        "status": status,
        "detail": detail,
        "artifact": artifact,
        "measurements": measurements or {},
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="LavOS Stage 4-5 acceptance runner")
    parser.add_argument("--with-lavemu", action="store_true", help="Run native LavEmu guest check if Image exists")
    parser.add_argument("--instructions", type=int, default=100_000_000, help="LavEmu instruction budget")
    parser.add_argument(
        "--gui-build-dir",
        type=Path,
        default=ROOT / "build/out/mt6261-lavos-gui-dev",
        help="Build directory used by make gui-image",
    )
    parser.add_argument(
        "--gui-userspace-dir",
        type=Path,
        default=None,
        help="GUI userspace output directory (defaults to <gui-build-dir>/gui-userspace)",
    )
    args = parser.parse_args()

    gui_build_dir = args.gui_build_dir.resolve()
    gui_userspace_dir = (args.gui_userspace_dir or gui_build_dir / "gui-userspace").resolve()

    ACCEPT_DIR.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    csv_rows: list[dict] = []

    bflt_path = gui_userspace_dir / "lavshell.bflt"
    pic_bflt_path = OUT_DIR / "lavshell-pic-xip.bflt"
    headless_path = OUT_DIR / "lavshell-headless"
    sim_path = OUT_DIR / "lavshell-sim"
    sdk_test_path = OUT_DIR / "test_lavsdk"
    kernel_img = gui_build_dir / "arch" / "arm" / "boot" / "Image"
    shots_dir = OUT_DIR / "shots"

    # GUI-01: Current-source build artifacts exist & hashes recorded.
    if all(p.is_file() for p in (bflt_path, pic_bflt_path, headless_path, sim_path)):
        bflt_sha = sha256_file(bflt_path)
        pic_bflt_sha = sha256_file(pic_bflt_path)
        headless_sha = sha256_file(headless_path)
        sim_sha = sha256_file(sim_path)
        results.append(check_item(
            "GUI-01", "reproducible_build_artifacts", "HOST", "PASS",
            f"lavshell.bflt={bflt_path.stat().st_size}B sha256={bflt_sha}; "
            f"lavshell-pic-xip.bflt={pic_bflt_path.stat().st_size}B sha256={pic_bflt_sha}; "
            f"headless={headless_path.stat().st_size}B sha256={headless_sha}; "
            f"sim={sim_path.stat().st_size}B sha256={sim_sha}",
            {
                "bflt_bytes": bflt_path.stat().st_size,
                "bflt_sha256": bflt_sha,
                "pic_xip_bflt_bytes": pic_bflt_path.stat().st_size,
                "pic_xip_bflt_sha256": pic_bflt_sha,
                "headless_bytes": headless_path.stat().st_size,
                "headless_sha256": headless_sha,
                "sim_bytes": sim_path.stat().st_size,
                "sim_sha256": sim_sha,
            },
            str(bflt_path.relative_to(ROOT)),
        ))
        csv_rows.append({"metric": "lavshell_bflt_bytes", "value": bflt_path.stat().st_size, "unit": "bytes", "env": "BUILD"})
    else:
        missing = [str(p.relative_to(ROOT)) for p in (bflt_path, pic_bflt_path, headless_path, sim_path) if not p.is_file()]
        results.append(check_item(
            "GUI-01", "reproducible_build_artifacts", "HOST", "FAIL",
            "Missing current-source artifacts: " + ", ".join(missing),
            artifact=str(gui_userspace_dir.relative_to(ROOT)),
        ))

    # GUI-02: bFLT audit
    if bflt_path.is_file():
        rc, out = run_cmd([
            sys.executable, str(ROOT / "tools/mt6261/audit_bflt.py"),
            str(bflt_path), "--max-ram-bytes", "1048576", "--min-stack-bytes", "16384"
        ])
        if rc == 0:
            data = json.loads(out)
            results.append(check_item(
                "GUI-02", "bflt_architecture_audit", "HOST",
                "PASS" if data.get("passed") else "FAIL",
                f"text={data.get('text_size')}B data={data.get('data_size')}B bss={data.get('bss_size')}B est_ram={data.get('estimated_ram_bytes')}B relocs={data.get('reloc_count')}",
                {k: data.get(k) for k in ("text_size", "data_size", "bss_size", "stack_size", "estimated_ram_bytes", "reloc_count")},
                str(bflt_path.relative_to(ROOT)),
            ))
            for k in ("text_size", "data_size", "bss_size", "stack_size", "estimated_ram_bytes", "reloc_count"):
                csv_rows.append({"metric": f"lavshell_{k}", "value": data.get(k), "unit": "bytes" if k != "reloc_count" else "count", "env": "BUILD"})
        else:
            results.append(check_item("GUI-02", "bflt_architecture_audit", "HOST", "FAIL", out[:300]))
    else:
        results.append(check_item("GUI-02", "bflt_architecture_audit", "HOST", "SKIPPED", "lavshell.bflt missing"))

    # GUI-02: The separately built PIC/GOTPIC shell must also pass the bFLT audit.
    if pic_bflt_path.is_file():
        rc, out = run_cmd([
            sys.executable, str(ROOT / "tools/mt6261/audit_bflt.py"),
            str(pic_bflt_path), "--max-ram-bytes", "1048576", "--min-stack-bytes", "16384"
        ])
        if rc == 0:
            data = json.loads(out)
            gotpic = "GOTPIC" in data.get("flags_decoded", [])
            results.append(check_item(
                "GUI-02", "bflt_pic_xip_architecture_audit", "HOST",
                "PASS" if data.get("passed") and gotpic else "FAIL",
                f"gotpic={gotpic} text={data.get('text_size')}B ram_mapping={data.get('nommu_private_mapping', {}).get('page_aligned_mmap_bytes')}B relocs={data.get('reloc_count')}",
                {
                    "file_size": data.get("file_size"),
                    "sha256": data.get("sha256"),
                    "flags_decoded": data.get("flags_decoded"),
                    "page_aligned_mmap_bytes": data.get("nommu_private_mapping", {}).get("page_aligned_mmap_bytes"),
                    "reloc_count": data.get("reloc_count"),
                    "hardware_verified": False,
                },
                str(pic_bflt_path.relative_to(ROOT)),
            ))
        else:
            results.append(check_item("GUI-02", "bflt_pic_xip_architecture_audit", "HOST", "FAIL", out[:300], artifact=str(pic_bflt_path.relative_to(ROOT))))
    else:
        results.append(check_item("GUI-02", "bflt_pic_xip_architecture_audit", "HOST", "FAIL", f"Missing {pic_bflt_path.relative_to(ROOT)}"))

    # GUI-04, GUI-05, GUI-07, GUI-08, GUI-12: Headless rendering & dirty-rect test
    if headless_path.is_file():
        shots_dir.mkdir(parents=True, exist_ok=True)
        # The output directory is generated evidence; remove prior PPMs so
        # stale screenshots cannot satisfy this run's completeness check.
        for stale in shots_dir.glob("*.ppm"):
            stale.unlink()
        rc, out = run_cmd([str(headless_path), "--shots", str(shots_dir)])
        focus_bytes = None
        init_bytes = None
        for line in out.splitlines():
            if "init flushes=" in line:
                for tok in line.split():
                    if tok.startswith("bytes="):
                        init_bytes = int(tok.split("=")[1])
            if "focus_move flushes=" in line:
                for tok in line.split():
                    if tok.startswith("bytes="):
                        focus_bytes = int(tok.split("=")[1])
        theme_screens = (
            "home", "launcher", "lock", "quick-settings", "notifications",
            "power-menu", "error", "system", "files", "settings", "notes",
            "terminal", "processes", "calc", "packages", "music", "clock",
        )
        expected_shots = {
            f"{theme}-{screen}.ppm"
            for theme in ("obsidian", "paper") for screen in theme_screens
        }
        actual_shots = {path.name for path in shots_dir.glob("*.ppm")}
        missing_shots = sorted(expected_shots - actual_shots)
        ppm_count = len(actual_shots)
        results.append(check_item(
            "GUI-04", "headless_rgb565_screenshots", "HOST_SIM",
            "PASS" if rc == 0 and not missing_shots and actual_shots == expected_shots else "FAIL",
            f"Captured {ppm_count} native 128x160 PPM screens; missing={missing_shots}",
            {"ppm_count": ppm_count, "expected_count": len(expected_shots),
             "missing": missing_shots, "init_bytes": init_bytes},
        ))
        if focus_bytes is not None and init_bytes:
            reduction = round((1.0 - (focus_bytes / init_bytes)) * 100.0, 1)
            results.append(check_item(
                "GUI-12", "dirty_rect_focus_move_efficiency", "HOST_SIM",
                "PASS" if focus_bytes < init_bytes else "FAIL",
                f"init={init_bytes}B, focus_move={focus_bytes}B ({reduction}% reduction)",
                {"init_bytes": init_bytes, "focus_move_bytes": focus_bytes, "reduction_pct": reduction},
            ))
            csv_rows.append({"metric": "headless_init_bytes", "value": init_bytes, "unit": "bytes", "env": "HEADLESS"})
            csv_rows.append({"metric": "headless_focus_move_bytes", "value": focus_bytes, "unit": "bytes", "env": "HEADLESS"})
            csv_rows.append({"metric": "dirty_rect_reduction_pct", "value": reduction, "unit": "pct", "env": "HEADLESS"})
        # Theme parity check: Obsidian vs Paper PPMs must differ significantly
        obs = shots_dir / "obsidian-home.ppm"
        pap = shots_dir / "paper-home.ppm"
        if obs.is_file() and pap.is_file() and obs.read_bytes() != pap.read_bytes():
            results.append(check_item("GUI-07", "theme_parity_obsidian_vs_paper", "HOST_SIM", "PASS", "Obsidian and Paper home PPMs differ as expected"))
        else:
            results.append(check_item("GUI-07", "theme_parity_obsidian_vs_paper", "HOST_SIM", "FAIL", "Obsidian and Paper PPMs missing or identical"))
    else:
        results.append(check_item("GUI-04", "headless_rgb565_screenshots", "HOST_SIM", "SKIPPED", "lavshell-headless missing"))

    # GUI-09 & APP-13: SDK manifest & multi-tap unit tests
    if sdk_test_path.is_file():
        rc, out = run_cmd([str(sdk_test_path)])
        results.append(check_item(
            "GUI-09", "multitap_text_input_and_manifest_tests", "HOST",
            "PASS" if rc == 0 else "FAIL",
            out.replace("\n", " | ")[:240],
        ))
    else:
        results.append(check_item("GUI-09", "multitap_text_input_and_manifest_tests", "HOST", "SKIPPED", "test_lavsdk missing"))

    # GUI-03: Native Linux guest execution inside LavEmu
    if args.with_lavemu and kernel_img.is_file():
        guest_ppm = ACCEPT_DIR / "lavemu-lcd.ppm"
        rc, out = run_cmd([
            sys.executable, "-m", "emulator.lavemu", "direct-image",
            str(kernel_img),
            "--execution-profile", "accelerated",
            "--instructions", str(args.instructions),
            "--lcd-panel", "st7735s",
            "--lcd-ppm", str(guest_ppm),
            "--allow-upll-word-access",
            "--rtc-profile", "synthetic-progressing",
        ], timeout=180)
        (ACCEPT_DIR / "lavemu-run.log").write_text(out, encoding="utf-8")
        try:
            guest = json.loads(out)
        except json.JSONDecodeError:
            guest = {}
        reached_init = guest.get("trace_checkpoint_name") == "init execution attempt"
        lcd = guest.get("virtual_lcd") if isinstance(guest.get("virtual_lcd"), dict) else {}
        rendered = bool(lcd.get("display_on")) and lcd.get("pixel_overflow") == 0
        status = "PASS" if rc == 0 and guest_ppm.is_file() and reached_init and rendered else "FAIL"
        results.append(check_item(
            "GUI-03", "lavemu_native_linux_lvgl_boot", "EMULATOR", status,
            f"rc={rc} init_attempt={reached_init} lcd_display_on={lcd.get('display_on')} "
            f"pixel_overflow={lcd.get('pixel_overflow')} ppm_exists={guest_ppm.is_file()} "
            f"kernel_sha256={sha256_file(kernel_img)}",
            {
                "kernel_bytes": kernel_img.stat().st_size,
                "kernel_sha256": sha256_file(kernel_img),
                "instruction_budget": args.instructions,
                "instruction_count": guest.get("instruction_count"),
                "trace_checkpoint_name": guest.get("trace_checkpoint_name"),
                "lcd_display_on": lcd.get("display_on"),
                "pixel_overflow": lcd.get("pixel_overflow"),
                "ramwr_start_count": lcd.get("ramwr_start_count"),
                "guest_ppm": guest_ppm.is_file(),
                "guest_ppm_sha256": sha256_file(guest_ppm) if guest_ppm.is_file() else None,
                "hardware_verified": False,
            },
            str(kernel_img.relative_to(ROOT)),
        ))
    else:
        results.append(check_item(
            "GUI-03", "lavemu_native_linux_lvgl_boot", "EMULATOR",
            "SKIPPED" if not args.with_lavemu else "BLOCKED",
            f"Pass --with-lavemu after building {kernel_img.relative_to(ROOT)}",
        ))

    # Honest physical hardware pending gate
    results.append(check_item(
        "INT-03", "physical_hardware_gui_acceptance", "PHYSICAL", "HARDWARE_PENDING",
        "Deferred until Codex Stage 0-3 canonical acceptance & owner authorization.",
    ))

    # Write report.json
    summary = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    report = {
        "source_revision": git_rev(),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": summary,
        "results": results,
    }
    (ACCEPT_DIR / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Write measurements.csv
    if csv_rows:
        with (ACCEPT_DIR / "measurements.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["metric", "value", "unit", "env"])
            w.writeheader()
            w.writerows(csv_rows)

    # Write report.md
    md_lines = [
        "# LavOS Stage 4–5 Acceptance Report",
        "",
        f"- Revision: `{report['source_revision']}`",
        f"- Generated: `{report['generated_at']}`",
        f"- Summary: `{summary}`",
        "",
        "| Req | Test | Env | Status | Detail |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        md_lines.append(f"| `{r['requirement']}` | `{r['test']}` | {r['environment']} | **{r['status']}** | {r['detail']} |")
    (ACCEPT_DIR / "report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"Acceptance report written to {ACCEPT_DIR}")
    print(json.dumps(summary, indent=2))
    failed = summary.get("FAIL", 0)
    return 1 if failed > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
