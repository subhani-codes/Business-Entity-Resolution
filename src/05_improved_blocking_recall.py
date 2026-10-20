import duckdb
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TRAIN = BASE / "dataset" / "train"

S1_FILE = TRAIN / "train_source1.tsv"
S2_FILE = TRAIN / "train_source2.tsv"
S3_FILE = TRAIN / "train_source3.tsv"
GT_FILE = TRAIN / "train_ground_truth.tsv"

con = duckdb.connect()

print("=" * 70)
print("IMPROVED BLOCKING RECALL EXPERIMENT")
print("=" * 70)


# ------------------------------------------------------------
# NORMALIZATION
# ------------------------------------------------------------

def norm(expr):
    return f"""
        regexp_replace(
            lower(coalesce({expr}, '')),
            '[^a-z0-9]',
            '',
            'g'
        )
    """


# ------------------------------------------------------------
# SOURCE 1
# ------------------------------------------------------------

print("\nLoading Source 1...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s1 AS
SELECT
    entity_id AS s1_id,
    business_name,
    business_address,
    country,

    {norm("business_name")} AS name_norm,
    {norm("business_address")} AS addr_norm,

    regexp_extract(
        {norm("business_address")},
        '[0-9]+'
    ) AS addr_number

FROM read_csv(
    '{S1_FILE.as_posix()}',
    delim='\\t',
    header=true,
    ignore_errors=true
)
""")


# ------------------------------------------------------------
# SOURCE 2 + SOURCE 3
# ------------------------------------------------------------

print("Loading Source 2 + Source 3...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s23 AS

SELECT
    entity_id AS s23_id,
    business_name,
    business_address,
    country,

    {norm("business_name")} AS name_norm,
    {norm("business_address")} AS addr_norm,

    regexp_extract(
        {norm("business_address")},
        '[0-9]+'
    ) AS addr_number

FROM read_csv(
    '{S2_FILE.as_posix()}',
    delim='\\t',
    header=true,
    ignore_errors=true
)

UNION ALL

SELECT
    entity_id AS s23_id,
    business_name,
    business_address,
    country,

    {norm("business_name")} AS name_norm,
    {norm("business_address")} AS addr_norm,

    regexp_extract(
        {norm("business_address")},
        '[0-9]+'
    ) AS addr_number

FROM read_csv(
    '{S3_FILE.as_posix()}',
    delim='\\t',
    header=true,
    ignore_errors=true
)
""")


# ------------------------------------------------------------
# GROUND TRUTH
# ------------------------------------------------------------

