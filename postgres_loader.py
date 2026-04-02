#!/usr/bin/env python3
"""
Create user_mental_health_flags table with mental health analysis data
"""

import pandas as pd
import pickle
import psycopg2
from psycopg2.extras import execute_batch
from glob import glob
import os
from tqdm import tqdm

# PostgreSQL Configuration
POSTGRES_CONFIG = {
    "host": "localhost",
    "database": "reddit_analysis",
    "user": "postgres",
    "password": "2450!",
    "port": 5432
}

# Input directory
INPUT_DIR = "/home/dft/Desktop/Sean Workspace/HiTop/output_with_text/condition_and_diagnosis_tagged"

def create_table(conn):
    """Create the user_mental_health_flags table."""
    cursor = conn.cursor()
    
    # Drop if exists for clean start
    cursor.execute("DROP TABLE IF EXISTS user_mental_health_flags CASCADE")
    
    create_sql = """
    CREATE TABLE user_mental_health_flags (
        author VARCHAR(100) PRIMARY KEY,
        causal_hypothesis TEXT,
        self_diagnosis TEXT,
        has_hitop_terms BOOLEAN DEFAULT FALSE,
        
        -- Conditions
        condition_1 VARCHAR(255),
        condition_2 VARCHAR(255),
        condition_3 VARCHAR(255),
        condition_4 VARCHAR(255),
        condition_5 VARCHAR(255),
        condition_6 VARCHAR(255),
        condition_7 VARCHAR(255),
        condition_8 VARCHAR(255),
        condition_9 VARCHAR(255),
        condition_10 VARCHAR(255),
        
        -- HiTOP terms
        hitop_term_1 VARCHAR(255),
        hitop_term_2 VARCHAR(255),
        hitop_term_3 VARCHAR(255),
        hitop_term_4 VARCHAR(255),
        hitop_term_5 VARCHAR(255),
        hitop_term_6 VARCHAR(255),
        hitop_term_7 VARCHAR(255),
        hitop_term_8 VARCHAR(255),
        hitop_term_9 VARCHAR(255),
        hitop_term_10 VARCHAR(255),
        
        -- Metadata
        source_subreddits TEXT,  -- Track which subreddits this user appeared in
        is_duplicate BOOLEAN DEFAULT FALSE  -- Flag if found in multiple files
    );
    
    -- Create indexes
    CREATE INDEX idx_mh_causal ON user_mental_health_flags(causal_hypothesis);
    CREATE INDEX idx_mh_diagnosis ON user_mental_health_flags(self_diagnosis);
    CREATE INDEX idx_mh_hitop ON user_mental_health_flags(has_hitop_terms);
    """
    
    cursor.execute(create_sql)
    conn.commit()
    print("✓ Created table 'user_mental_health_flags'")
    cursor.close()


def load_all_files(conn):
    """Load all pickle files and merge by author."""
    cursor = conn.cursor()
    
    # Dictionary to track authors and their data
    all_users = {}
    duplicate_authors = set()
    
    pickle_files = glob(os.path.join(INPUT_DIR, "*.pkl"))
    print(f"\nFound {len(pickle_files)} files to process")
    
    # Load all files and collect data
    for pkl_file in tqdm(pickle_files, desc="Loading files"):
        filename = os.path.basename(pkl_file)
        subreddit = filename.replace('_with_text.pkl', '')
        
        try:
            with open(pkl_file, 'rb') as f:
                df = pickle.load(f)
            
            # Select only mental health columns
            mh_columns = ['author', 'causal_hypothesis', 'self_diagnosis', 'has_hitop_terms'] + \
                        [f'condition_{i}' for i in range(1, 11)] + \
                        [f'hitop_term_{i}' for i in range(1, 11)]
            
            # Keep only columns that exist
            cols_to_keep = [col for col in mh_columns if col in df.columns]
            df_mh = df[cols_to_keep].copy()
            
            # Process each author
            for _, row in df_mh.iterrows():
                author = row['author']
                
                if author in all_users:
                    # Duplicate found!
                    duplicate_authors.add(author)
                    all_users[author]['source_subreddits'] += f", {subreddit}"
                    all_users[author]['is_duplicate'] = True
                else:
                    # New author
                    user_data = row.to_dict()
                    user_data['source_subreddits'] = subreddit
                    user_data['is_duplicate'] = False
                    all_users[author] = user_data
                    
        except Exception as e:
            print(f"\n✗ Error loading {filename}: {str(e)}")
            continue
    
    print(f"\n✓ Loaded {len(all_users)} unique authors")
    print(f"⚠ Found {len(duplicate_authors)} duplicate authors across files")
    
    # Convert to DataFrame for batch insert
    print("\nInserting into PostgreSQL...")
    users_df = pd.DataFrame.from_dict(all_users, orient='index')
    users_df.reset_index(drop=True, inplace=True)
    
    # Prepare for insert
    columns = users_df.columns.tolist()
    records = users_df.to_dict('records')
    
    # Batch insert
    insert_sql = f"""
        INSERT INTO user_mental_health_flags ({','.join(columns)})
        VALUES ({','.join(['%s'] * len(columns))})
    """
    
    batch_size = 10000
    for i in tqdm(range(0, len(records), batch_size), desc="Inserting batches"):
        batch = records[i:i + batch_size]
        values = [[record.get(col) for col in columns] for record in batch]
        execute_batch(cursor, insert_sql, values, page_size=1000)
    
    conn.commit()
    cursor.close()
    
    return len(all_users), len(duplicate_authors)


def verify_data(conn):
    """Quick verification of loaded data."""
    cursor = conn.cursor()
    
    print("\n" + "="*50)
    print("VERIFICATION")
    print("="*50)
    
    # Total count
    cursor.execute("SELECT COUNT(*) FROM user_mental_health_flags")
    print(f"\nTotal authors: {cursor.fetchone()[0]:,}")
    
    # Duplicates
    cursor.execute("SELECT COUNT(*) FROM user_mental_health_flags WHERE is_duplicate = TRUE")
    print(f"Flagged duplicates: {cursor.fetchone()[0]:,}")
    
    # Mental health findings
    cursor.execute("""
        SELECT 
            COUNT(CASE WHEN causal_hypothesis IS NOT NULL THEN 1 END) as has_causal,
            COUNT(CASE WHEN self_diagnosis IS NOT NULL THEN 1 END) as has_diagnosis,
            COUNT(CASE WHEN has_hitop_terms = true THEN 1 END) as has_hitop,
            COUNT(CASE WHEN condition_1 IS NOT NULL THEN 1 END) as has_conditions
        FROM user_mental_health_flags
    """)
    result = cursor.fetchone()
    print(f"\nMental health flags:")
    print(f"  Has causal hypothesis: {result[0]:,}")
    print(f"  Has self-diagnosis: {result[1]:,}")
    print(f"  Has HiTOP terms: {result[2]:,}")
    print(f"  Has conditions: {result[3]:,}")
    
    # Sample duplicates
    cursor.execute("""
        SELECT author, source_subreddits 
        FROM user_mental_health_flags 
        WHERE is_duplicate = TRUE 
        LIMIT 5
    """)
    dupes = cursor.fetchall()
    if dupes:
        print(f"\nSample duplicate authors:")
        for author, subreddits in dupes:
            print(f"  {author}: {subreddits}")
    
    cursor.close()


def main():
    """Main execution."""
    conn = psycopg2.connect(**POSTGRES_CONFIG)
    
    try:
        # Create table
        create_table(conn)
        
        # Load data
        total_users, duplicates = load_all_files(conn)
        
        # Verify
        verify_data(conn)
        
        print("\n✅ Complete!")
        
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()