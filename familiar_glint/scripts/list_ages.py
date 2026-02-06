import pandas as pd

# --- Load your dataset ---
df = pd.read_csv("/zpool/vladlab/data_drive/child_glint_data/results/Abracadabra--What-is-this-now-_all-responses-identifiable-Results_11_17_25_all.csv")

# --- Extract age in years from the text column ---
df['age_years'] = (
    df['child_age']
      .str.extract(r'(\d+)\s*years')[0]      # get the number before "years"
      .astype(float)
)

# --- Keep only unique children ---
df_uniques = df[['participant_hashid', 'age_years']].drop_duplicates()

# --- Save to CSV ---
out_path = "/zpool/vladlab/data_drive/child_glint_data/results/child_ages.csv"
df_uniques.to_csv(out_path, index=False)

print(f"Saved CSV with {len(df_uniques)} participants to:")
print(out_path)
