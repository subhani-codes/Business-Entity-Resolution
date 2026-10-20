import duckdb
from pathlib import Path
import time

# ============================================================
# AMAZON ML CHALLENGE 2026
# BLOCKING RECALL EXPERIMENT
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
TRAIN_DIR = BASE_DIR / "dataset" / "train"

print("=" * 75)
print("AMAZON ML CHALLENGE - BLOCKING RECALL EXPERIMENT")
print("=" * 75)

start = time.time()

con = duckdb.connect()

# Reduce memory pressure
con.execute("SET threads=4")
con.execute("SET preserve_insertion_order=false")


# ------------------------------------------------------------
# NORMALIZATION
# ------------------------------------------------------------

def norm_expr(column):
    return f"""
        lower(
            regexp_replace(
                coalesce({column}, ''),
                '[^\\\\p{{L}}\\\\p{{N}}]',
                '',
                'g'
            )
        )
    """


# ------------------------------------------------------------
# FILE PATHS
# ------------------------------------------------------------

s1_file = str(
    TRAIN_DIR / "train_source1.tsv"
).replace("\\", "/")

s2_file = str(
    TRAIN_DIR / "train_source2.tsv"
).replace("\\", "/")

s3_file = str(
    TRAIN_DIR / "train_source3.tsv"
).replace("\\", "/")

gt_file = str(
    TRAIN_DIR / "train_ground_truth.tsv"
).replace("\\", "/")


# ------------------------------------------------------------
# 1. LOAD SOURCE 1
# ------------------------------------------------------------

print("\n[1/5] Loading Source 1...")

con.execute(f"""
    CREATE TEMP TABLE s1 AS
    SELECT
        entity_id,
        business_name,
        business_address,
        country,
        {norm_expr("business_name")} AS norm_name,
        {norm_expr("business_address")} AS norm_address
    FROM read_csv(
        '{s1_file}',
        delim='\\t',
        header=true,
        quote='',
        escape=''
    )
""")

s1_count = con.execute(
    "SELECT COUNT(*) FROM s1"
).fetchone()[0]

print(f"      Source 1: {s1_count:,}")


# ------------------------------------------------------------
# 2. LOAD SOURCE 2 + SOURCE 3
# ------------------------------------------------------------

print("\n[2/5] Loading Source 2 + Source 3...")

con.execute(f"""
    CREATE TEMP TABLE candidates AS

    SELECT
        entity_id,
        business_name,
        business_address,
        country,
        {norm_expr("business_name")} AS norm_name,
        {norm_expr("business_address")} AS norm_address
    FROM read_csv(
        '{s2_file}',
        delim='\\t',
        header=true,
        quote='',
        escape=''
    )

    UNION ALL

    SELECT
        entity_id,
        business_name,
        business_address,
        country,
        {norm_expr("business_name")} AS norm_name,
        {norm_expr("business_address")} AS norm_address
    FROM read_csv(
        '{s3_file}',
        delim='\\t',
        header=true,
        quote='',
        escape=''
    )
""")

candidate_count = con.execute(
    "SELECT COUNT(*) FROM candidates"
).fetchone()[0]

print(f"      Source 2 + 3: {candidate_count:,}")


# ------------------------------------------------------------
# 3. LOAD GROUND TRUTH
# ------------------------------------------------------------

print("\n[3/5] Loading ground truth...")

con.execute(f"""
    CREATE TEMP TABLE ground_truth AS
    SELECT
        source1_entity_id,
        matched_entity_ids
    FROM read_csv(
        '{gt_file}',
        delim='\\t',
        header=true,
        quote='',
        escape=''
    )
""")

gt_count = con.execute(
    "SELECT COUNT(*) FROM ground_truth"
).fetchone()[0]

print(f"      Ground truth rows: {gt_count:,}")


# ------------------------------------------------------------
# EXPLODE TRUE MATCHES
# ------------------------------------------------------------

print("\n      Preparing true match links...")

con.execute("""
    CREATE TEMP TABLE true_links AS

    SELECT
        g.source1_entity_id,
        trim(match_id) AS candidate_id
    FROM ground_truth g,
    UNNEST(
        string_split(
            coalesce(g.matched_entity_ids, ''),
            ','
        )
    ) AS t(match_id)

    WHERE trim(match_id) <> ''
""")

true_link_count = con.execute(
    "SELECT COUNT(*) FROM true_links"
).fetchone()[0]

print(f"      True links: {true_link_count:,}")


# ------------------------------------------------------------
# JOIN TRUE LINKS WITH ACTUAL BUSINESS RECORDS
# ------------------------------------------------------------

print("\n      Joining true links with business records...")

con.execute("""
    CREATE TEMP TABLE true_pairs AS

    SELECT
        t.source1_entity_id,
        t.candidate_id,

        s.country AS s1_country,
        s.norm_name AS s1_name,
        s.norm_address AS s1_address,

        c.country AS c_country,
        c.norm_name AS c_name,
        c.norm_address AS c_address

    FROM true_links t

    INNER JOIN s1 s
        ON s.entity_id = t.source1_entity_id

    INNER JOIN candidates c
        ON c.entity_id = t.candidate_id
""")


# ------------------------------------------------------------
# BASIC INFORMATION
# ------------------------------------------------------------

