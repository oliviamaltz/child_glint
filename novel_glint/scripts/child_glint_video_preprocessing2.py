#!/usr/bin/env python3
import pandas as pd
from pathlib import Path

# ======== EDIT THESE PATHS =========
DEMO_CSV   = Path("/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/novel_glint/demographic_data/Abracadabra--This-is-new-_all-demographic-snapshots_novel_official_02_24_26.csv")
VIDEO_ROOT = Path("/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/novel_glint/videos/added_02_24_26") 
# ===================================

UUID_COL = "response__uuid"
HASH_COL = "participant__hashed_id"

# 1) Load UUID → hash mapping from CSV
df = pd.read_csv(DEMO_CSV, dtype=str)

if UUID_COL not in df.columns or HASH_COL not in df.columns:
    raise ValueError(f"CSV must contain columns '{UUID_COL}' and '{HASH_COL}'.")

uuid_to_hash = {
    str(u).strip().lower(): str(h).strip()
    for u, h in zip(df[UUID_COL], df[HASH_COL])
    if pd.notna(u) and pd.notna(h)
}

print(f"Loaded {len(uuid_to_hash)} UUID → HASH mappings")

def unique_target_name(target: Path) -> Path:
    """Avoid overwriting: append _1, _2, ... if needed."""
    if not target.exists():
        return target
    stem = target.stem
    suffix = target.suffix
    parent = target.parent
    i = 1
    while True:
        cand = parent / f"{stem}_{i}{suffix}"
        if not cand.exists():
            return cand
        i += 1

renamed = 0
skipped = 0

# 2) Walk ALL subfolders and process .mp4 / .webm files
for p in VIDEO_ROOT.rglob("*"):
    if not p.is_file():
        continue
    if p.suffix.lower() not in {".mp4", ".webm"}:
        continue

    name = p.name
    lname = name.lower()

    # Determine if this is a consent or session video
    if "video-consent" in lname:
        event_type = "consent"
        marker = "video-consent"
    elif "start-session-recording" in lname:
        event_type = "session"
        marker = "start-session-recording"
    else:
        # Not a video we care about
        continue

    # Split on "_" and find the chunk containing the marker
    parts = name.split("_")
    uuid_token = None
    for i, part in enumerate(parts):
        if marker in part.lower():
            # UUID is the next chunk after the marker
            if i + 1 < len(parts):
                uuid_token = parts[i + 1]
            break

    if not uuid_token:
        print(f"Skipping (could not find UUID token after '{marker}' in): {name}")
        skipped += 1
        continue

    uuid_key = uuid_token.strip().lower()
    hash_id = uuid_to_hash.get(uuid_key)

    if not hash_id:
        print(f"Skipping (no CSV match for UUID {uuid_key}): {name}")
        skipped += 1
        continue

    # Build new filename: consent_HASH.ext or session_HASH.ext
    new_name = f"{event_type}_{hash_id}{p.suffix.lower()}"
    target = unique_target_name(p.with_name(new_name))

    print(f"{p}  -->  {target}")
    p.rename(target)
    renamed += 1

print(f"Done. Renamed {renamed} files. Skipped {skipped} files.")
