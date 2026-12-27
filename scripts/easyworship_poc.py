from __future__ import annotations

import argparse
import json
from pathlib import Path

from songbridge.importers.easyworship.parser import parse_easyworship_folder


def main() -> int:
    parser = argparse.ArgumentParser(description="EasyWorship import proof-of-concept (read-only)")
    parser.add_argument("folder", help="Path to EasyWorship Databases/Data folder containing Songs.db and SongWords.db")
    parser.add_argument("--out", help="Write full JSON result to this file")
    parser.add_argument("--report-out", help="Write report JSON to this file")
    args = parser.parse_args()

    result = parse_easyworship_folder(Path(args.folder))
    report = result["report"]

    print("=== EasyWorship PoC Report ===")
    for k in [
        "source_folder",
        "songs_db",
        "words_db",
        "songs_detected",
        "songs_extracted",
        "songs_with_missing_lyrics",
        "songs_with_missing_metadata",
        "songs_with_errors",
    ]:
        print(f"{k}: {report.get(k)}")

    if report.get("errors"):
        print("errors:")
        for err in report["errors"]:
            print(f" - {err}")

    print("\n=== Sample extracted songs ===")
    for song in result["songs"][:3]:
        print(f"- [{song['source_row_id']}] {song['title']} | sections={len(song['sections'])} | warnings={song['warnings']}")
        for sec in song["sections"][:3]:
            preview = (sec["content"] or "").replace("\n", " / ")[:100]
            print(f"    {sec['section_label']}: {preview}")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nWrote JSON: {out}")
    if args.report_out:
        out = Path(args.report_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote report: {out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
