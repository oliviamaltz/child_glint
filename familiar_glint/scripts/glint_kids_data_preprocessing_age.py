#!/usr/bin/env python3
"""
glint_kids_preprocessing_age.py

Usage:
  python glint_kids_preprocessing_age.py /path/to/your.json

Output CSV columns:
  study_uuid
  participant_hashid
  child_hashid
  child_age            # <-- age in years, months, days at date_created
  trial_index
  trial_type
  target_image
  image_category        # inferred from target filename: _scram/_crop/_mask
  object_class          # parsed from target filename (e.g., teapot)
  object_category       # only for test trials; blank for practice
  left_word
  right_word
  selected_image        # 'left' or 'right'
  selected_word         # filename on selected side
  correct               # 1 if selected_word matches object_class, else 0
"""

import sys
import json
import csv
from pathlib import Path
from urllib.parse import urlparse
from datetime import date, datetime
import calendar

# ---------------- helpers ----------------

def basename(url_or_path):
    if not url_or_path:
        return None
    p = urlparse(str(url_or_path)).path
    return Path(p).name if p else Path(str(url_or_path)).name

def stem(name):
    if not name:
        return None
    return Path(name).stem

def order_key(frame_key):
    try:
        return (0, int(str(frame_key).split('-')[0]))
    except Exception:
        return (1, str(frame_key))

def image_category_from_target(filename):
    if not filename:
        return None
    f = filename.lower()
    if "_scram" in f:
        return "scram"
    if "_crop" in f:
        return "crop"
    if "_mask" in f:
        return "mask"
    return None

def object_class_from_target(filename):
    # 'teapot_mask(1).png' -> 'teapot'; 'bear_scram(3).png' -> 'bear'; 'dog(1).JPEG' -> 'dog'
    if not filename:
        return None
    s = (stem(filename) or "").lower()
    cut_positions = []
    if "_" in s:
        cut_positions.append(s.index("_"))
    if "(" in s:
        cut_positions.append(s.index("("))
    return s[:min(cut_positions)] if cut_positions else s

def label_from_word_filename(word_filename):
    # 'bear_word.png' -> 'bear'
    if not word_filename:
        return None
    s = (stem(word_filename) or "").lower()
    return s[:-5] if s.endswith("_word") else s

def normalize_responses(data):
    # Your file is a list where each item already contains study/participant/child/exp_data.
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        r = data.get("response")
        if isinstance(r, list):
            return r
        if isinstance(r, dict):
            return [r]
        return [data]
    return []

def compute_age_ymd(birthday_str, created_str):
    """
    birthday_str: 'YYYY-MM-DD'
    created_str:  ISO datetime or date string from response['date_created']
    returns: 'X years, Y months, Z days' or None if parsing fails
    """
    if not birthday_str or not created_str:
        return None

    try:
        b = date.fromisoformat(birthday_str[:10])
    except Exception:
        return None

    # date_created often looks like '2025-11-12 19:56:45.682500+00:00'
    try:
        d = datetime.fromisoformat(created_str).date()
    except Exception:
        try:
            d = date.fromisoformat(created_str[:10])
        except Exception:
            return None

    if d < b:
        return None

    years = d.year - b.year
    months = d.month - b.month
    days = d.day - b.day

    if days < 0:
        # borrow one month
        months -= 1
        # previous month/year
        if d.month == 1:
            pm_year = d.year - 1
            pm_month = 12
        else:
            pm_year = d.year
            pm_month = d.month - 1
        days_in_prev_month = calendar.monthrange(pm_year, pm_month)[1]
        days += days_in_prev_month

    if months < 0:
        years -= 1
        months += 12

    return f"{years} years, {months} months, {days} days"

ANIMATE = {"bear", "cat", "cow", "butterfly"}
INAN_ARTIFICIAL = {"house", "car", "teapot", "airplane"}
INAN_NATURAL = {"apple", "bread", "corn", "pineapple"}

def object_category_for_test(obj_class):
    if not obj_class:
        return None
    if obj_class in ANIMATE:
        return "animate"
    if obj_class in INAN_ARTIFICIAL:
        return "inanimate_artificial"
    if obj_class in INAN_NATURAL:
        return "inanimate_natural"
    return None

