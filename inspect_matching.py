import duckdb

GT = "dataset/train/train_ground_truth.tsv"

con = duckdb.connect()

print("\n" + "=" * 70)
print("AMAZON ML CHALLENGE - TRAINING MATCH ANALYSIS")
print("=" * 70)

# ---------------------------------------------------------
# 1. Basic ground-truth statistics
# ---------------------------------------------------------

query = f"""
SELECT
    COUNT(*) AS total_s1,
    SUM(
        CASE
            WHEN matched_entity_ids IS NULL
              OR TRIM(matched_entity_ids) = ''
            THEN 1
            ELSE 0
        END
    ) AS no_match,
    SUM(
        CASE
            WHEN matched_entity_ids IS NOT NULL
             AND TRIM(matched_entity_ids) <> ''
            THEN 1
            ELSE 0
        END
    ) AS has_match
FROM read_csv(
    '{GT}',
    delim='\\t',
    header=true,
    nullstr=''
);
"""

result = con.execute(query).fetchone()

print("\n1. BASIC STATISTICS")
print("-" * 50)
print("Total Source-1 entities :", result[0])
print("Entities with NO match  :", result[1])
print("Entities with match     :", result[2])


# ---------------------------------------------------------
# 2. Number of matches per S1
# ---------------------------------------------------------

query = f"""
WITH gt AS (
    SELECT
        source1_entity_id,
        matched_entity_ids,
        CASE
            WHEN matched_entity_ids IS NULL
              OR TRIM(matched_entity_ids) = ''
            THEN 0
            ELSE array_length(string_split(matched_entity_ids, ','))
        END AS match_count
    FROM read_csv(
        '{GT}',
        delim='\\t',
        header=true,
        nullstr=''
    )
)
SELECT
    match_count,
    COUNT(*) AS number_of_s1
FROM gt
GROUP BY match_count
ORDER BY match_count;
"""

rows = con.execute(query).fetchall()

print("\n2. MATCH COUNT DISTRIBUTION")
print("-" * 50)

for match_count, number_of_s1 in rows:
    print(
        f"S1 with {match_count:>3} match(es): "
        f"{number_of_s1:,}"
    )


# ---------------------------------------------------------
# 3. Average / maximum matches
# ---------------------------------------------------------

query = f"""
WITH gt AS (
    SELECT
        CASE
            WHEN matched_entity_ids IS NULL
              OR TRIM(matched_entity_ids) = ''
            THEN 0
            ELSE array_length(string_split(matched_entity_ids, ','))
        END AS match_count
    FROM read_csv(
        '{GT}',
        delim='\\t',
        header=true,
        nullstr=''
    )
)
SELECT
    AVG(match_count),
    MAX(match_count),
    SUM(match_count)
FROM gt;
"""

avg_matches, max_matches, total_links = con.execute(query).fetchone()

print("\n3. MATCH SUMMARY")
print("-" * 50)
print(f"Average matches per S1 : {avg_matches:.3f}")
print(f"Maximum matches for S1 : {max_matches}")
print(f"Total true links       : {total_links:,}")


# ---------------------------------------------------------
# 4. S2 vs S3 links
# ---------------------------------------------------------

query = f"""
WITH gt AS (
    SELECT
        matched_entity_ids
    FROM read_csv(
        '{GT}',
        delim='\\t',
        header=true,
        nullstr=''
    )
    WHERE matched_entity_ids IS NOT NULL
      AND TRIM(matched_entity_ids) <> ''
),
ids AS (
    SELECT UNNEST(string_split(matched_entity_ids, ',')) AS entity_id
    FROM gt
)
SELECT
    CASE
        WHEN entity_id LIKE 'S2-%' THEN 'S2'
        WHEN entity_id LIKE 'S3-%' THEN 'S3'
        ELSE 'OTHER'
    END AS source,
    COUNT(*) AS links
FROM ids
GROUP BY source
ORDER BY source;
"""

rows = con.execute(query).fetchall()

print("\n4. TRUE MATCHES BY SOURCE")
print("-" * 50)

for source, count in rows:
    print(f"{source}: {count:,}")


# ---------------------------------------------------------
# 5. Show some examples
# ---------------------------------------------------------

query = f"""
SELECT *
FROM read_csv(
    '{GT}',
    delim='\\t',
    header=true,
    nullstr=''
)
WHERE matched_entity_ids IS NOT NULL
  AND TRIM(matched_entity_ids) <> ''
LIMIT 10;
"""

rows = con.execute(query).fetchall()

print("\n5. SAMPLE TRUE MATCHES")
print("-" * 50)

for row in rows:
    print(f"{row[0]}  -->  {row[1]}")


print("\n" + "=" * 70)
print("ANALYSIS COMPLETE")
print("=" * 70)