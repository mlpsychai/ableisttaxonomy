"""
explore_db_fields.py
Quick script to explore PostgreSQL database fields
"""

import psycopg2
from psycopg2.extras import RealDictCursor

# Database configuration
db_config = {
    "host": "localhost",
    "database": "reddit_analysis",
    "user": "postgres",
    "password": "2450!",
    "port": 5432
}

# Connect
conn = psycopg2.connect(**db_config)
cursor = conn.cursor(cursor_factory=RealDictCursor)

# 1. List all columns in users table
print("=== COLUMNS IN USERS TABLE ===")
cursor.execute("""
    SELECT column_name, data_type 
    FROM information_schema.columns 
    WHERE table_name = 'users'
    ORDER BY ordinal_position
""")
for row in cursor.fetchall():
    print(f"{row['column_name']:<30} {row['data_type']}")

# 2. Check for text fields
print("\n=== TEXT FIELDS ===")
cursor.execute("""
    SELECT column_name 
    FROM information_schema.columns 
    WHERE table_name = 'users' 
    AND data_type IN ('text', 'character varying')
""")
text_fields = [row['column_name'] for row in cursor.fetchall()]
print("Text fields:", text_fields)

# 3. Sample a depression user to see what data we have
print("\n=== SAMPLE DEPRESSION USER ===")
cursor.execute("""
    SELECT * FROM users 
    WHERE subreddit = 'depression' 
    LIMIT 1
""")
sample = cursor.fetchone()
if sample:
    for key, value in sample.items():
        if value and str(value).strip():
            print(f"{key}: {str(value)[:100]}...")

conn.close()