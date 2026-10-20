import duckdb
import os
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TRAIN = os.path.join(BASE, "dataset", "train")
TEST = os.path.join(BASE, "dataset", "test")
OUTPUT = os.path.join(BASE, "output")

os.makedirs(OUTPUT, exist_ok=True)

S1_FILE = os.path.join(TEST, "test_source1.tsv")
S2_FILE = os.path.join(TEST, "test_source2.tsv")
S3_FILE = os.path.join(TEST, "test_source3.tsv")

OUT_FILE = os.path.join(OUTPUT, "candidate_pairs.tsv")

CHUNK_SIZE = 25000
MAX_BLOCK_SIZE = 200
MAX_CANDIDATES_PER_S1 = 200

con = duckdb.connect()

print("=" * 70)
print("IMPROVED CANDIDATE GENERATION")
print("=" * 70)

print("\nLoading test data...")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s23 AS
SELECT
    entity_id,
    lower(regexp_replace(coalesce(business_name,''), '[^a-z0-9]', '', 'g')) AS name,
    lower(regexp_replace(coalesce(business_address,''), '[^a-z0-9]', '', 'g')) AS addr,
    country
FROM read_csv('{S2_FILE}', sep='\t', header=true)

UNION ALL

SELECT
    entity_id,
    lower(regexp_replace(coalesce(business_name,''), '[^a-z0-9]', '', 'g')) AS name,
    lower(regexp_replace(coalesce(business_address,''), '[^a-z0-9]', '', 'g')) AS addr,
    country
FROM read_csv('{S3_FILE}', sep='\t', header=true);
""")

con.execute(f"""
CREATE OR REPLACE TEMP TABLE s1 AS
SELECT
    entity_id,
    business_name,
    business_address,
    country,

    lower(regexp_replace(coalesce(business_name,''), '[^a-z0-9]', '', 'g')) AS name,
    lower(regexp_replace(coalesce(business_address,''), '[^a-z0-9]', '', 'g')) AS addr

FROM read_csv('{S1_FILE}', sep='\t', header=true);
""")

print("Creating blocking keys...")

for table in ["s1", "s23"]:

    con.execute(f"""
    ALTER TABLE {table} ADD COLUMN name_prefix5 VARCHAR;
    ALTER TABLE {table} ADD COLUMN name_suffix5 VARCHAR;
    ALTER TABLE {table} ADD COLUMN name_signature VARCHAR;
    ALTER TABLE {table} ADD COLUMN addr_prefix8 VARCHAR;
    ALTER TABLE {table} ADD COLUMN addr_number VARCHAR;
    ALTER TABLE {table} ADD COLUMN addr_suffix6 VARCHAR;
    """)

    con.execute(f"""
    UPDATE {table}
    SET
        name_prefix5 = left(name, 5),
        name_suffix5 = right(name, 5),
        name_signature = left(name, 3) || right(name, 3),
        addr_prefix8 = left(addr, 8),
        addr_number = regexp_extract(addr, '[0-9]+'),
        addr_suffix6 = right(addr, 6);
    """)


s1_count = con.execute("SELECT COUNT(*) FROM s1").fetchone()[0]
s23_count = con.execute("SELECT COUNT(*) FROM s23").fetchone()[0]

print(f"S1 entities : {s1_count:,}")
print(f"S2+S3      : {s23_count:,}")

print("\nBuilding block indexes...")


# ------------------------------------------------------------
# CREATE BLOCK TABLES
# ------------------------------------------------------------

con.execute("""
CREATE OR REPLACE TEMP TABLE block_name AS
SELECT
    country,
    name,
    entity_id
FROM s23
WHERE name <> '';
""")

con.execute("""
CREATE OR REPLACE TEMP TABLE block_addr AS
SELECT
    country,
    addr,
    entity_id
FROM s23
WHERE addr <> '';
""")

con.execute("""
CREATE OR REPLACE TEMP TABLE block_prefix AS
SELECT
    country,
    name_prefix5,
    entity_id
FROM s23
WHERE name_prefix5 <> '';
""")

con.execute("""
CREATE OR REPLACE TEMP TABLE block_suffix AS
SELECT
    country,
    name_suffix5,
    entity_id
FROM s23
WHERE name_suffix5 <> '';
""")

con.execute("""
CREATE OR REPLACE TEMP TABLE block_signature AS
SELECT
    country,
    name_signature,
    entity_id
FROM s23
WHERE name_signature <> '';
""")

con.execute("""
CREATE OR REPLACE TEMP TABLE block_addr_prefix AS
SELECT
    country,
    addr_prefix8,
    entity_id
FROM s23
WHERE addr_prefix8 <> '';
""")

con.execute("""
CREATE OR REPLACE TEMP TABLE block_number AS
SELECT
    country,
    addr_number,
    entity_id
FROM s23
WHERE addr_number <> '';
""")

con.execute("""
CREATE OR REPLACE TEMP TABLE block_addr_suffix AS
SELECT
    country,
    addr_suffix6,
    entity_id
