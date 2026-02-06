#!/usr/bin/env python3

import sys
import json
from pathlib import Path
from datetime import date, datetime
import calendar

def normalize_responses(data):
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
        months -= 1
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

def main():
    if len(sys.argv) < 2:
        print("Usage: python print_child_date_age.py /path/to/input.json")
        sys.exit(1)

    infile = Path(sys.argv[1]).expanduser().resolve()
    if not infile.exists():
        print(f"File not found: {infile}")
        sys.exit(1)

    with open(infile, "r") as f:
        data = json.load(f)

    responses = normalize_responses(data)

    print("child_hashid,date_created,child_age")
    for resp in responses:
        child = resp.get("child") or {}
        child_hashid = child.get("hashed_id") or child.get("hashid")
        child_birthday = child.get("birthday")

        response_meta = resp.get("response") or {}
        date_created = response_meta.get("date_created")

        child_age = compute_age_ymd(child_birthday, date_created)

        print(f"{child_hashid},{date_created},{child_age}")

if __name__ == "__main__":
    main()
