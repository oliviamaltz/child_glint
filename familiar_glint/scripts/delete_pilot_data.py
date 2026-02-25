import pandas as pd
from pathlib import Path

# -------- EDIT THESE PATHS --------
INPUT_CSV  = Path("/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/familiar_glint/results_raw/Abracadabra--What-is-this-now-_all-responses-identifiable_familiar_official_all_02_24_26.csv")
OUTPUT_CSV = Path("/zpool/vladlab/data_drive/child_glint_data/child_glint_protected/familiar_glint/results_raw/Abracadabra--What-is-this-now-_all-responses-identifiable_familiar_official_5yo_02_24_26.csv")

# -------- EDIT THIS LIST --------
EXCLUDE_CHILD_HASHIDS = {
    "6RLSGU",
    "DQCQFP",
    "SXERLY",
    "DGdWD3",
    "YRWYLZ",
    "F334Zc",
    "cQ3CTQ",
    "2c4F43",
    "AP3HR4",
    "4BcN3E",
    # add as many as you want
}

# --------------------------------

# Load CSV
df = pd.read_csv(INPUT_CSV)

original_n = len(df)

# 1) Drop 3- and 4-year-olds
df_filtered = df[
    ~df["child_age"]
        .astype(str)
        .str.contains(r"\b(3|4) years\b", regex=True)
]

# 2) Drop rows with excluded child_hashids
df_filtered = df_filtered[
    ~df_filtered["child_hashid"].isin(EXCLUDE_CHILD_HASHIDS)
]

# Save filtered CSV
df_filtered.to_csv(OUTPUT_CSV, index=False)

print(f"Original rows: {original_n}")
print(f"Remaining rows: {len(df_filtered)}")
print(f"Removed rows: {original_n - len(df_filtered)}")
print(f"Saved to: {OUTPUT_CSV}")
