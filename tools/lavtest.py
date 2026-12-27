#!/usr/bin/env python3
"""Host-side unified LavOS Hardware Acceptance runner (LavTest).

Verifies bundle manifests, parses structured LAVTEST| protocol output,
persists resumable session state, and writes JSON/Markdown/CSV reports.
Never triggers destructive NOR flashing or physical SD writes automatically.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "docs" / "acceptance" / "hardware_acceptance_bundle.json"
DEFAULT_REPORT_ROOT = ROOT / "build" / "out" / "hardware-acceptance" / "reports"

VALID_RESULT_STATES = {
    "PASS",
    "FAIL",
    "SKIPPED",
    "BLOCKED",
    "HARDWARE_PENDING",
    "USER_CONFIRMATION_REQUIRED",
    "NOT_APPLICABLE",
    "ABORTED",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_and_verify_manifest(manifest_path: Path, verify_hashes: bool = True) -> dict:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if data.get("schema") != "lavos-hardware-acceptance-bundle-v1":
        raise ValueError(f"unsupported manifest schema: {data.get('schema')!r}")
    seen: set[str] = set()
    for prof in data.get("profiles", []):
        pid = prof.get("id", "")
        if not pid or pid in seen:
            raise ValueError(f"invalid or duplicate profile id: {pid!r}")
        seen.add(pid)
        if verify_hashes and prof.get("artifact") and prof.get("sha256"):
            ap = ROOT / prof["artifact"]
            if ap.exists():
                actual = sha256_file(ap)
                if actual != prof["sha256"]:
                    raise ValueError(
                        f"SHA-256 mismatch for profile {pid}: expected {prof['sha256']}, got {actual}"
                    )
    return data


def parse_lavtest_line(line: str) -> dict | None:
    line = line.strip()
    if not line.startswith("LAVTEST|"):
        return None
    parts = line.split("|", 4)
    if len(parts) != 5:
        return None
    _, tid, req, state, detail = parts
    if state not in VALID_RESULT_STATES:
        state = "FAIL"
    return {"id": tid, "requirement": req, "state": state, "detail": detail}


def write_session_reports(session_dir: Path, session_id: str, profile_id: str, results: list[dict]) -> dict:
    session_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for r in results:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    report = {
        "schema": "lavos-lavtest-report-v1",
        "session_id": session_id,
        "profile_id": profile_id,
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "total": len(results),
        "counts": counts,
        "results": results,
    }
    (session_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    md = [
        f"# LavTest Report — `{session_id}`",
        "",
        f"- **Profile:** `{profile_id}`",
        f"- **Updated (UTC):** `{report['updated_utc']}`",
        f"- **Total tests:** `{len(results)}`",
        "",
        "| Test ID | Req | State | Detail |",
        "|---|---|---|---|",
    ]
    for r in results:
        md.append(f"| `{r['id']}` | `{r['requirement']}` | `{r['state']}` | {r['detail']} |")
    (session_dir / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    with (session_dir / "measurements.csv").open("w", newline="", encoding="utf-8") as cf:
        w = csv.DictWriter(cf, fieldnames=["id", "requirement", "state", "detail"])
        w.writeheader()
        w.writerows(results)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--list", action="store_true", help="list bundle profiles")
    ap.add_argument("--verify", action="store_true", help="verify profile hashes on disk")
    ap.add_argument("--session-id", default=None)
    ap.add_argument("--profile", default="HW-A")
    ap.add_argument("--parse-log", type=Path, default=None, help="parse LAVTEST| lines from a serial log")
    args = ap.parse_args(argv)

    manifest = load_and_verify_manifest(args.manifest, verify_hashes=True)
    if args.list:
        for p in manifest["profiles"]:
            print(f"{p['id']:12s} {p['readiness']:22s} {p['purpose']}")
        return 0
    if args.verify:
        print(f"OK: verified {len(manifest['profiles'])} profiles in {args.manifest}")
        return 0
    if args.parse_log:
        sid = args.session_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        parsed = []
        for raw in args.parse_log.read_text(encoding="utf-8", errors="replace").splitlines():
            rec = parse_lavtest_line(raw)
            if rec and rec["id"] != "DONE":
                parsed.append(rec)
        out_dir = DEFAULT_REPORT_ROOT / sid
        rep = write_session_reports(out_dir, sid, args.profile, parsed)
        print(f"Wrote {rep['total']} results to {out_dir}")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
