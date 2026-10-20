import duckdb
from pathlib import Path

# ============================================================
# CONFIG
# ============================================================

BASE = Path(__file__).resolve().parent.parent
DATASET = BASE / "dataset"
TRAIN = DATASET / "train"

S1_FILE = TRAIN / "train_source1.tsv"
S2_FILE = TRAIN / "train_source2.tsv"
S3_FILE = TRAIN / "train_source3.tsv"
GT_FILE = TRAIN / "train_ground_truth.tsv"

# ============================================================
# NORMALIZATION
# ============================================================

def normalize_name(expr):
    return f"""
        regexp_replace(
            lower(coalesce({expr}, '')),
            '[^a-z0-9]',
            '',
            'g'
        )
    """


def normalize_address(expr):
    return f"""
        regexp_replace(
            lower(coalesce({expr}, '')),
            '[^a-z0-9]',
            '',
            'g'
        )
    """


con = duckdb.connect()

print("=" * 70)
print("ANALYZING MISSED TRUE MATCHES")
print("=" * 70)

# ============================================================
# LOAD DATA
# ============================================================

print("\nLoading training data...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s1 AS
SELECT
    entity_id AS s1_id,
    business_name,
    business_address,
    country,
    {normalize_name("business_name")} AS name_norm,
    {normalize_address("business_address")} AS addr_norm
FROM read_csv(
    '{S1_FILE.as_posix()}',
    delim='\\t',
    header=true,
    ignore_errors=true
)
""")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s23 AS

SELECT
    entity_id AS s23_id,
    business_name,
    business_address,
    country,
    {normalize_name("business_name")} AS name_norm,
    {normalize_address("business_address")} AS addr_norm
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
    {normalize_name("business_name")} AS name_norm,
    {normalize_address("business_address")} AS addr_norm
FROM read_csv(
    '{S3_FILE.as_posix()}',
    delim='\\t',
    header=true,
    ignore_errors=true
)
""")

# ============================================================
# GROUND TRUTH
# ============================================================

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

# ============================================================
# TRUE PAIRS
# ============================================================

print("Creating true pairs...")

con.execute("""
CREATE OR REPLACE TEMP TABLE true_pairs AS
SELECT
    g.s1_id,
    trim(x) AS s23_id
FROM gt g,
     unnest(string_split(coalesce(g.matched_entity_ids, ''), ',')) AS t(x)
WHERE trim(x) <> ''
""")

# ============================================================
# ADD SOURCE DATA TO TRUE PAIRS
# ============================================================

print("Joining source records...")

con.execute("""
CREATE OR REPLACE TEMP TABLE pairs AS
SELECT
    p.s1_id,
    p.s23_id,

    s1.business_name AS s1_name,
    s1.business_address AS s1_addr,
    s1.country AS s1_country,
    s1.name_norm AS s1_name_norm,
    s1.addr_norm AS s1_addr_norm,

    s23.business_name AS s23_name,
    s23.business_address AS s23_addr,
    s23.country AS s23_country,
    s23.name_norm AS s23_name_norm,
    s23.addr_norm AS s23_addr_norm

FROM true_pairs p

JOIN s1
    ON s1.s1_id = p.s1_id

JOIN s23
    ON s23.s23_id = p.s23_id
""")

# ============================================================
# CURRENT BLOCKING RULE
# ============================================================

print("Calculating current blocking coverage...")

con.execute("""
CREATE OR REPLACE TEMP TABLE analyzed AS
SELECT
    *,

    -- Exact name
    (
        s1_name_norm <> ''
        AND s1_name_norm = s23_name_norm
    ) AS exact_name,

    -- Exact address
    (
        s1_addr_norm <> ''
        AND s1_addr_norm = s23_addr_norm
    ) AS exact_addr,

    -- Name prefix
    (
        length(s1_name_norm) >= 5
        AND length(s23_name_norm) >= 5
        AND left(s1_name_norm, 5) = left(s23_name_norm, 5)
    ) AS name_prefix5,

    -- Name suffix
    (
        length(s1_name_norm) >= 5
        AND length(s23_name_norm) >= 5
        AND right(s1_name_norm, 5) = right(s23_name_norm, 5)
    ) AS name_suffix5,

    -- Name signature
    (
        length(s1_name_norm) >= 6
        AND length(s23_name_norm) >= 6
        AND left(s1_name_norm, 3) = left(s23_name_norm, 3)
        AND right(s1_name_norm, 3) = right(s23_name_norm, 3)
    ) AS name_signature,

    -- Address prefix
    (
        length(s1_addr_norm) >= 8
        AND length(s23_addr_norm) >= 8
        AND left(s1_addr_norm, 8) = left(s23_addr_norm, 8)
    ) AS addr_prefix8

FROM pairs
""")

