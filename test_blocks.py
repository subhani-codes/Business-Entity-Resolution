import duckdb

print("\n" + "=" * 75)
print("AMAZON ML CHALLENGE - BLOCKING RECALL TEST")
print("=" * 75)

con = duckdb.connect()

# ---------------------------------------------------------
# NORMALIZATION
# ---------------------------------------------------------

def norm(column):
    return f"""
        regexp_replace(
            lower(coalesce({column}, '')),
            '[^\\\\p{{L}}\\\\p{{N}}]',
            '',
            'g'
        )
    """


name_expr = norm("business_name")
address_expr = norm("business_address")


# ---------------------------------------------------------
# SOURCE 1
# ---------------------------------------------------------

print("\nLoading Source 1...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s1 AS
SELECT
    entity_id,
    country,
    {name_expr} AS norm_name,
    {address_expr} AS norm_address
FROM read_csv(
    'dataset/train/train_source1.tsv',
    delim='\\t',
    header=true,
    nullstr=''
);
""")


# ---------------------------------------------------------
# SOURCE 2 + SOURCE 3
# ---------------------------------------------------------

print("Loading Source 2 + Source 3...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s23 AS

SELECT
    entity_id,
    country,
    {name_expr} AS norm_name,
    {address_expr} AS norm_address
FROM read_csv(
    'dataset/train/train_source2.tsv',
    delim='\\t',
    header=true,
    nullstr=''
)

UNION ALL

SELECT
    entity_id,
    country,
    {name_expr} AS norm_name,
    {address_expr} AS norm_address
FROM read_csv(
    'dataset/train/train_source3.tsv',
    delim='\\t',
    header=true,
    nullstr=''
);
""")


# ---------------------------------------------------------
# TRUE MATCHES
# ---------------------------------------------------------

print("Loading ground truth...")

con.execute("""
CREATE OR REPLACE TEMP TABLE truth AS
SELECT
    source1_entity_id,
    UNNEST(string_split(matched_entity_ids, ',')) AS matched_entity_id
FROM read_csv(
    'dataset/train/train_ground_truth.tsv',
    delim='\\t',
    header=true,
    nullstr=''
)
WHERE matched_entity_ids IS NOT NULL
  AND trim(matched_entity_ids) <> '';
""")


# ---------------------------------------------------------
# JOIN TRUE MATCHES WITH BUSINESS DATA
# ---------------------------------------------------------

print("Joining true matches with business records...")
print("This is the important part. Please wait...\n")

con.execute("""
CREATE OR REPLACE TEMP TABLE true_pairs AS
SELECT
    t.source1_entity_id,
    t.matched_entity_id,

    s1.country AS s1_country,
    s23.country AS s23_country,

    s1.norm_name AS s1_name,
    s23.norm_name AS s23_name,

    s1.norm_address AS s1_address,
    s23.norm_address AS s23_address

FROM truth t

JOIN s1
    ON t.source1_entity_id = s1.entity_id

JOIN s23
    ON t.matched_entity_id = s23.entity_id;
""")


# ---------------------------------------------------------
# COVERAGE ANALYSIS
# ---------------------------------------------------------

print("=" * 75)
print("TRUE MATCH RECOVERY")
print("=" * 75)

query = """
SELECT
    COUNT(*) AS total_links,

    SUM(
        CASE
            WHEN s1_country = s23_country
             AND s1_name <> ''
             AND s1_name = s23_name
            THEN 1 ELSE 0
        END
    ) AS exact_name,

    SUM(
        CASE
            WHEN s1_country = s23_country
             AND s1_address <> ''
             AND s1_address = s23_address
            THEN 1 ELSE 0
        END
    ) AS exact_address,

    SUM(
        CASE
            WHEN s1_country = s23_country
             AND (
                 (
                     s1_name <> ''
                     AND s1_name = s23_name
                 )
                 OR
                 (
                     s1_address <> ''
                     AND s1_address = s23_address
                 )
             )
            THEN 1 ELSE 0
        END
    ) AS name_or_address,

    SUM(
        CASE
            WHEN s1_country = s23_country
             AND s1_name <> ''
             AND s1_name = s23_name
             AND s1_address <> ''
             AND s1_address = s23_address
            THEN 1 ELSE 0
        END
    ) AS name_and_address

FROM true_pairs;
"""

total, exact_name, exact_address, name_or_address, name_and_address = \
    con.execute(query).fetchone()


def percentage(value):
    return (value / total) * 100 if total else 0


print(f"\nTotal true links       : {total:,}")

print(
    f"\nExact normalized NAME : "
    f"{exact_name:,} "
    f"({percentage(exact_name):.2f}%)"
)

print(
    f"Exact normalized ADDR : "
    f"{exact_address:,} "
    f"({percentage(exact_address):.2f}%)"
)

print(
    f"NAME OR ADDRESS        : "
    f"{name_or_address:,} "
    f"({percentage(name_or_address):.2f}%)"
)

print(
    f"NAME AND ADDRESS       : "
    f"{name_and_address:,} "
    f"({percentage(name_and_address):.2f}%)"
)


# ---------------------------------------------------------
# COUNTRY CONSISTENCY
# ---------------------------------------------------------

country_matches = con.execute("""
SELECT
    SUM(CASE WHEN s1_country = s23_country THEN 1 ELSE 0 END),
    COUNT(*)
FROM true_pairs;
""").fetchone()

print(
    f"\nCountry agreement      : "
    f"{country_matches[0]:,} "
    f"({country_matches[0] / country_matches[1] * 100:.2f}%)"
)


# ---------------------------------------------------------
# FINAL
# ---------------------------------------------------------

print("\n" + "=" * 75)
print("BLOCKING TEST COMPLETE")
print("=" * 75)