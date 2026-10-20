import duckdb
from pathlib import Path
import time

# ============================================================
# AMAZON ML CHALLENGE 2026
# ADVANCED BLOCKING RECALL EXPERIMENT
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
TRAIN_DIR = BASE_DIR / "dataset" / "train"

print("=" * 75)
print("AMAZON ML CHALLENGE - ADVANCED BLOCKING RECALL")
print("=" * 75)

start = time.time()

con = duckdb.connect()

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
# FILES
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
# LOAD SOURCE 1
# ------------------------------------------------------------

print("\n[1/6] Loading Source 1...")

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
# LOAD SOURCE 2 + SOURCE 3
# ------------------------------------------------------------

print("\n[2/6] Loading Source 2 + Source 3...")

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
# LOAD GROUND TRUTH
# ------------------------------------------------------------

print("\n[3/6] Loading ground truth...")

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


# ------------------------------------------------------------
# EXPLODE GROUND TRUTH
# ------------------------------------------------------------

print("      Creating true links...")

con.execute("""
    CREATE TEMP TABLE true_links AS

    SELECT
        g.source1_entity_id,
        trim(t.match_id) AS candidate_id

    FROM ground_truth g,

    UNNEST(
        string_split(
            coalesce(g.matched_entity_ids, ''),
            ','
        )
    ) AS t(match_id)

    WHERE trim(t.match_id) <> ''
""")

true_count = con.execute(
    "SELECT COUNT(*) FROM true_links"
).fetchone()[0]

print(f"      True links: {true_count:,}")


# ------------------------------------------------------------
# BUILD TRUE PAIRS
# ------------------------------------------------------------

print("\n[4/6] Joining true links with records...")

con.execute("""
    CREATE TEMP TABLE true_pairs AS

    SELECT
        t.source1_entity_id,
        t.candidate_id,

        s.country AS country,

        s.norm_name AS s1_name,
        c.norm_name AS c_name,

        s.norm_address AS s1_address,
        c.norm_address AS c_address

    FROM true_links t

    INNER JOIN s1 s
        ON s.entity_id = t.source1_entity_id

    INNER JOIN candidates c
        ON c.entity_id = t.candidate_id
""")


# ============================================================
# CREATE ADDITIONAL BLOCKING KEYS
# ============================================================

print("\n[5/6] Creating advanced blocking keys...")


# ------------------------------------------------------------
# NAME PREFIX KEYS
# ------------------------------------------------------------

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN s1_name_prefix5 VARCHAR
""")

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN c_name_prefix5 VARCHAR
""")

con.execute("""
    UPDATE true_pairs
    SET
        s1_name_prefix5 = left(s1_name, 5),
        c_name_prefix5 = left(c_name, 5)
""")


# ------------------------------------------------------------
# NAME SUFFIX KEYS
# ------------------------------------------------------------

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN s1_name_suffix5 VARCHAR
""")

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN c_name_suffix5 VARCHAR
""")

con.execute("""
    UPDATE true_pairs
    SET
        s1_name_suffix5 = right(s1_name, 5),
        c_name_suffix5 = right(c_name, 5)
""")


# ------------------------------------------------------------
# NAME CHARACTER SIGNATURE
# ------------------------------------------------------------
#
# Take first 3 + last 3 characters.
#
# This can survive some internal spelling differences.
# ------------------------------------------------------------

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN s1_name_signature VARCHAR
""")

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN c_name_signature VARCHAR
""")

con.execute("""
    UPDATE true_pairs
    SET
        s1_name_signature =
            left(s1_name, 3) || right(s1_name, 3),

        c_name_signature =
            left(c_name, 3) || right(c_name, 3)
""")


# ------------------------------------------------------------
# ADDRESS PREFIX
# ------------------------------------------------------------

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN s1_addr_prefix8 VARCHAR
""")

con.execute("""
    ALTER TABLE true_pairs
    ADD COLUMN c_addr_prefix8 VARCHAR
""")

con.execute("""
    UPDATE true_pairs
    SET
        s1_addr_prefix8 = left(s1_address, 8),
        c_addr_prefix8 = left(c_address, 8)
