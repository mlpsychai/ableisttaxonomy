# Migrate `ableistlang` table to Neon DB

## What this is
A PostgreSQL table with 396,618 rows of Reddit relationship/dating forum data annotated with HiTOP symptom scores and raw user text. 19 subreddits, 378,834 unique authors. Used for ableist language classification research.

## Pre-built dump file
A pg_dump file is ready at:
```
/home/dft/Desktop/Sean Workspace/HiTop/ableistlang_dump.pgdump
```
- Format: custom (`-F c`)
- Size: ~551 MB
- Contains: schema + data + indexes, no owner/privilege info

## Step 1: Get the Neon connection string

The user needs to provide their Neon DB connection string. It looks like:
```
postgresql://<user>:<password>@<host>.neon.tech/<dbname>?sslmode=require
```

They can find this in the Neon console under "Connection Details".

## Step 2: Restore the dump to Neon

Run this single command (replace the connection string):

```bash
pg_restore --no-owner --no-privileges -d "postgresql://<user>:<password>@<host>.neon.tech/<dbname>?sslmode=require" "/home/dft/Desktop/Sean Workspace/HiTop/ableistlang_dump.pgdump"
```

This will:
- Create the `ableistlang` table
- Load all 396,618 rows
- Create the primary key and indexes

## Step 3: Verify

Connect and check:
```bash
psql "postgresql://<user>:<password>@<host>.neon.tech/<dbname>?sslmode=require" -c "SELECT count(*) FROM ableistlang;"
```

Expected: 396,618 rows.

```bash
psql "postgresql://<user>:<password>@<host>.neon.tech/<dbname>?sslmode=require" -c "SELECT subreddit, count(*) FROM ableistlang GROUP BY subreddit ORDER BY count DESC;"
```

Expected output:
```
       subreddit       | count
-----------------------+-------
 dating_advice         | 69324
 relationship_advice   | 68746
 relationships         | 67032
 dating                | 64782
 ForeverAloneDating    | 40759
 abusiverelationships  | 26265
 relationships_advice  | 21237
 FemaleDatingStrategy  | 11080
 datingadvice          |  5783
 relationshipadvice    |  4787
 ToxicRelationships    |  2981
 incest_relationships  |  2933
 gayrelationships      |  2492
 relationshipgoals     |  2269
 AskMenRelationships   |  2236
 christiandatingadvice |  1332
 DatingAfterThirty     |  1105
 relationship_tips     |   963
 DatingOverSixty       |   512
```

## Table schema (51 columns)

```sql
CREATE TABLE ableistlang(
    author VARCHAR(100) NOT NULL,
    subreddit VARCHAR(255) NOT NULL,
    total_posts INTEGER,
    total_windows INTEGER,
    windows_analyzed INTEGER,
    submission_titles_windows INTEGER,
    submission_titles_windows_with_symptoms INTEGER,
    submission_selftext_windows INTEGER,
    submission_selftext_windows_with_symptoms INTEGER,
    comment_text_windows INTEGER,
    comment_text_windows_with_symptoms INTEGER,
    internalizing_all_occurrences TEXT,
    internalizing_total_occurrences INTEGER,
    internalizing_symptoms TEXT,
    internalizing_count INTEGER,
    thought_disorder_all_occurrences TEXT,
    thought_disorder_total_occurrences INTEGER,
    thought_disorder_symptoms TEXT,
    thought_disorder_count INTEGER,
    detachment_all_occurrences TEXT,
    detachment_total_occurrences INTEGER,
    detachment_symptoms TEXT,
    detachment_count INTEGER,
    disinhibited_externalizing_all_occurrences TEXT,
    disinhibited_externalizing_total_occurrences INTEGER,
    disinhibited_externalizing_symptoms TEXT,
    disinhibited_externalizing_count INTEGER,
    antagonistic_externalizing_all_occurrences TEXT,
    antagonistic_externalizing_total_occurrences INTEGER,
    antagonistic_externalizing_symptoms TEXT,
    antagonistic_externalizing_count INTEGER,
    somatoform_all_occurrences TEXT,
    somatoform_total_occurrences INTEGER,
    somatoform_symptoms TEXT,
    somatoform_count INTEGER,
    total_unique_symptoms INTEGER,
    total_symptom_occurrences INTEGER,
    dominant_spectrum VARCHAR(50),
    dominant_spectrum_count INTEGER,
    windows_with_symptoms INTEGER,
    symptom_consistency DOUBLE PRECISION,
    avg_symptoms_per_window DOUBLE PRECISION,
    spectrum_diversity INTEGER,
    clinical_language_count INTEGER,
    colloquial_count INTEGER,
    help_seeking_language INTEGER,
    source_file VARCHAR(255),
    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    submission_titles TEXT,
    submission_selftext TEXT,
    comment_text TEXT,
    PRIMARY KEY (author, subreddit)
);

CREATE INDEX idx_ableist_subreddit ON ableistlang(subreddit);
CREATE INDEX idx_ableist_dominant_spectrum ON ableistlang(dominant_spectrum);
```

## Alternative: CSV export (if pg_restore doesn't work with Neon)

If needed, export as CSV instead:

```bash
PGPASSWORD='2450!' psql -U postgres -h localhost -p 5432 -d reddit_analysis -c "\COPY ableistlang TO '/home/dft/Desktop/Sean Workspace/HiTop/ableistlang.csv' WITH CSV HEADER"
```

Then on Neon, create the table using the schema above, then:

```bash
psql "postgresql://<user>:<password>@<host>.neon.tech/<dbname>?sslmode=require" -c "\COPY ableistlang FROM '/home/dft/Desktop/Sean Workspace/HiTop/ableistlang.csv' WITH CSV HEADER"
```

## Troubleshooting

- **Timeout on large restore**: Neon may timeout on the full 551MB restore. If so, use the CSV method above.
- **SSL errors**: Make sure `?sslmode=require` is in the connection string.
- **Table already exists**: Add `--clean` flag to `pg_restore` to drop and recreate.
- **Neon free tier limits**: Free tier is 512 MB storage. This table is ~551 MB compressed; uncompressed it will be larger. May need a paid plan.