print("\n[4/5] Running blocking experiments...")


# ============================================================
# EXPERIMENT 1
# COUNTRY + EXACT NORMALIZED NAME
# ============================================================

print("\n" + "-" * 75)
print("EXPERIMENT 1: COUNTRY + EXACT NORMALIZED NAME")
print("-" * 75)

name_recovered = con.execute("""
    SELECT COUNT(*)
    FROM true_pairs
    WHERE
        s1_country = c_country
        AND s1_name <> ''
        AND s1_name = c_name
""").fetchone()[0]

name_recall = (
    name_recovered / true_link_count * 100
)

print(f"Recovered true links : {name_recovered:,}")
print(f"Recall                : {name_recall:.2f}%")


# ============================================================
# EXPERIMENT 2
# COUNTRY + EXACT NORMALIZED ADDRESS
# ============================================================

print("\n" + "-" * 75)
print("EXPERIMENT 2: COUNTRY + EXACT NORMALIZED ADDRESS")
print("-" * 75)

address_recovered = con.execute("""
    SELECT COUNT(*)
    FROM true_pairs
    WHERE
        s1_country = c_country
        AND s1_address <> ''
        AND s1_address = c_address
""").fetchone()[0]

address_recall = (
    address_recovered / true_link_count * 100
)

print(f"Recovered true links : {address_recovered:,}")
print(f"Recall                : {address_recall:.2f}%")


# ============================================================
# EXPERIMENT 3
# COUNTRY + NAME OR ADDRESS
# ============================================================

print("\n" + "-" * 75)
print("EXPERIMENT 3: COUNTRY + NAME OR ADDRESS")
print("-" * 75)

name_or_address = con.execute("""
    SELECT COUNT(*)
    FROM true_pairs
    WHERE
        s1_country = c_country
        AND
        (
            (
                s1_name <> ''
                AND s1_name = c_name
            )
            OR
            (
                s1_address <> ''
                AND s1_address = c_address
            )
        )
""").fetchone()[0]

name_or_address_recall = (
    name_or_address / true_link_count * 100
)

print(f"Recovered true links : {name_or_address:,}")
print(f"Recall                : {name_or_address_recall:.2f}%")


# ============================================================
# EXPERIMENT 4
# COUNTRY + NAME AND ADDRESS
# ============================================================

print("\n" + "-" * 75)
print("EXPERIMENT 4: COUNTRY + NAME AND ADDRESS")
print("-" * 75)

name_and_address = con.execute("""
    SELECT COUNT(*)
    FROM true_pairs
    WHERE
        s1_country = c_country
        AND s1_name <> ''
        AND s1_address <> ''
        AND s1_name = c_name
        AND s1_address = c_address
""").fetchone()[0]

name_and_address_recall = (
    name_and_address / true_link_count * 100
)

print(f"Recovered true links : {name_and_address:,}")
print(f"Recall                : {name_and_address_recall:.2f}%")


# ============================================================
# EXPERIMENT 5
# COUNTRY AGREEMENT
# ============================================================

print("\n" + "-" * 75)
print("EXPERIMENT 5: COUNTRY AGREEMENT")
print("-" * 75)

country_recovered = con.execute("""
    SELECT COUNT(*)
    FROM true_pairs
    WHERE s1_country = c_country
""").fetchone()[0]

country_recall = (
    country_recovered / true_link_count * 100
)

print(f"Recovered true links : {country_recovered:,}")
print(f"Recall                : {country_recall:.2f}%")


# ============================================================
# EXPERIMENT 6
# EXACT NAME OR ADDRESS + COUNTRY
# WITH NON-EMPTY VALUES
# ============================================================

print("\n" + "-" * 75)
print("EXPERIMENT 6: NAME OR ADDRESS + COUNTRY")
print("-" * 75)

# Count unique true links recovered.
# This is equivalent to Experiment 3 but explicitly reports
# the number of unrecovered links too.

unrecovered = true_link_count - name_or_address

print(f"Recovered true links : {name_or_address:,}")
print(f"Unrecovered links    : {unrecovered:,}")
print(f"Recall                : {name_or_address_recall:.2f}%")
print(f"Missing recall        : {100 - name_or_address_recall:.2f}%")


# ============================================================
# SUMMARY
# ============================================================

print("\n" + "=" * 75)
print("BLOCKING RECALL SUMMARY")
print("=" * 75)

print(f"Total true links                 : {true_link_count:,}")
print()
print(f"Exact NAME recall                : {name_recall:.2f}%")
print(f"Exact ADDRESS recall             : {address_recall:.2f}%")
print(f"NAME OR ADDRESS recall           : {name_or_address_recall:.2f}%")
print(f"NAME AND ADDRESS recall          : {name_and_address_recall:.2f}%")
print(f"COUNTRY agreement                : {country_recall:.2f}%")
print()

print("Interpretation:")
print("  - Country is a strong blocking condition.")
print("  - Exact name/address alone are not enough.")
print("  - The unrecovered links need additional blocking keys.")
print("  - Those additional keys will be designed next.")
print()

elapsed = time.time() - start

print(f"Experiment time: {elapsed / 60:.1f} minutes")

print("=" * 75)
print("RECALL EXPERIMENT COMPLETE")
print("=" * 75)

con.close()