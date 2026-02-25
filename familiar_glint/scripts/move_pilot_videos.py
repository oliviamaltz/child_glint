#!/usr/bin/env python3
"""
Move videos whose filenames do NOT contain any participant_hashid from a CSV.

Example:
  python move_unmatched_videos.py \
    --csv /path/to/participants.csv \
    --mp4 /path/to/videos_folder \
    --pilot /path/to/videos_folder/not_matched \
    --video_exts .mp4 .mov .m4v
"""

from pathlib import Path
import argparse
import csv
import shutil
import sys


def load_ids(csv_path: Path, col: str) -> list[str]:
    ids = []
    with csv_path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if col not in reader.fieldnames:
            raise ValueError(f"Column '{col}' not found in CSV. Columns are: {reader.fieldnames}")
        for row in reader:
            v = (row.get(col) or "").strip()
            if v:
                ids.append(v)
    # keep unique, stable order
    seen = set()
    uniq = []
    for x in ids:
        if x not in seen:
            uniq.append(x)
            seen.add(x)
    return uniq


def ensure_unique_dest(dest: Path) -> Path:
    """If dest exists, add _dupN before suffix."""
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    i = 1
    while True:
        cand = dest.with_name(f"{stem}_dup{i}{suffix}")
        if not cand.exists():
            return cand
        i += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, type=Path, help="CSV file path")
    ap.add_argument("--col", default="participant_hashid", help="Column name containing IDs")
    ap.add_argument("--videos_root", required=True, type=Path,
                    help="Folder containing two subfolders (or more) of videos")
    ap.add_argument("--out_dir", required=True, type=Path, help="Where to move unmatched videos")
    ap.add_argument("--video_exts", nargs="*", default=[".mp4", ".mov", ".m4v", ".avi", ".mkv"],
                    help="Video extensions to consider")
    ap.add_argument("--dry_run", action="store_true", help="Print what would happen, don’t move files")
    ap.add_argument("--case_sensitive", action="store_true",
                    help="Match IDs case-sensitively (default: case-insensitive)")
    args = ap.parse_args()

    csv_path = args.csv
    videos_root = args.videos_root
    out_dir = args.out_dir
    exts = set(e.lower() if not args.case_sensitive else e for e in args.video_exts)

    if not csv_path.exists():
        print(f"ERROR: CSV not found: {csv_path}", file=sys.stderr)
        sys.exit(1)
    if not videos_root.exists():
        print(f"ERROR: videos_root not found: {videos_root}", file=sys.stderr)
        sys.exit(1)

    ids = load_ids(csv_path, args.col)
    if not ids:
        print("ERROR: No IDs found in CSV column.", file=sys.stderr)
        sys.exit(1)

    if not args.case_sensitive:
        ids_cmp = [i.lower() for i in ids]
    else:
        ids_cmp = ids

    out_dir.mkdir(parents=True, exist_ok=True)

    moved = 0
    kept = 0
    total = 0

    # Walk all subfolders under videos_root (works even if it’s more than two)
    for p in videos_root.rglob("*"):
        if not p.is_file():
            continue
        if p.parent == out_dir:
            continue  # don't re-process already moved files

        # extension filter
        suf = p.suffix if args.case_sensitive else p.suffix.lower()
        if suf not in exts:
            continue

        total += 1
        name = p.name if args.case_sensitive else p.name.lower()

        matched = any(pid in name for pid in ids_cmp)

        if matched:
            kept += 1
            continue

        # not matched -> move
        dest = out_dir / p.name
        dest = ensure_unique_dest(dest)

        if args.dry_run:
            print(f"[DRY RUN] MOVE: {p}  ->  {dest}")
        else:
            print(f"MOVE: {p}  ->  {dest}")
            shutil.move(str(p), str(dest))
        moved += 1

    print("\nDone.")
    print(f"Scanned videos: {total}")
    print(f"Matched (kept): {kept}")
    print(f"Unmatched (moved): {moved}")
    print(f"Output folder: {out_dir}")


if __name__ == "__main__":
    main()
