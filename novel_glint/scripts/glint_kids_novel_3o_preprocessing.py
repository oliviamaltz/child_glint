#!/usr/bin/env python3
"""
glint_kids_threechoice_preprocessing.py

Usage:
  python glint_kids_3o_preprocessing.py /path/to/input.json

Outputs a CSV next to the JSON with columns:
  study_uuid
  participant_hashid
  child_hashid
  child_age
  trial_index
  trial_type           # 'practice' if target contains '_prac(', else 'test'
  target_image
  image_category       # 'mask', 'nat', 'scram', or 'prac' from target filename
  object_class         # e.g., 'dax' from 'dax_nat(4).JPEG'
  choices_presented    # 'dax,zib,boff' (and can optionally reflect actual ids present)
  selected_image       # 'dax'/'zib'/'boff'
  selected_word        # filename of chosen word image (e.g., 'zib_word.jpg')
  correct              # 1/0
"""

import sys
import json
import csv
from pathlib import Path
from urllib.parse import urlparse
from datetime import date, datetime
import calendar

# ---------------- helpers ----------------

CHOICE_IDS = ("dax", "zib", "boff")
CHOICES_PRESENTED_STR = ",".join(CHOICE_IDS)

def basename(url_or_path):
    """Return filename for a URL or path."""
    if not url_or_path:
        return None
    p = urlparse(str(url_or_path)).path
    return Path(p).name if p else Path(str(url_or_path)).name

def stem(name):
    if not name:
        return None
    return Path(name).stem

def order_key(frame_key):
    """Sort exp_data keys like '134-null' by leading number when possible."""
    try:
        return (0, int(str(frame_key).split('-')[0]))
    except Exception:
        return (1, str(frame_key))

def image_category_from_target(filename):
    """
    Map target filename to image category:
      *_mask(X)  -> 'mask'
      *_nat(X)   -> 'nat'
      *_scram(X) -> 'scram'
      *_prac(X)  -> 'prac'
    """
    if not filename:
        return None
    f = filename.lower()
    if "_mask(" in f:
        return "mask"
    if "_nat(" in f:
        return "nat"
    if "_scram(" in f:
        return "scram"
    if "_prac(" in f:
        return "prac"
    return None

def object_class_from_target(filename):
    """
    Extract object class from target filename.
      'dax_nat(2).png'  -> 'dax'
      'boff_prac(1).JPG'-> 'boff'
    """
    if not filename:
        return None
    s = (stem(filename) or "").lower()
    cut_positions = []
    if "_" in s:
        cut_positions.append(s.index("_"))
    if "(" in s:
        cut_positions.append(s.index("("))
    return s[:min(cut_positions)] if cut_positions else s

def compute_age_ymd(birthday_str, created_str):
    """
    birthday_str: 'YYYY-MM-DD'
    created_str:  ISO datetime string (e.g., '2026-01-10T16:39:41.419Z') or date
    returns: 'X years, Y months, Z days' or None
    """
    if not birthday_str or not created_str:
        return None

    try:
        b = date.fromisoformat(birthday_str[:10])
    except Exception:
        return None

    # handle Lookit 'Z' timestamps
    created_str = str(created_str).replace("Z", "+00:00")

    try:
        d = datetime.fromisoformat(created_str).date()
    except Exception:
        try:
            d = date.fromisoformat(str(created_str)[:10])
        except Exception:
            return None

    if d < b:
        return None

    years = d.year - b.year
    months = d.month - b.month
    days = d.day - b.day

    if days < 0:
        months -= 1
        if d.month == 1:
            pm_year, pm_month = d.year - 1, 12
        else:
            pm_year, pm_month = d.year, d.month - 1
        days += calendar.monthrange(pm_year, pm_month)[1]

    if months < 0:
        years -= 1
        months += 12

    return f"{years} years, {months} months, {days} days"

def normalize_responses(data):
    """
    Your files may be:
      - list of response dicts
      - dict with key 'response' containing list or dict
      - single dict already a response
    """
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        r = data.get("response")
        if isinstance(r, list):
            return [x for x in r if isinstance(x, dict)]
        if isinstance(r, dict):
            return [r]
        return [data]
    return []

def is_practice_target(target_filename):
    """Practice targets are identified by '_prac(' in the target filename."""
    return bool(target_filename and "_prac(" in target_filename.lower())

# ---------------- core parsing ----------------