FROM s23
WHERE addr_suffix6 <> '';
""")


# ------------------------------------------------------------
# OUTPUT HEADER
# ------------------------------------------------------------

with open(OUT_FILE, "w", encoding="utf-8") as f:
    f.write("source1_entity_id\tcandidate_entity_id\n")


print("\nGenerating candidates...")
print(f"Chunk size              : {CHUNK_SIZE:,}")
print(f"Maximum candidates/S1  : {MAX_CANDIDATES_PER_S1}")

start = time.time()

total_candidates = 0
rows_with_candidates = 0
rows_without_candidates = 0

offset = 0


while offset < s1_count:

    chunk = con.execute(f"""
        SELECT
            entity_id,
            country,
            name,
            addr,
            name_prefix5,
            name_suffix5,
            name_signature,
            addr_prefix8,
            addr_number,
            addr_suffix6
        FROM s1
        LIMIT {CHUNK_SIZE}
        OFFSET {offset}
    """).fetchdf()

    if len(chunk) == 0:
        break

    print(
        f"\nProcessing "
        f"{offset + 1:,} - "
        f"{min(offset + CHUNK_SIZE, s1_count):,}"
    )

    for _, row in chunk.iterrows():

        s1_id = row["entity_id"]
        country = row["country"]

        candidates = set()

        # ----------------------------------------------------
        # 1. EXACT NAME
        # ----------------------------------------------------

        if row["name"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_name
                WHERE country = ?
                  AND name = ?
                LIMIT ?
            """, [country, row["name"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # 2. EXACT ADDRESS
        # ----------------------------------------------------

        if len(candidates) < MAX_CANDIDATES_PER_S1 and row["addr"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_addr
                WHERE country = ?
                  AND addr = ?
                LIMIT ?
            """, [country, row["addr"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # 3. NAME PREFIX
        # ----------------------------------------------------

        if len(candidates) < MAX_CANDIDATES_PER_S1 and row["name_prefix5"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_prefix
                WHERE country = ?
                  AND name_prefix5 = ?
                LIMIT ?
            """, [country, row["name_prefix5"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # 4. NAME SUFFIX
        # ----------------------------------------------------

        if len(candidates) < MAX_CANDIDATES_PER_S1 and row["name_suffix5"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_suffix
                WHERE country = ?
                  AND name_suffix5 = ?
                LIMIT ?
            """, [country, row["name_suffix5"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # 5. NAME SIGNATURE
        # ----------------------------------------------------

        if len(candidates) < MAX_CANDIDATES_PER_S1 and row["name_signature"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_signature
                WHERE country = ?
                  AND name_signature = ?
                LIMIT ?
            """, [country, row["name_signature"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # 6. ADDRESS PREFIX
        # ----------------------------------------------------

        if len(candidates) < MAX_CANDIDATES_PER_S1 and row["addr_prefix8"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_addr_prefix
                WHERE country = ?
                  AND addr_prefix8 = ?
                LIMIT ?
            """, [country, row["addr_prefix8"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # 7. ADDRESS NUMBER
        # ----------------------------------------------------

        if len(candidates) < MAX_CANDIDATES_PER_S1 and row["addr_number"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_number
                WHERE country = ?
                  AND addr_number = ?
                LIMIT ?
            """, [country, row["addr_number"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # 8. ADDRESS SUFFIX
        # ----------------------------------------------------

        if len(candidates) < MAX_CANDIDATES_PER_S1 and row["addr_suffix6"]:

            result = con.execute("""
                SELECT entity_id
                FROM block_addr_suffix
                WHERE country = ?
                  AND addr_suffix6 = ?
                LIMIT ?
            """, [country, row["addr_suffix6"], MAX_BLOCK_SIZE]).fetchall()

            candidates.update(x[0] for x in result)


        # ----------------------------------------------------
        # LIMIT CANDIDATES
        # ----------------------------------------------------

        candidates = list(candidates)[:MAX_CANDIDATES_PER_S1]

        if candidates:
            rows_with_candidates += 1
            total_candidates += len(candidates)

            with open(OUT_FILE, "a", encoding="utf-8") as f:

                for candidate in candidates:

                    f.write(
                        f"{s1_id}\t{candidate}\n"
                    )

        else:
            rows_without_candidates += 1


    offset += CHUNK_SIZE

    elapsed = time.time() - start

    print(
        f"Candidates so far : {total_candidates:,} | "
        f"S1 with candidates : {rows_with_candidates:,} | "
        f"Time : {elapsed / 60:.1f} min"
    )


print("\n" + "=" * 70)
print("BLOCKING COMPLETE")
print("=" * 70)

print(f"Total S1 entities        : {s1_count:,}")
print(f"S1 with candidates       : {rows_with_candidates:,}")
print(f"S1 without candidates    : {rows_without_candidates:,}")
print(f"Total candidate pairs    : {total_candidates:,}")

if s1_count:
    print(
        f"Average candidates/S1   : "
        f"{total_candidates / s1_count:.2f}"
    )

print(f"\nOutput file:")
print(OUT_FILE)

print("\nDONE")