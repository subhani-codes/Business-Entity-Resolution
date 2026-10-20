import pandas as pd
from pathlib import Path

BASE = Path("dataset")


def inspect_file(path):
    print("\n" + "=" * 70)
    print("FILE:", path)
    print("=" * 70)

    df = pd.read_csv(path, sep="\t")

    print("\nRows:", len(df))
    print("Columns:", list(df.columns))

    print("\nMissing values:")
    print(df.isnull().sum())

    if "country" in df.columns:
        print("\nCountry distribution:")
        print(df["country"].value_counts(dropna=False))

    if "business_name" in df.columns:
        print("\nSample business names:")
        for x in df["business_name"].dropna().head(5):
            print(" -", x)

    if "business_address" in df.columns:
        print("\nSample addresses:")
        for x in df["business_address"].dropna().head(5):
            print(" -", x)

    print("\nFirst 3 rows:")
    print(df.head(3).to_string(index=False))


# ---------------------------------------------------------
# TRAIN DATA
# ---------------------------------------------------------

train_files = [
    BASE / "train" / "train_source1.tsv",
    BASE / "train" / "train_source2.tsv",
    BASE / "train" / "train_source3.tsv",
    BASE / "train" / "train_ground_truth.tsv",
]

print("\n\n################ TRAIN DATA ################")

for file in train_files:
    inspect_file(file)


# ---------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------

test_files = [
    BASE / "test" / "test_source1.tsv",
    BASE / "test" / "test_source2.tsv",
    BASE / "test" / "test_source3.tsv",
]

print("\n\n################ TEST DATA ################")

for file in test_files:
    inspect_file(file)


print("\n\nDONE.")