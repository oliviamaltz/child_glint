#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Child GLINT video preprocessing

- Reads participant UUIDs from the demographic snapshots CSV.
- Walks the raw Lookit video .webm files.
- KEEPS ONLY:
    * consent-video
    * start-session-recording-multiframe
  and only when the participant UUID is in the CSV.
- COMPLETELY IGNORES:
    * intro-video-1   (skipped on purpose)
- Copies selected webm files into /videos/webm/<kind>/...
- Converts them to mp4 into /videos/mp4/<kind>/... using ffmpeg.
"""

import os
import glob
import shutil
import subprocess
from pathlib import Path
import pandas as pd

# ---------------------------------------------------------------------
# EDIT THESE PATHS IF NEEDED
# ---------------------------------------------------------------------
CSV_PATH      = "/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/familiar_glint/demographic_data/Abracadabra--What-is-this-now-_all-demographic-snapshots_02_24_26.csv"
RAW_WEBM_DIR  = "/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/familiar_glint/videos/added_02_24_26"
OUT_WEBM_ROOT = "/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/familiar_glint/videos/added_02_24_26/webm"
OUT_MP4_ROOT  = "/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/familiar_glint/videos/added_02_24_26/mp4"

EVENT_TO_SUBDIR = {
    "video-consent": "consent",
    "start-session-recording-multiframe": "sessions",
}

# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def load_valid_participants(csv_path: str) -> set:
    """Return the set of response UUID values from the demographics CSV."""
    df = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig")

    if "response__uuid" not in df.columns:
        raise ValueError("CSV missing required column: 'response__uuid'")

    ids = (
        df["response__uuid"]
        .dropna()
        .str.strip()
        .str.replace('"', "", regex=False)
        .str.replace("'", "", regex=False)
    )

    id_set = set(ids)
    print(f"Loaded {len(id_set)} participant IDs from CSV:")
    for i, uid in enumerate(list(id_set)[:10]):  # show the first few
        print(f"   CSV ID: [{uid}]")
    return id_set


def parse_lookit_filename(path: str):
    """
    Parse a Lookit video filename like:

    videoStream_<studyUUID>_4-video-consent_<participantUUID>_timestamp_random.webm

    Returns (event_name, participant_uuid)
    """
    name = Path(path).stem
    parts = name.split("_")

    if len(parts) < 4:
        return None, None

    raw_event = parts[2]           # e.g. "4-video-consent"
    participant_uuid = parts[3]    # full UUID

    # Normalize event tags
    if "-video-consent" in raw_event:
        event_name = "video-consent"
    elif "-start-session-recording-multiframe" in raw_event:
        event_name = "start-session-recording-multiframe"
    elif "-intro-video-1" in raw_event:
        event_name = "intro-video-1"
    else:
        event_name = None

    return event_name, participant_uuid


def convert_webm_to_mp4(infile: str, outfile: str):
    os.makedirs(os.path.dirname(outfile), exist_ok=True)
    cmd = ["ffmpeg", "-i", infile, "-c:v", "libx264", "-c:a", "aac", "-y", outfile]

    print(f"  ffmpeg: {os.path.basename(infile)} -> {os.path.basename(outfile)}")
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"  [WARN] ffmpeg failed for {infile}: exit {e.returncode}. Skipping.")


# ---------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------

def main():
    valid_participants = load_valid_participants(CSV_PATH)

    os.makedirs(OUT_WEBM_ROOT, exist_ok=True)
    os.makedirs(OUT_MP4_ROOT, exist_ok=True)

    webm_files = sorted(glob.glob(os.path.join(RAW_WEBM_DIR, "*.webm")))
    print(f"Found {len(webm_files)} raw .webm files.")

    for src in webm_files:
        fname = os.path.basename(src)
        event_name, participant_uuid = parse_lookit_filename(src)

        if event_name is None or participant_uuid is None:
            print(f"[SKIP] {fname}: unrecognized filename format.")
            continue

        if event_name == "intro-video-1":
            print(f"[SKIP] {fname}: ignoring intro-video-1.")
            continue

        if event_name not in EVENT_TO_SUBDIR:
            print(f"[SKIP] {fname}: event '{event_name}' not tracked.")
            continue

        if participant_uuid not in valid_participants:
            print(f"[SKIP] {fname}: participant '{participant_uuid}' not found in CSV.")
            continue

        subdir = EVENT_TO_SUBDIR[event_name]

        base_stem = Path(src).stem
        dest_webm_dir = os.path.join(OUT_WEBM_ROOT, subdir)
        dest_mp4_dir = os.path.join(OUT_MP4_ROOT, subdir)
        os.makedirs(dest_webm_dir, exist_ok=True)
        os.makedirs(dest_mp4_dir, exist_ok=True)

        dest_webm = os.path.join(dest_webm_dir, base_stem + ".webm")
        dest_mp4 = os.path.join(dest_mp4_dir, base_stem + ".mp4")

        print(f"COPYING {fname} → {dest_webm}")
        shutil.copy2(src, dest_webm)

        convert_webm_to_mp4(dest_webm, dest_mp4)

    print("Done.")


if __name__ == "__main__":
    main()