# ============================================================
# MISSED BY CURRENT BLOCKING
# ============================================================

con.execute("""
CREATE OR REPLACE TEMP TABLE missed AS
SELECT *
FROM analyzed
WHERE NOT (
    exact_name
    OR exact_addr
    OR name_prefix5
    OR name_suffix5
    OR name_signature
    OR addr_prefix8
)
""")

total = con.execute("SELECT COUNT(*) FROM analyzed").fetchone()[0]
missed = con.execute("SELECT COUNT(*) FROM missed").fetchone()[0]

print("\n" + "=" * 70)
print("CURRENT RESULTS")
print("=" * 70)

print(f"Total true links       : {total:,}")
print(f"Already recovered     : {total - missed:,}")
print(f"Still missed          : {missed:,}")
print(f"Missed percentage     : {missed / total * 100:.2f}%")

# ============================================================
# NAME CHARACTER PATTERNS
# ============================================================

print("\n" + "=" * 70)
print("NAME PATTERN ANALYSIS")
print("=" * 70)

queries = [
    ("same first 2 chars", """
        length(s1_name_norm) >= 2
        AND length(s23_name_norm) >= 2
        AND left(s1_name_norm,2) = left(s23_name_norm,2)
    """),

    ("same first 3 chars", """
        length(s1_name_norm) >= 3
        AND length(s23_name_norm) >= 3
        AND left(s1_name_norm,3) = left(s23_name_norm,3)
    """),

    ("same first 4 chars", """
        length(s1_name_norm) >= 4
        AND length(s23_name_norm) >= 4
        AND left(s1_name_norm,4) = left(s23_name_norm,4)
    """),

    ("same last 2 chars", """
        length(s1_name_norm) >= 2
        AND length(s23_name_norm) >= 2
        AND right(s1_name_norm,2) = right(s23_name_norm,2)
    """),

    ("same last 3 chars", """
        length(s1_name_norm) >= 3
        AND length(s23_name_norm) >= 3
        AND right(s1_name_norm,3) = right(s23_name_norm,3)
    """),

    ("same last 4 chars", """
        length(s1_name_norm) >= 4
        AND length(s23_name_norm) >= 4
        AND right(s1_name_norm,4) = right(s23_name_norm,4)
    """),

    ("name length difference <= 1", """
        abs(length(s1_name_norm) - length(s23_name_norm)) <= 1
    """),

    ("name length difference <= 2", """
        abs(length(s1_name_norm) - length(s23_name_norm)) <= 2
    """),
]

for label, condition in queries:
    count = con.execute(f"""
        SELECT COUNT(*)
        FROM missed
        WHERE {condition}
    """).fetchone()[0]

    pct = count / missed * 100 if missed else 0

    print(f"{label:<32} {count:>10,}   ({pct:6.2f}%)")

# ============================================================
# ADDRESS PATTERNS
# ============================================================

print("\n" + "=" * 70)
print("ADDRESS PATTERN ANALYSIS")
print("=" * 70)

