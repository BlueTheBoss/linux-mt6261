#!/usr/bin/env python3
"""Deterministic LavOS roadmap, SVG progress bar, and README generator.

Reads the canonical machine-readable backlogs:
  - docs/STAGE0_3_BACKLOG.json
  - docs/optimization/OPTIMIZATION_BACKLOG.json

Generates:
  - docs/assets/progress/stage0_3_validated.svg
  - docs/assets/progress/stage0_3_hardware.svg
  - docs/assets/progress/optimization.svg
  - Updates <!-- BEGIN:GENERATED:... --> sections in README.md

Usage:
  python3 tools/docs/generate_readme.py          # regenerate assets & README
  python3 tools/docs/generate_readme.py --check  # fail non-zero if stale or invalid
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
BACKLOG_PATH = ROOT / "docs" / "STAGE0_3_BACKLOG.json"
OPT_PATH = ROOT / "docs" / "optimization" / "OPTIMIZATION_BACKLOG.json"
PRODUCT_PATH = ROOT / "docs" / "product" / "PRODUCT_REQUIREMENTS.json"
APP_MATRIX_PATH = ROOT / "docs" / "product" / "APP_ACCEPTANCE_MATRIX.json"
PRODUCT_PROGRESS_PATH = ROOT / "docs" / "product" / "PRODUCT_PROGRESS.md"
README_PATH = ROOT / "README.md"
SVG_DIR = ROOT / "docs" / "assets" / "progress"

VALID_STATES = {
    "TODO",
    "IN_PROGRESS",
    "SOURCE_SUPPORTED",
    "IMPLEMENTED",
    "HOST_VALIDATED",
    "EMULATOR_VALIDATED",
    "HARDWARE_PENDING",
    "HARDWARE_VERIFIED",
    "BLOCKED",
    "DEFERRED",
    "SUPERSEDED",
    "NOT_APPLICABLE",
}
VALIDATED_STATES = {"HOST_VALIDATED", "EMULATOR_VALIDATED", "HARDWARE_VERIFIED"}
EXCLUDED_STATES = {"SUPERSEDED", "NOT_APPLICABLE"}


def render_svg_bar(label: str, done: int, total: int, color: str = "#111111") -> str:
    pct = 0.0 if total <= 0 else round((done / total) * 100.0, 1)
    width = 360
    bar_x = 180
    bar_w = 132
    fill_w = 0 if total <= 0 else max(0, min(bar_w, round((done / total) * bar_w)))
    pct_text = f"{done}/{total} ({pct:.1f}%)"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="24" '
        f'viewBox="0 0 {width} 24" role="img" aria-label="{label}: {pct_text}">'
        f'<rect x="0" y="0" width="{width}" height="24" fill="#ffffff" stroke="#111111" stroke-width="1"/>'
        f'<text x="8" y="16" font-family="monospace" font-size="11" fill="#111111">{label}</text>'
        f'<rect x="{bar_x}" y="6" width="{bar_w}" height="12" fill="#e5e5e5" stroke="#111111" stroke-width="1"/>'
        f'<rect x="{bar_x}" y="6" width="{fill_w}" height="12" fill="{color}"/>'
        f'<text x="{bar_x + bar_w + 8}" y="16" font-family="monospace" font-size="10" fill="#111111">{pct:.0f}%</text>'
        f"</svg>\n"
    )


def validate_ledgers(backlog: dict, opt: dict) -> list[str]:
    errors: list[str] = []
    seen_ids: set[str] = set()
    for item in backlog.get("items", []):
        rid = item.get("id", "")
        if not rid:
            errors.append("STAGE0_3_BACKLOG item missing id")
        elif rid in seen_ids:
            errors.append(f"duplicate STAGE0_3_BACKLOG id: {rid}")
        seen_ids.add(rid)
        st = item.get("state")
        if st not in VALID_STATES:
            errors.append(f"invalid state {st!r} for {rid}")

    seen_opt: set[str] = set()
    for item in opt.get("items", []):
        oid = item.get("id", "")
        if not oid:
            errors.append("OPTIMIZATION_BACKLOG item missing id")
        elif oid in seen_opt:
            errors.append(f"duplicate OPTIMIZATION_BACKLOG id: {oid}")
        seen_opt.add(oid)
        st = item.get("status")
        if st not in VALID_STATES:
            errors.append(f"invalid status {st!r} for {oid}")
    return errors


def validate_product(product: dict) -> list[str]:
    errors: list[str] = []
    items = product.get("requirements", [])
    seen: set[str] = set()
    batches = {f"PE-{i:02d}" for i in range(1, 14)}
    required = {
        "id", "batch", "area", "description", "dependencies", "priority",
        "implementation_status", "validation_status", "acceptance_criteria",
        "evidence", "blocker",
    }
    for item in items:
        rid = item.get("id", "")
        if not rid:
            errors.append("PRODUCT_REQUIREMENTS item missing id")
        elif rid in seen:
            errors.append(f"duplicate PRODUCT_REQUIREMENTS id: {rid}")
        seen.add(rid)
        missing = required.difference(item)
        if missing:
            errors.append(f"{rid or 'PRODUCT_REQUIREMENTS item'} missing fields: {sorted(missing)}")
        if item.get("batch") not in batches:
            errors.append(f"invalid product batch {item.get('batch')!r} for {rid}")
        for field in ("implementation_status", "validation_status"):
            if item.get(field) not in VALID_STATES:
                errors.append(f"invalid {field} {item.get(field)!r} for {rid}")
        if not item.get("acceptance_criteria"):
            errors.append(f"empty acceptance_criteria for {rid}")
    return errors


def product_stats(product: dict) -> dict:
    items = [
        item for item in product["requirements"]
        if item["implementation_status"] not in EXCLUDED_STATES
    ]
    total = len(items)
    impl_complete = sum(
        item["implementation_status"] in {"IMPLEMENTED", "HOST_VALIDATED", "EMULATOR_VALIDATED", "HARDWARE_VERIFIED"}
        for item in items
    )
    validated = sum(item["validation_status"] in VALIDATED_STATES for item in items)
    hardware = sum(item["validation_status"] == "HARDWARE_VERIFIED" for item in items)
    return {
        "items": items, "total": total, "implemented": impl_complete,
        "validated": validated, "hardware": hardware,
    }


def compute_stats(backlog: dict, opt: dict) -> dict:
    b_items = [i for i in backlog["items"] if i["state"] not in EXCLUDED_STATES]
    b_total = len(b_items)
    b_val = sum(1 for i in b_items if i["state"] in VALIDATED_STATES)
    b_emu_plus = sum(1 for i in b_items if i["state"] in ("EMULATOR_VALIDATED", "HARDWARE_VERIFIED"))
    b_hw = sum(1 for i in b_items if i["state"] == "HARDWARE_VERIFIED")
    b_emu = sum(1 for i in b_items if i["state"] == "EMULATOR_VALIDATED")
    b_host = sum(1 for i in b_items if i["state"] == "HOST_VALIDATED")
    b_blocked = sum(1 for i in b_items if i["state"] == "BLOCKED")
    b_deferred = sum(1 for i in b_items if i["state"] == "DEFERRED")
    b_pending = sum(1 for i in b_items if i["state"] in ("HARDWARE_PENDING", "IN_PROGRESS", "TODO"))

    o_items = [i for i in opt["items"] if i["status"] not in EXCLUDED_STATES]
    o_total = len(o_items)
    o_val = sum(1 for i in o_items if i["status"] in VALIDATED_STATES)
    o_hw = sum(1 for i in o_items if i.get("physical_status") == "HARDWARE_VERIFIED")

    return {
        "b_total": b_total,
        "b_val": b_val,
        "b_emu_plus": b_emu_plus,
        "b_hw": b_hw,
        "b_emu": b_emu,
        "b_host": b_host,
        "b_blocked": b_blocked,
        "b_deferred": b_deferred,
        "b_pending": b_pending,
        "o_total": o_total,
        "o_val": o_val,
        "o_hw": o_hw,
        "o_items": o_items,
    }


def render_progress_block(stats: dict) -> str:
    b_tot = stats["b_total"]
    b_val = stats["b_val"]
    b_emu_plus = stats["b_emu_plus"]
    b_hw = stats["b_hw"]
    o_tot = stats["o_total"]
    o_val = stats["o_val"]
    o_hw = stats["o_hw"]
    return "\n".join([
        "| Metric | Progress Bar | Count / Total | Notes |",
        "|---|---|---:|---|",
        f"| Stage 0–3 validation coverage (Host/Emu/HW) | ![Stage 0-3 validated](docs/assets/progress/stage0_3_validated.svg) | **{b_val}/{b_tot}** ({b_val/b_tot*100:.1f}%) | `HW:{b_hw}` `EMU:{stats['b_emu']}` `HOST:{stats['b_host']}` (NOT strict completion) |",
        f"| Stage 0–3 emulator+silicon coverage | — | **{b_emu_plus}/{b_tot}** ({b_emu_plus/b_tot*100:.1f}%) | Excludes host-only checks |",
        f"| Stage 0–3 physical silicon verified | ![Stage 0-3 hardware](docs/assets/progress/stage0_3_hardware.svg) | **{b_hw}/{b_tot}** ({b_hw/b_tot*100:.1f}%) | `PENDING/IP/TODO:{stats['b_pending']}` `BLK:{stats['b_blocked']}` `DEF:{stats['b_deferred']}` |",
        f"| Optimization (OPT-01..OPT-07) emu/host | ![Optimization](docs/assets/progress/optimization.svg) | **{o_val}/{o_tot}** ({o_val/o_tot*100:.1f}%) | Physical verified: **{o_hw}/{o_tot}** |",
        f"| Product engineering PE-01..PE-13 implementation | — | **{stats['p_implemented']}/{stats['p_total']}** | Supplemental product ledger; implementation state only. |",
        f"| Product engineering PE-01..PE-13 validation | ![Product validated](docs/assets/progress/product.svg) | **{stats['p_validated']}/{stats['p_total']}** | `HARDWARE_VERIFIED:{stats['p_hardware']}`; physical coverage is separate. |",
    ])


def render_opt_block(stats: dict) -> str:
    lines = [
        "| ID | Workstream | Status | Physical Status | Key Blocker / Note |",
        "|---|---|---|---|---|",
    ]
    for item in stats["o_items"]:
        lines.append(
            f"| **{item['id']}** (`{item['canonical_id']}`) | {item['title']} | "
            f"`{item['status']}` | `{item.get('physical_status', 'UNKNOWN')}` | "
            f"{item.get('blocker', '—')} |"
        )
    return "\n".join(lines)


def render_product_progress(product: dict) -> str:
    stats = product_stats(product)
    lines = [
        "# Product Engineering Progress",
        "",
        "Generated from [`PRODUCT_REQUIREMENTS.json`](PRODUCT_REQUIREMENTS.json). Implementation and validation are separate counts; the original Stage and OPT ledgers remain separate.",
        "",
        "| Batch | Requirements | Implemented | Validated | Hardware verified |",
        "|---|---:|---:|---:|---:|",
    ]
    for n in range(1, 14):
        batch = f"PE-{n:02d}"
        items = [item for item in stats["items"] if item["batch"] == batch]
        if not items:
            continue
        implemented = sum(item["implementation_status"] in {"IMPLEMENTED", "HOST_VALIDATED", "EMULATOR_VALIDATED", "HARDWARE_VERIFIED"} for item in items)
        validated = sum(item["validation_status"] in VALIDATED_STATES for item in items)
        hardware = sum(item["validation_status"] == "HARDWARE_VERIFIED" for item in items)
        lines.append(f"| {batch} | {len(items)} | {implemented} | {validated} | {hardware} |")
    lines.extend([
        "",
        f"**Total:** {stats['total']} applicable requirements; **{stats['implemented']}** implementation-complete; **{stats['validated']}** host/emulator/hardware validated; **{stats['hardware']}** hardware verified.",
        "",
        "These are ledger counts, not a release-completion percentage. A requirement closes only when its own acceptance criteria and evidence pass.",
        "",
    ])
    return "\n".join(lines)


def render_app_matrix(product: dict) -> dict:
    lookup = {item["id"]: item for item in product["requirements"]}
    app_names = {
        "PE07-01": "Files", "PE07-02": "Terminal", "PE07-03": "System",
        "PE07-04": "Processes", "PE07-05": "Settings", "PE07-06": "Notes",
        "PE07-07": "Calculator", "PE07-08": "Packages", "PE07-09": "Music",
        "PE07-10": "Clock", "PE08-01": "Calendar", "PE08-02": "Tasks",
        "PE08-03": "Contacts", "PE08-04": "Text Editor", "PE08-05": "Reader",
        "PE08-06": "Gallery and Image Viewer", "PE08-07": "Archive Manager",
        "PE08-08": "Converter", "PE08-09": "Storage Manager",
        "PE08-10": "Logs and Diagnostics", "PE08-11": "Backup and Restore",
        "PE08-12": "Updater", "PE08-13": "Optional Lightweight Applications",
    }
    apps = []
    for rid, name in app_names.items():
        item = lookup[rid]
        apps.append({
            "id": rid, "name": name,
            "scope": "core" if rid.startswith("PE07") else "extended",
            "dependencies": item["dependencies"],
            "implementation_status": item["implementation_status"],
            "validation_status": item["validation_status"],
            "acceptance_criteria": item["acceptance_criteria"],
            "evidence": item["evidence"], "blocker": item["blocker"],
        })
    shared = lookup["PE07-00"]
    return {
        "schema": "lavos-app-acceptance-matrix-v1",
        "updated": product.get("updated"),
        "shared_contract": {
            "requirement_id": "PE07-00",
            "implementation_status": shared["implementation_status"],
            "validation_status": shared["validation_status"],
            "criteria": shared["acceptance_criteria"],
        },
        "applications": apps,
    }


def replace_marker(text: str, name: str, body: str) -> str:
    start = f"<!-- BEGIN:GENERATED:{name} -->"
    end = f"<!-- END:GENERATED:{name} -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    if not pattern.search(text):
        raise ValueError(f"missing marker {name!r} in {README_PATH}")
    return pattern.sub(f"{start}\n{body}\n{end}", text)


def check_local_links(readme_text: str) -> list[str]:
    broken: list[str] = []
    for match in re.finditer(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)", readme_text):
        target = match.group(1)
        if target.startswith(("http://", "https://", "mailto:", "file://")):
            continue
        if not (ROOT / target).exists():
            broken.append(target)
    return broken


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="validate without writing")
    args = ap.parse_args()

    backlog = json.loads(BACKLOG_PATH.read_text(encoding="utf-8"))
    opt = json.loads(OPT_PATH.read_text(encoding="utf-8"))
    product = json.loads(PRODUCT_PATH.read_text(encoding="utf-8"))

    errors = validate_ledgers(backlog, opt) + validate_product(product)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    stats = compute_stats(backlog, opt)
    pstats = product_stats(product)
    stats["p_total"] = pstats["total"]
    stats["p_implemented"] = pstats["implemented"]
    stats["p_validated"] = pstats["validated"]
    stats["p_hardware"] = pstats["hardware"]
    svgs = {
        "stage0_3_validated.svg": render_svg_bar("Stage 0-3 Valid", stats["b_val"], stats["b_total"], "#111111"),
        "stage0_3_hardware.svg": render_svg_bar("Stage 0-3 Silicon", stats["b_hw"], stats["b_total"], "#333333"),
        "optimization.svg": render_svg_bar("OPT-01..07 Valid", stats["o_val"], stats["o_total"], "#111111"),
        "product.svg": render_svg_bar("Product validated", pstats["validated"], pstats["total"], "#111111"),
    }

    readme = README_PATH.read_text(encoding="utf-8")
    updated = replace_marker(readme, "PROGRESS", render_progress_block(stats))
    updated = replace_marker(updated, "OPTIMIZATION", render_opt_block(stats))
    progress_markdown = render_product_progress(product)
    app_matrix = render_app_matrix(product)
    app_matrix_text = json.dumps(app_matrix, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        stale = []
        for fname, content in svgs.items():
            p = SVG_DIR / fname
            if not p.exists() or p.read_text(encoding="utf-8") != content:
                stale.append(str(p.relative_to(ROOT)))
        if not PRODUCT_PROGRESS_PATH.exists() or PRODUCT_PROGRESS_PATH.read_text(encoding="utf-8") != progress_markdown:
            stale.append(str(PRODUCT_PROGRESS_PATH.relative_to(ROOT)))
        if not APP_MATRIX_PATH.exists() or APP_MATRIX_PATH.read_text(encoding="utf-8") != app_matrix_text:
            stale.append(str(APP_MATRIX_PATH.relative_to(ROOT)))
        if updated != readme:
            stale.append("README.md")
        broken = check_local_links(updated)
        if stale:
            print(f"STALE generated files: {', '.join(stale)}", file=sys.stderr)
            return 1
        if broken:
            print(f"BROKEN local links in README.md: {', '.join(broken)}", file=sys.stderr)
            return 1
        print("OK: README.md and progress SVGs are up to date and valid.")
        return 0

    SVG_DIR.mkdir(parents=True, exist_ok=True)
    for fname, content in svgs.items():
        (SVG_DIR / fname).write_text(content, encoding="utf-8")
    PRODUCT_PROGRESS_PATH.write_text(progress_markdown, encoding="utf-8")
    APP_MATRIX_PATH.write_text(app_matrix_text, encoding="utf-8")
    README_PATH.write_text(updated, encoding="utf-8")
    broken = check_local_links(updated)
    if broken:
        print(f"WARNING: broken local links in README.md: {', '.join(broken)}", file=sys.stderr)
        return 1
    print(f"Generated {len(svgs)} SVGs and updated README.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