# ---------------- core parsing ----------------

def extract_trials_from_response(resp):
    study_uuid = (resp.get("study") or {}).get("uuid")

    participant = resp.get("participant") or {}
    participant_hashid = participant.get("hashed_id") or participant.get("hashid")

    child = resp.get("child") or {}
    child_hashid = child.get("hashed_id") or child.get("hashid")
    child_birthday = child.get("birthday")  # still read birthday from JSON

    response_meta = resp.get("response") or {}
    date_created = response_meta.get("date_created")
    child_age = compute_age_ymd(child_birthday, date_created)

    exp_data = resp.get("exp_data") or {}
    frame_keys = sorted(exp_data.keys(), key=order_key)

    PRACTICE_TARGETS = {
        "bicycle(1).JPEG",
        "dog(1).JPEG",
        "duck(2).JPEG",
        "tree(10).JPEG",
        "truck(1).JPEG",
    }
    PRACTICE_TARGETS_LC = {t.lower() for t in PRACTICE_TARGETS}

    rows = []
    trial_index = 0
    current = {"target": None, "left": None, "right": None}

    for fk in frame_keys:
        frame = exp_data.get(fk) or {}
        images = frame.get("images") or []

        # Target starts/refreshes trial context
        for im in images:
            if im.get("id") == "target":
                current = {
                    "target": basename(im.get("src")),
                    "left": None,
                    "right": None,
                }

        # Left/right prompts (keep most recent in case repeated)
        for im in images:
            if im.get("id") == "left":
                current["left"] = basename(im.get("src"))
            elif im.get("id") == "right":
                current["right"] = basename(im.get("src"))

        # Selection: prefer 'selectedImage'; else first clickImage event
        selected_side = frame.get("selectedImage")
        if not selected_side:
            for ev in frame.get("eventTimings", []):
                if (ev.get("eventType") or "").endswith("clickImage"):
                    side = ev.get("imageId")
                    if side in ("left", "right"):
                        selected_side = side
                        break

        if selected_side and current.get("target"):
            trial_index += 1

            tgt = current["target"]
            tgt_lc = (tgt or "").lower()
            img_cat = image_category_from_target(tgt)
            obj_class = object_class_from_target(tgt)

            selected_asset = (
                current.get("left") if selected_side == "left"
                else current.get("right") if selected_side == "right"
                else None
            )
            selected_label = label_from_word_filename(selected_asset)
            correct = 1 if (selected_label and obj_class and selected_label == obj_class) else 0

            trial_type = "practice" if (tgt_lc in PRACTICE_TARGETS_LC or trial_index <= 5) else "test"
            obj_category = object_category_for_test(obj_class) if trial_type == "test" else None

            rows.append({
                "study_uuid": study_uuid,
                "participant_hashid": participant_hashid,
                "child_hashid": child_hashid,
                "child_age": child_age,          # <-- age instead of birthday
                "trial_index": trial_index,
                "trial_type": trial_type,
                "target_image": tgt,
                "image_category": img_cat,
                "object_class": obj_class,
                "object_category": obj_category,
                "left_word": current.get("left"),
                "right_word": current.get("right"),
                "selected_image": selected_side,
                "selected_word": selected_asset,
                "correct": correct,
            })

            current = {"target": None, "left": None, "right": None}

    return rows

# ---------------- main ----------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python parse_lookit_trials.py /path/to/input.json")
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
        "child_age",    # <-- age column in CSV header
        "trial_index",
        "trial_type",
        "target_image",
        "image_category",
        "object_class",
        "object_category",
        "left_word",
        "right_word",
        "selected_image",
        "selected_word",
        "correct",
    ]

    with open(outfile, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in all_rows:
            writer.writerow(r)

    n_practice = sum(1 for r in all_rows if r["trial_type"] == "practice")
    n_test = sum(1 for r in all_rows if r["trial_type"] == "test")
    print(f"[✓] Wrote {len(all_rows)} trials (practice={n_practice}, test={n_test}) → {outfile.name}")

if __name__ == "__main__":
    main()