address_queries = [
    ("same first 4 chars", """
        length(s1_addr_norm) >= 4
        AND length(s23_addr_norm) >= 4
        AND left(s1_addr_norm,4) = left(s23_addr_norm,4)
    """),

    ("same first 6 chars", """
        length(s1_addr_norm) >= 6
        AND length(s23_addr_norm) >= 6
        AND left(s1_addr_norm,6) = left(s23_addr_norm,6)
    """),

    ("same last 4 chars", """
        length(s1_addr_norm) >= 4
        AND length(s23_addr_norm) >= 4
        AND right(s1_addr_norm,4) = right(s23_addr_norm,4)
    """),

    ("same last 6 chars", """
        length(s1_addr_norm) >= 6
        AND length(s23_addr_norm) >= 6
        AND right(s1_addr_norm,6) = right(s23_addr_norm,6)
    """),

    ("address length difference <= 2", """
        abs(length(s1_addr_norm) - length(s23_addr_norm)) <= 2
    """),

    ("address length difference <= 5", """
        abs(length(s1_addr_norm) - length(s23_addr_norm)) <= 5
    """),
]

for label, condition in address_queries:
    count = con.execute(f"""
        SELECT COUNT(*)
        FROM missed
        WHERE {condition}
    """).fetchone()[0]

    pct = count / missed * 100 if missed else 0

    print(f"{label:<32} {count:>10,}   ({pct:6.2f}%)")

# ============================================================
# DIGIT / STREET NUMBER ANALYSIS
# ============================================================

print("\n" + "=" * 70)
print("ADDRESS NUMBER ANALYSIS")
print("=" * 70)

digit_queries = [
    ("same first number", """
        regexp_extract(s1_addr_norm, '[0-9]+')
        =
        regexp_extract(s23_addr_norm, '[0-9]+')
        AND regexp_extract(s1_addr_norm, '[0-9]+') <> ''
    """),

    ("same 4-digit sequence", """
        regexp_extract(s1_addr_norm, '[0-9]{4}')
        =
        regexp_extract(s23_addr_norm, '[0-9]{4}')
        AND regexp_extract(s1_addr_norm, '[0-9]{4}') <> ''
    """),

    ("same 5-digit sequence", """
        regexp_extract(s1_addr_norm, '[0-9]{5}')
        =
        regexp_extract(s23_addr_norm, '[0-9]{5}')
        AND regexp_extract(s1_addr_norm, '[0-9]{5}') <> ''
    """),
]

for label, condition in digit_queries:
    count = con.execute(f"""
        SELECT COUNT(*)
        FROM missed
        WHERE {condition}
    """).fetchone()[0]

    pct = count / missed * 100 if missed else 0

    print(f"{label:<32} {count:>10,}   ({pct:6.2f}%)")

# ============================================================
# MISSING FIELD ANALYSIS
# ============================================================

print("\n" + "=" * 70)
print("MISSING FIELD ANALYSIS")
print("=" * 70)

missing_queries = [
    ("S1 name empty", "s1_name_norm = ''"),
    ("S23 name empty", "s23_name_norm = ''"),
    ("S1 address empty", "s1_addr_norm = ''"),
    ("S23 address empty", "s23_addr_norm = ''"),
]

for label, condition in missing_queries:
    count = con.execute(f"""
        SELECT COUNT(*)
        FROM missed
        WHERE {condition}
    """).fetchone()[0]

    pct = count / missed * 100 if missed else 0

    print(f"{label:<32} {count:>10,}   ({pct:6.2f}%)")

# ============================================================
# SAMPLE MISSED MATCHES
# ============================================================

print("\n" + "=" * 70)
print("SAMPLE MISSED TRUE MATCHES")
print("=" * 70)

samples = con.execute("""
SELECT
    s1_id,
    s23_id,
    s1_name,
    s23_name,
    s1_addr,
    s23_addr,
    s1_country
FROM missed
USING SAMPLE 30
""").fetchall()

for i, row in enumerate(samples, 1):
    print(f"\n--- SAMPLE {i} ---")
    print("S1 ID       :", row[0])
    print("S23 ID      :", row[1])
    print("S1 NAME     :", row[2])
    print("S23 NAME    :", row[3])
    print("S1 ADDRESS  :", row[4])
    print("S23 ADDRESS :", row[5])
    print("COUNTRY     :", row[6])

print("\n" + "=" * 70)
print("ANALYSIS COMPLETE")
print("=" * 70)