def extract_trials_from_response(resp):
    # --- metadata ---
    study_uuid = (resp.get("study") or {}).get("uuid")

    participant = resp.get("participant") or {}
    participant_hashid = participant.get("hashed_id") or participant.get("hashid")

    child = resp.get("child") or {}
    child_hashid = child.get("hashed_id") or child.get("hashid")
    child_birthday = child.get("birthday")

    response_meta = resp.get("response") or {}
    date_created = response_meta.get("date_created")
    child_age = compute_age_ymd(child_birthday, date_created)

    exp_data = resp.get("exp_data") or {}
    frame_keys = sorted(exp_data.keys(), key=order_key)

    rows = []
    trial_index = 0

    # We'll remember the most recent target filename we saw,
    # and the most recent mapping from choice id -> word image filename.
    current_target = None
    current_choice_src = {}  # e.g., {"dax": "dax_word.jpg", "zib": "zib_word.jpg", ...}

    for fk in frame_keys:
        frame = exp_data.get(fk) or {}
        images = frame.get("images") or []

        # 1) Update current target when we see it
        for im in images:
            if im.get("id") == "target":
                current_target = basename(im.get("src"))
                # reset choices each new trial (safe)
                current_choice_src = {}

        # 2) If this frame includes the 3-choice buttons, record their src filenames
        #    (This also lets us derive selected_word from the chosen id)
        for im in images:
            im_id = (im.get("id") or "").lower()
            if im_id in CHOICE_IDS:
                current_choice_src[im_id] = basename(im.get("src"))

        # 3) Determine selected option id (dax/zib/boff)
        selected_id = frame.get("selectedImage")
        if selected_id:
            selected_id = str(selected_id).lower()

        # Fallback: look for clickImage in eventTimings
        if not selected_id:
            for ev in frame.get("eventTimings", []):
                et = (ev.get("eventType") or "")
                if et.endswith("clickImage"):
                    cand = (ev.get("imageId") or "").lower()
                    if cand in CHOICE_IDS:
                        selected_id = cand
                        break

        # 4) If a selection occurred and we have a target, commit a trial row
        if selected_id in CHOICE_IDS and current_target:
            trial_index += 1

            tgt = current_target
            img_cat = image_category_from_target(tgt)
            obj_class = object_class_from_target(tgt)

            trial_type = "practice" if is_practice_target(tgt) else "test"

            selected_word = current_choice_src.get(selected_id)

            # Correctness:
            # Prefer frame's explicit correctImageSelected if present, else compare selected_id to obj_class.
            if "correctImageSelected" in frame and isinstance(frame.get("correctImageSelected"), bool):
                correct = 1 if frame.get("correctImageSelected") else 0
            else:
                correct = 1 if (obj_class and selected_id == obj_class) else 0

            rows.append({
                "study_uuid": study_uuid,
                "participant_hashid": participant_hashid,
                "child_hashid": child_hashid,
                "child_age": child_age,
                "trial_index": trial_index,
                "trial_type": trial_type,
                "target_image": tgt,
                "image_category": img_cat,
                "object_class": obj_class,
                "choices_presented": CHOICES_PRESENTED_STR,
                "selected_image": selected_id,
                "selected_word": selected_word,
                "correct": correct,
            })

            # Reset to avoid double-counting if later frames include additional click events
            current_target = None
            current_choice_src = {}

    return rows

# ---------------- main ----------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python glint_kids_threechoice_preprocessing.py /path/to/input.json")
        sys.exit(2)

    infile = Path(sys.argv[1]).expanduser().resolve()
    if not infile.exists():
        print(f"Error: file not found: {infile}")
        sys.exit(1)

    with open(infile, "r") as f:
        data = json.load(f)

    responses = normalize_responses(data)

    all_rows = []
    for resp in responses:
        all_rows.extend(extract_trials_from_response(resp))

    outfile = infile.with_suffix(".csv")
    fieldnames = [
        "study_uuid",
        "participant_hashid",
        "child_hashid",
        "child_age",
        "trial_index",
        "trial_type",
        "target_image",
        "image_category",
        "object_class",
        "choices_presented",
        "selected_image",
        "selected_word",
        "correct",
    ]

    with open(outfile, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    n_practice = sum(1 for r in all_rows if r["trial_type"] == "practice")
    n_test = sum(1 for r in all_rows if r["trial_type"] == "test")
    print(f"[✓] Wrote {len(all_rows)} trials (practice={n_practice}, test={n_test}) → {outfile.name}")

if __name__ == "__main__":
    main()
