#!/usr/bin/env python3
"""
glint_kids_preprocessing1.py

Usage:
  python glint_kids_preprocessing1.py /path/to/your.json

Output CSV columns:
  study_uuid
  participant_hashid
  child_hashid
  child_birthday        # <-- replaced age_rounded with birthday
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
    child_birthday = child.get("birthday")  # <-- use birthday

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

            selected_asset = current.get("left") if selected_side == "left" else current.get("right") if selected_side == "right" else None
            selected_label = label_from_word_filename(selected_asset)
            correct = 1 if (selected_label and obj_class and selected_label == obj_class) else 0

            trial_type = "practice" if (tgt_lc in PRACTICE_TARGETS_LC or trial_index <= 5) else "test"
            obj_category = object_category_for_test(obj_class) if trial_type == "test" else None

            rows.append({
                "study_uuid": study_uuid,
                "participant_hashid": participant_hashid,
                "child_hashid": child_hashid,
                "child_birthday": child_birthday,         # <-- here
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
        "child_birthday",   # <-- in CSV header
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