# ============================================================
# TOKEN OVERLAP ANALYSIS
# ============================================================

print("\n" + "=" * 70)
print("TOKEN OVERLAP ANALYSIS")
print("=" * 70)

# Create tokenized names while removing common legal suffixes.
con.execute("""
CREATE OR REPLACE TEMP TABLE missed_tokens AS
SELECT
    *,

    regexp_replace(
        lower(coalesce(s1_name, '')),
        '\\b(private|limited|pvt|ltd|llc|llp|inc|incorporated|corp|corporation|company|co|pllc)\\b',
        '',
        'g'
    ) AS s1_name_tokens,

    regexp_replace(
        lower(coalesce(s23_name, '')),
        '\\b(private|limited|pvt|ltd|llc|llp|inc|incorporated|corp|corporation|company|co|pllc)\\b',
        '',
        'g'
    ) AS s23_name_tokens

FROM missed
""")

# ------------------------------------------------------------
# Character-based token overlap using shared substrings
# ------------------------------------------------------------

token_patterns = [
    ("same first 3 name chars after cleaning", """
        left(
            regexp_replace(
                s1_name_tokens,
                '[^a-z0-9]',
                '',
                'g'
            ),
            3
        )
        =
        left(
            regexp_replace(
                s23_name_tokens,
                '[^a-z0-9]',
                '',
                'g'
            ),
            3
        )
    """),

    ("same first 4 name chars after cleaning", """
        left(
            regexp_replace(
                s1_name_tokens,
                '[^a-z0-9]',
                '',
                'g'
            ),
            4
        )
        =
        left(
            regexp_replace(
                s23_name_tokens,
                '[^a-z0-9]',
                '',
                'g'
            ),
            4
        )
    """),
]

for label, condition in token_patterns:

    count = con.execute(f"""
        SELECT COUNT(*)
        FROM missed_tokens
        WHERE {condition}
    """).fetchone()[0]

    pct = count / missed * 100 if missed else 0

    print(f"{label:<45} {count:>10,} ({pct:6.2f}%)")


# ============================================================
# ADDRESS NUMBER + ADDRESS TAIL
# ============================================================

print("\n" + "=" * 70)
print("COMBINED ADDRESS SIGNALS")
print("=" * 70)

combined_queries = [

    ("same first number + similar address length", """
        regexp_extract(s1_addr_norm, '[0-9]+')
        =
        regexp_extract(s23_addr_norm, '[0-9]+')
        AND
        abs(length(s1_addr_norm) - length(s23_addr_norm)) <= 5
        AND regexp_extract(s1_addr_norm, '[0-9]+') <> ''
    """),

    ("same first number + same address ending", """
        regexp_extract(s1_addr_norm, '[0-9]+')
        =
        regexp_extract(s23_addr_norm, '[0-9]+')
        AND
        right(s1_addr_norm, 4) = right(s23_addr_norm, 4)
        AND regexp_extract(s1_addr_norm, '[0-9]+') <> ''
    """),

    ("same address ending + similar length", """
        right(s1_addr_norm, 6) = right(s23_addr_norm, 6)
        AND
        abs(length(s1_addr_norm) - length(s23_addr_norm)) <= 5
    """),
]

for label, condition in combined_queries:

    count = con.execute(f"""
        SELECT COUNT(*)
        FROM missed
        WHERE {condition}
    """).fetchone()[0]

    pct = count / missed * 100 if missed else 0

    print(f"{label:<45} {count:>10,} ({pct:6.2f}%)")


# ============================================================
# COUNTRY DISTRIBUTION OF MISSED MATCHES
# ============================================================

print("\n" + "=" * 70)
print("MISSED MATCHES BY COUNTRY")
print("=" * 70)

country_rows = con.execute("""
SELECT
    s1_country,
    COUNT(*) AS missed_count
FROM missed
GROUP BY s1_country
ORDER BY missed_count DESC
""").fetchall()

for country, count in country_rows:

    pct = count / missed * 100 if missed else 0

    print(
        f"{str(country):<15} "
        f"{count:>10,} "
        f"({pct:6.2f}%)"
    )