""")


# ============================================================
# EXPERIMENT HELPER
# ============================================================

def run_experiment(title, condition):

    print("\n" + "-" * 75)
    print(title)
    print("-" * 75)

    query = f"""
        SELECT COUNT(*)
        FROM true_pairs
        WHERE
            country IS NOT NULL
            AND
            ({condition})
    """

    recovered = con.execute(query).fetchone()[0]

    recall = recovered / true_count * 100

    print(f"Recovered true links : {recovered:,}")
    print(f"Recall                : {recall:.2f}%")

    return recovered


# ============================================================
# EXPERIMENT 1
# COUNTRY + NAME PREFIX
# ============================================================

run_experiment(
    "EXPERIMENT 1: COUNTRY + NAME PREFIX 5",
    """
        s1_name_prefix5 <> ''
        AND s1_name_prefix5 = c_name_prefix5
    """
)


# ============================================================
# EXPERIMENT 2
# COUNTRY + NAME SUFFIX
# ============================================================

run_experiment(
    "EXPERIMENT 2: COUNTRY + NAME SUFFIX 5",
    """
        s1_name_suffix5 <> ''
        AND s1_name_suffix5 = c_name_suffix5
    """
)


# ============================================================
# EXPERIMENT 3
# COUNTRY + NAME SIGNATURE
# ============================================================

run_experiment(
    "EXPERIMENT 3: COUNTRY + NAME SIGNATURE",
    """
        s1_name_signature <> ''
        AND s1_name_signature = c_name_signature
    """
)


# ============================================================
# EXPERIMENT 4
# COUNTRY + ADDRESS PREFIX
# ============================================================

run_experiment(
    "EXPERIMENT 4: COUNTRY + ADDRESS PREFIX 8",
    """
        s1_addr_prefix8 <> ''
        AND s1_addr_prefix8 = c_addr_prefix8
    """
)


# ============================================================
# EXPERIMENT 5
# COMBINED NAME BLOCKS
# ============================================================

run_experiment(
    "EXPERIMENT 5: COUNTRY + ANY NAME BLOCK",
    """
        (
            (
                s1_name_prefix5 <> ''
                AND s1_name_prefix5 = c_name_prefix5
            )
            OR
            (
                s1_name_suffix5 <> ''
                AND s1_name_suffix5 = c_name_suffix5
            )
            OR
            (
                s1_name_signature <> ''
                AND s1_name_signature = c_name_signature
            )
        )
    """
)


# ============================================================
# EXPERIMENT 6
# NAME BLOCKS + EXACT ADDRESS
# ============================================================

run_experiment(
    "EXPERIMENT 6: NAME BLOCK + EXACT ADDRESS",
    """
        (
            (
                s1_name_prefix5 <> ''
                AND s1_name_prefix5 = c_name_prefix5
            )
            OR
            (
                s1_name_suffix5 <> ''
                AND s1_name_suffix5 = c_name_suffix5
            )
            OR
            (
                s1_name_signature <> ''
                AND s1_name_signature = c_name_signature
            )
        )
        AND
        s1_address <> ''
        AND
        s1_address = c_address
    """
)


# ============================================================
# EXPERIMENT 7
# COMBINE EVERYTHING
# ============================================================

run_experiment(
    "EXPERIMENT 7: COUNTRY + EXACT OR ADVANCED NAME/ADDRESS BLOCK",
    """
        (
            (
                s1_name = c_name
            )
            OR
            (
                s1_address = c_address
            )
            OR
            (
                s1_name_prefix5 <> ''
                AND s1_name_prefix5 = c_name_prefix5
            )
            OR
            (
                s1_name_suffix5 <> ''
                AND s1_name_suffix5 = c_name_suffix5
            )
            OR
            (
                s1_name_signature <> ''
                AND s1_name_signature = c_name_signature
            )
            OR
            (
                s1_addr_prefix8 <> ''
                AND s1_addr_prefix8 = c_addr_prefix8
            )
        )
    """
)


# ============================================================
# FINAL
# ============================================================

elapsed = time.time() - start

print("\n" + "=" * 75)
print("ADVANCED BLOCKING EXPERIMENT COMPLETE")
print("=" * 75)

print(f"Total true links : {true_count:,}")
print(f"Time             : {elapsed / 60:.1f} minutes")

print("\nIMPORTANT:")
print("These experiments measure recall only.")
print("We will NOT use these broad blocks blindly.")
print("Next we will control candidate explosion and add")
print("RapidFuzz similarity + ML features.")

print("=" * 75)

con.close()