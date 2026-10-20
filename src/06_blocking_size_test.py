import duckdb
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TRAIN = os.path.join(BASE, "dataset", "train")

S1 = os.path.join(TRAIN, "train_source1.tsv")
S2 = os.path.join(TRAIN, "train_source2.tsv")
S3 = os.path.join(TRAIN, "train_source3.tsv")

con = duckdb.connect()

print("=" * 70)
print("BLOCKING CANDIDATE SIZE EXPERIMENT")
print("=" * 70)

print("\nLoading data...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s1 AS
SELECT
    entity_id,
    lower(regexp_replace(coalesce(business_name,''), '[^a-z0-9]', '', 'g')) AS name,
    lower(regexp_replace(coalesce(business_address,''), '[^a-z0-9]', '', 'g')) AS addr,
    country
FROM read_csv('{S1}', sep='\t', header=true);
""")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s23 AS
SELECT
    entity_id,
    lower(regexp_replace(coalesce(business_name,''), '[^a-z0-9]', '', 'g')) AS name,
    lower(regexp_replace(coalesce(business_address,''), '[^a-z0-9]', '', 'g')) AS addr,
    country
FROM (
    SELECT * FROM read_csv('{S2}', sep='\t', header=true)
    UNION ALL
    SELECT * FROM read_csv('{S3}', sep='\t', header=true)
);
""")

print("Creating blocking keys...")

con.execute("""
ALTER TABLE s1 ADD COLUMN name_prefix5 VARCHAR;
ALTER TABLE s1 ADD COLUMN name_suffix5 VARCHAR;
ALTER TABLE s1 ADD COLUMN name_signature VARCHAR;
ALTER TABLE s1 ADD COLUMN addr_prefix8 VARCHAR;
ALTER TABLE s1 ADD COLUMN addr_number VARCHAR;
ALTER TABLE s1 ADD COLUMN addr_suffix6 VARCHAR;
""")

con.execute("""
UPDATE s1 SET
    name_prefix5 = left(name, 5),
    name_suffix5 = right(name, 5),
    name_signature = left(name, 3) || right(name, 3),
    addr_prefix8 = left(addr, 8),
    addr_number = regexp_extract(addr, '[0-9]+'),
    addr_suffix6 = right(addr, 6);
""")

con.execute("""
ALTER TABLE s23 ADD COLUMN name_prefix5 VARCHAR;
ALTER TABLE s23 ADD COLUMN name_suffix5 VARCHAR;
ALTER TABLE s23 ADD COLUMN name_signature VARCHAR;
ALTER TABLE s23 ADD COLUMN addr_prefix8 VARCHAR;
ALTER TABLE s23 ADD COLUMN addr_number VARCHAR;
ALTER TABLE s23 ADD COLUMN addr_suffix6 VARCHAR;
""")

con.execute("""
UPDATE s23 SET
    name_prefix5 = left(name, 5),
    name_suffix5 = right(name, 5),
    name_signature = left(name, 3) || right(name, 3),
    addr_prefix8 = left(addr, 8),
    addr_number = regexp_extract(addr, '[0-9]+'),
    addr_suffix6 = right(addr, 6);
""")

print("\nData loaded.")
print("S1 rows :", con.execute("SELECT count(*) FROM s1").fetchone()[0])
print("S2+S3  :", con.execute("SELECT count(*) FROM s23").fetchone()[0])


# ------------------------------------------------------------
# BLOCK SIZE TEST
# ------------------------------------------------------------

def test_block(label, condition):
    print("\n" + "-" * 70)
    print(label)
    print("-" * 70)

    query = f"""
    SELECT COUNT(*)
    FROM s1 a
    JOIN s23 b
      ON a.country = b.country
     AND ({condition})
     AND a.entity_id <> b.entity_id
    """

    count = con.execute(query).fetchone()[0]

    print("Candidate pairs :", f"{count:,}")

    return count


# CURRENT BLOCKS
current = test_block(
    "1. CURRENT BLOCKS",
    """
    (
        (a.name <> '' AND a.name = b.name)
        OR
        (a.addr <> '' AND a.addr = b.addr)
        OR
        (a.name_prefix5 <> '' AND a.name_prefix5 = b.name_prefix5)
        OR
        (a.name_suffix5 <> '' AND a.name_suffix5 = b.name_suffix5)
        OR
        (a.name_signature <> '' AND a.name_signature = b.name_signature)
        OR
        (a.addr_prefix8 <> '' AND a.addr_prefix8 = b.addr_prefix8)
    )
    """
)


# CURRENT + ADDRESS NUMBER
number = test_block(
    "2. CURRENT + ADDRESS NUMBER",
    """
    (
        (
            (a.name <> '' AND a.name = b.name)
            OR
            (a.addr <> '' AND a.addr = b.addr)
            OR
            (a.name_prefix5 <> '' AND a.name_prefix5 = b.name_prefix5)
            OR
            (a.name_suffix5 <> '' AND a.name_suffix5 = b.name_suffix5)
            OR
            (a.name_signature <> '' AND a.name_signature = b.name_signature)
            OR
            (a.addr_prefix8 <> '' AND a.addr_prefix8 = b.addr_prefix8)
        )
        OR
        (
            a.addr_number <> ''
            AND a.addr_number = b.addr_number
        )
    )
    """
)


# CURRENT + ADDRESS SUFFIX
suffix = test_block(
    "3. CURRENT + ADDRESS SUFFIX6",
    """
    (
        (
            (a.name <> '' AND a.name = b.name)
            OR
            (a.addr <> '' AND a.addr = b.addr)
            OR
            (a.name_prefix5 <> '' AND a.name_prefix5 = b.name_prefix5)
            OR
            (a.name_suffix5 <> '' AND a.name_suffix5 = b.name_suffix5)
            OR
            (a.name_signature <> '' AND a.name_signature = b.name_signature)
            OR
            (a.addr_prefix8 <> '' AND a.addr_prefix8 = b.addr_prefix8)
        )
        OR
        (
            a.addr_suffix6 <> ''
            AND a.addr_suffix6 = b.addr_suffix6
        )
    )
    """
)


# CURRENT + NUMBER + SUFFIX
both = test_block(
    "4. CURRENT + NUMBER + ADDRESS SUFFIX6",
    """
    (
        (
            (a.name <> '' AND a.name = b.name)
            OR
            (a.addr <> '' AND a.addr = b.addr)
            OR
            (a.name_prefix5 <> '' AND a.name_prefix5 = b.name_prefix5)
            OR
            (a.name_suffix5 <> '' AND a.name_suffix5 = b.name_suffix5)
            OR
            (a.name_signature <> '' AND a.name_signature = b.name_signature)
            OR
            (a.addr_prefix8 <> '' AND a.addr_prefix8 = b.addr_prefix8)
        )
        OR
        (
            a.addr_number <> ''
            AND a.addr_number = b.addr_number
        )
        OR
        (
            a.addr_suffix6 <> ''
            AND a.addr_suffix6 = b.addr_suffix6
        )
    )
    """
)


print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)

print(f"{'CURRENT BLOCKS':45s} {current:,}")
print(f"{'CURRENT + ADDRESS NUMBER':45s} {number:,}")
print(f"{'CURRENT + ADDRESS SUFFIX6':45s} {suffix:,}")
print(f"{'CURRENT + NUMBER + ADDRESS SUFFIX':45s} {both:,}")

print("\nDONE")