print("Loading ground truth...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE gt AS
SELECT
    source1_entity_id AS s1_id,
    matched_entity_ids
FROM read_csv(
    '{GT_FILE.as_posix()}',
    delim='\\t',
    header=true,
    ignore_errors=true
)
""")


# ------------------------------------------------------------
# TRUE PAIRS
# ------------------------------------------------------------

print("Creating true pairs...")

con.execute("""
CREATE OR REPLACE TEMP TABLE true_pairs AS
SELECT
    g.s1_id,
    trim(x) AS s23_id
FROM gt g,
     unnest(
        string_split(
            coalesce(g.matched_entity_ids, ''),
            ','
        )
     ) AS t(x)
WHERE trim(x) <> ''
""")


# ------------------------------------------------------------
# JOIN TRUE PAIRS
# ------------------------------------------------------------

print("Joining true pairs...")

con.execute("""
CREATE OR REPLACE TEMP TABLE pairs AS
SELECT
    p.s1_id,
    p.s23_id,

    s1.country AS country1,
    s23.country AS country23,

    s1.name_norm AS n1,
    s23.name_norm AS n2,

    s1.addr_norm AS a1,
    s23.addr_norm AS a2,

    s1.addr_number AS num1,
    s23.addr_number AS num2

FROM true_pairs p

JOIN s1
    ON s1.s1_id = p.s1_id

JOIN s23
    ON s23.s23_id = p.s23_id
""")


# ============================================================
# BLOCK CONDITIONS
# ============================================================

con.execute("""
CREATE OR REPLACE TEMP TABLE results AS
SELECT
    *,

    -- Existing strong blocks

    (
        n1 <> ''
        AND n1 = n2
    ) AS exact_name,

    (
        a1 <> ''
        AND a1 = a2
    ) AS exact_address,

    (
        length(n1) >= 5
        AND length(n2) >= 5
        AND left(n1,5) = left(n2,5)
    ) AS name_prefix5,

    (
        length(n1) >= 5
        AND length(n2) >= 5
        AND right(n1,5) = right(n2,5)
    ) AS name_suffix5,

    (
        length(n1) >= 6
        AND length(n2) >= 6
        AND left(n1,3) = left(n2,3)
        AND right(n1,3) = right(n2,3)
    ) AS name_signature,

    (
        length(a1) >= 8
        AND length(a2) >= 8
        AND left(a1,8) = left(a2,8)
    ) AS address_prefix8,

    -- NEW: address number

    (
        num1 <> ''
        AND num1 = num2
    ) AS address_number,

    -- NEW: address ending

    (
        length(a1) >= 6
        AND length(a2) >= 6
        AND right(a1,6) = right(a2,6)
    ) AS address_suffix6,

    -- NEW: name short prefix + address number

    (
        length(n1) >= 3
        AND length(n2) >= 3
        AND left(n1,3) = left(n2,3)
        AND num1 <> ''
        AND num1 = num2
    ) AS name3_number,

    -- NEW: address number + address suffix

    (
        num1 <> ''
        AND num1 = num2
        AND length(a1) >= 4
        AND length(a2) >= 4
        AND right(a1,4) = right(a2,4)
    ) AS number_suffix4

FROM pairs
""")


# ============================================================
# EXPERIMENTS
# ============================================================

total = con.execute(
    "SELECT COUNT(*) FROM results"
).fetchone()[0]


def evaluate(label, condition):

    count = con.execute(f"""
        SELECT COUNT(*)
        FROM results
        WHERE {condition}
    """).fetchone()[0]

    recall = count / total * 100

    print(
        f"{label:<48}"
        f"{count:>12,}   "
        f"{recall:6.2f}%"
    )

    return count


print("\n" + "=" * 70)
print("BLOCKING RECALL")
print("=" * 70)

print(f"Total true links: {total:,}\n")


# Existing baseline

evaluate(
    "CURRENT BLOCKS",
    """
    exact_name
    OR exact_address
    OR name_prefix5
    OR name_suffix5
    OR name_signature
    OR address_prefix8
    """
)


# One new feature at a time

evaluate(
    "CURRENT + ADDRESS NUMBER",
    """
    exact_name
    OR exact_address
    OR name_prefix5
    OR name_suffix5
    OR name_signature
    OR address_prefix8
    OR address_number
    """
)


evaluate(
    "CURRENT + ADDRESS SUFFIX6",
    """
    exact_name
    OR exact_address
    OR name_prefix5
    OR name_suffix5
    OR name_signature
    OR address_prefix8
    OR address_suffix6
    """
)


evaluate(
    "CURRENT + NAME3 + NUMBER",
    """
    exact_name
    OR exact_address
    OR name_prefix5
    OR name_suffix5
    OR name_signature
    OR address_prefix8
    OR name3_number
    """
)


evaluate(
    "CURRENT + NUMBER + ADDRESS SUFFIX",
    """
    exact_name
    OR exact_address
    OR name_prefix5
    OR name_suffix5
    OR name_signature
    OR address_prefix8
    OR address_number
    OR address_suffix6
    OR number_suffix4
    """
)


evaluate(
    "ALL NEW BLOCKS",
    """
    exact_name
    OR exact_address
    OR name_prefix5
    OR name_suffix5
    OR name_signature
    OR address_prefix8
    OR address_number
    OR address_suffix6
    OR name3_number
    OR number_suffix4
    """
)


print("\n" + "=" * 70)
print("DONE")
print("=" * 70)