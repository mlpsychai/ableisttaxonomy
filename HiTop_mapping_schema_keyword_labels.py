"""
hitop_depression_analysis.py

Analyze depression subreddit users using HiTOP classification system.
Uses combined text field containing both submissions and comments.
Adds HiTOP classification labels to each user.

All-in-one version with classification system included.
"""

import psycopg2
from psycopg2.extras import RealDictCursor, execute_batch
import json
import numpy as np
from collections import defaultdict
import logging
from datetime import datetime
import re
from typing import Dict, List, Tuple, Set

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# =====================================================
# HiTOP CLASSIFICATION SYSTEM
# =====================================================

# HiTOP Scale Hierarchy
HITOP_HIERARCHY = {
    "spectra": {
        "internalizing": [
            "Distress-Dysphoria", "Fear", "Eating Pathology", 
            "Sexual Problems", "Somatoform"
        ],
        "thought_disorder": [
            "Reality Distortion", "Dissociation", "Eccentricity"
        ],
        "detachment": [
            "Social Aloofness", "Romantic Disinterest", "Restricted Affectivity"
        ],
        "disinhibited_externalizing": [
            "Substance Related", "Gambling", "Risk Taking", "Non-planfulness"
        ],
        "antagonistic_externalizing": [
            "Antisocial Behavior", "Callousness", "Domineering", "Grandiosity"
        ],
        "somatoform": [
            "Bodily Distress", "Disease Conviction", "Somatic Preoccupation",
            "Conversion Symptoms", "Health Anxiety"
        ]
    }
}

# Linguistic patterns for each scale
SCALE_PATTERNS = {
    # Distress-Dysphoria patterns
    "Distress-Dysphoria": {
        "keywords": ["depressed", "hopeless", "worthless", "exhausted", "tired", 
                    "no energy", "anxious", "worried", "stressed", "overwhelmed",
                    "guilty", "ashamed", "blame myself", "worn out", "discouraged"],
        "phrases": ["feel down", "can't cope", "nothing matters", "what's the point",
                   "hate myself", "no motivation", "can't get out of bed", "feel worthless"],
        "first_person_indicators": ["I feel", "I am", "I'm"],
        "temporal": ["always", "never", "anymore", "used to"]
    },
    
    # Suicidality patterns - CRITICAL
    "Suicidality": {
        "keywords": ["suicide", "suicidal", "kill myself", "end it", "death",
                    "dying", "not worth living", "better off dead"],
        "phrases": ["want to die", "thinking about death", "plan to kill",
                   "tried to kill", "attempt suicide", "end my life"],
        "risk_level": "CRITICAL",
        "action": "flag_immediate"
    },
    
    # Social Anxiety patterns
    "Social Anxiety": {
        "keywords": ["shy", "awkward", "anxious", "nervous", "embarrassed",
                    "uncomfortable", "avoid", "scared", "eye contact"],
        "phrases": ["social anxiety", "can't make eye contact", "hate crowds",
                   "avoid people", "meeting new people", "public speaking"],
        "contexts": ["party", "presentation", "meeting", "group", "crowd"]
    },
    
    # Reality Distortion patterns
    "Reality Distortion": {
        "keywords": ["voices", "hallucination", "conspiracy", "watched", "messages",
                    "control", "mind reading", "special powers"],
        "phrases": ["hear voices", "see things", "they're watching", "chosen one",
                   "read my mind", "special messages for me"],
        "delusion_markers": ["believe", "know", "certain", "proof"]
    },
    
    # Eating Pathology patterns
    "Binge Eating": {
        "keywords": ["binge", "overeat", "can't stop eating", "stuffed", "gorge"],
        "phrases": ["ate too much", "lost control", "emotional eating", 
                   "eat until sick", "hide food"],
        "temporal_markers": ["again", "always", "every day", "can't stop"]
    },
    
    "Restricted Eating": {
        "keywords": ["starving", "fasting", "restrict", "calories", "thin",
                    "weight", "fat", "diet", "skip meals"],
        "phrases": ["skip meals", "avoid eating", "count calories", "lose weight",
                   "too fat", "need to be thin", "not eating enough"],
        "behavioral_markers": ["exercise", "purge", "laxatives"]
    },
    
    # Substance Related patterns
    "Substance Related": {
        "keywords": ["drunk", "high", "wasted", "drugs", "alcohol", "addiction",
                    "withdrawal", "tolerance", "blackout", "sober"],
        "phrases": ["need a drink", "can't stop", "drinking problem", 
                   "drug problem", "getting clean", "relapsed"],
        "substances": ["alcohol", "weed", "cocaine", "pills", "meth", "heroin"]
    },
    
    # Antisocial Behavior patterns
    "Antisocial Behavior": {
        "keywords": ["steal", "fight", "arrest", "jail", "violence", "weapon",
                    "assault", "vandal", "illegal"],
        "phrases": ["broke the law", "got arrested", "hurt someone", 
                   "don't care", "their fault"],
        "lack_remorse": ["deserved it", "had it coming", "not my problem"]
    },
    
    # Additional patterns from HiTOP items
    "Anhedonia": {
        "keywords": ["nothing interesting", "no joy", "no pleasure", "empty", "numb"],
        "phrases": ["don't enjoy", "lost interest", "nothing matters", "feel nothing"]
    },
    
    "Panic": {
        "keywords": ["panic", "heart racing", "dizzy", "can't breathe", "dying"],
        "phrases": ["panic attack", "heart attack", "going to die", "can't breathe"]
    },
    
    "Insomnia": {
        "keywords": ["can't sleep", "insomnia", "awake", "tired", "exhausted"],
        "phrases": ["trouble sleeping", "up all night", "can't fall asleep"]
    }
}

# Behavioral indicators from metadata
BEHAVIORAL_INDICATORS = {
    "Distress-Dysphoria": {
        "posting_time": "late_night",  # 12am-5am
        "posting_frequency": "irregular",
        "engagement": "low",
        "subreddits": ["depression", "anxiety", "mentalhealth"]
    },
    
    "Social Anxiety": {
        "engagement": "very_low",
        "reply_rate": "low",
        "subreddits": ["socialanxiety", "introvert", "anxiety"]
    },
    
    "Substance Related": {
        "posting_time": "erratic",
        "deletion_rate": "high",
        "subreddits": ["drugs", "alcohol", "addiction", "leaves", "stopdrinking"]
    },
    
    "Reality Distortion": {
        "text_coherence": "low",
        "posting_pattern": "unusual",
        "subreddits": ["conspiracy", "glitch_in_the_matrix", "psychosis"]
    }
}


class HiTOPClassifier:
    """Main classifier for HiTOP framework"""
    
    def __init__(self, db_config: Dict):
        self.db_config = db_config
        self.scale_patterns = SCALE_PATTERNS
        self.behavioral_indicators = BEHAVIORAL_INDICATORS
        self.hierarchy = HITOP_HIERARCHY
        
    def classify_text(self, text: str, metadata: Dict = None) -> Dict:
        """
        Classify text according to HiTOP framework
        Returns scale scores and risk indicators
        """
        if not text:
            return {
                "scale_scores": {},
                "spectrum_scores": {},
                "risk_flags": [],
                "confidence": 0.0,
                "primary_concerns": []
            }
            
        text_lower = text.lower()
        results = {
            "scale_scores": {},
            "spectrum_scores": {},
            "risk_flags": [],
            "confidence": 0.0,
            "primary_concerns": []
        }
        
        # Check each scale
        for scale, patterns in self.scale_patterns.items():
            score = self._calculate_scale_score(text_lower, patterns)
            if score > 0:
                results["scale_scores"][scale] = score
                
                # Check for critical risk
                if patterns.get("risk_level") == "CRITICAL" and score > 0.5:
                    results["risk_flags"].append({
                        "scale": scale,
                        "severity": "CRITICAL",
                        "score": score
                    })
        
        # Calculate spectrum scores
        for spectrum, scales in self.hierarchy["spectra"].items():
            spectrum_scores = [
                results["scale_scores"].get(scale, 0) 
                for scale in scales 
                if scale in results["scale_scores"]
            ]
            if spectrum_scores:
                results["spectrum_scores"][spectrum] = np.mean(spectrum_scores)
        
        # Add behavioral indicators if metadata provided
        if metadata:
            self._add_behavioral_scores(results, metadata)
        
        # Identify primary concerns
        if results["scale_scores"]:
            sorted_scales = sorted(
                results["scale_scores"].items(), 
                key=lambda x: x[1], 
                reverse=True
            )
            results["primary_concerns"] = [
                scale for scale, score in sorted_scales[:3] if score > 0.3
            ]
        
        # Calculate overall confidence
        if results["scale_scores"]:
            results["confidence"] = min(max(results["scale_scores"].values()), 1.0)
        
        return results
    
    def _calculate_scale_score(self, text: str, patterns: Dict) -> float:
        """Calculate score for a specific scale based on patterns"""
        score = 0.0
        matches = 0
        
        # Check keywords
        keywords = patterns.get("keywords", [])
        for keyword in keywords:
            if keyword in text:
                matches += 1
                score += 0.1
        
        # Check phrases (worth more)
        phrases = patterns.get("phrases", [])
        for phrase in phrases:
            if phrase in text:
                matches += 2
                score += 0.2
        
        # Check first person indicators
        if "first_person_indicators" in patterns:
            for indicator in patterns["first_person_indicators"]:
                if indicator in text:
                    score *= 1.2  # Boost for first-person narrative
        
        # Normalize score
        return min(score, 1.0)
    
    def _add_behavioral_scores(self, results: Dict, metadata: Dict):
        """Add behavioral indicator scores based on metadata"""
        for scale, indicators in self.behavioral_indicators.items():
            behavioral_score = 0.0
            
            # Check subreddit participation
            if "subreddit" in metadata:
                if metadata["subreddit"] in indicators.get("subreddits", []):
                    behavioral_score += 0.3
            
            # Check posting patterns
            if "posting_time" in metadata:
                hour = metadata.get("hour", 12)
                if indicators.get("posting_time") == "late_night" and (hour < 5 or hour > 23):
                    behavioral_score += 0.2
            
            # Combine with text-based score
            if behavioral_score > 0:
                current_score = results["scale_scores"].get(scale, 0)
                results["scale_scores"][scale] = min(
                    current_score + behavioral_score * 0.5, 
                    1.0
                )


# =====================================================
# DEPRESSION SUBREDDIT ANALYZER
# =====================================================

class DepressionSubredditAnalyzer:
    """Analyze depression subreddit users with HiTOP framework"""
    
    def __init__(self, db_config: Dict):
        self.db_config = db_config
        self.classifier = HiTOPClassifier(db_config)
        
    def analyze_depression_users(self, source_db: str = "reddit_full_features"):
        """
        Main analysis pipeline for depression subreddit users
        """
        logger.info("="*80)
        logger.info("HiTOP ANALYSIS: DEPRESSION SUBREDDIT USERS")
        logger.info("="*80)
        
        # Connect to database
        source_config = self.db_config.copy()
        source_config['database'] = source_db
        conn = psycopg2.connect(**source_config)
        
        try:
            # 1. Get depression subreddit users
            depression_users = self._get_depression_users(conn)
            logger.info(f"Found {len(depression_users):,} users from depression subreddit")
            
            if not depression_users:
                logger.warning("No depression subreddit users found!")
                return
            
            # 2. Create labeled table if not exists
            self._create_labeled_table(conn)
            
            # 3. Process users and add labels
            labeled_count = self._process_and_label_users(conn, depression_users)
            
            # 4. Analyze cross-subreddit patterns
            self._analyze_cross_subreddit_patterns(conn)
            
            # 5. Generate summary statistics
            self._generate_summary_stats(conn)
            
            conn.commit()
            logger.info(f"\n✓ Analysis complete! Labeled {labeled_count} users")
            
        except Exception as e:
            logger.error(f"Error during analysis: {e}")
            import traceback
            traceback.print_exc()
        finally:
            conn.close()
    
    def _get_depression_users(self, conn) -> List[str]:
        """Get list of users who posted in depression subreddit"""
        cursor = conn.cursor()
        
        # First check if we have the right columns
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'users' 
            AND column_name IN ('is_valid_author', 'combined_text')
        """)
        available_columns = [row[0] for row in cursor.fetchall()]
        
        # Build query based on available columns
        where_conditions = ["subreddit = 'depression'", "author IS NOT NULL"]
        
        if 'is_valid_author' in available_columns:
            where_conditions.append("is_valid_author = true")
        
        if 'combined_text' in available_columns:
            where_conditions.append("combined_text IS NOT NULL")
            where_conditions.append("length(combined_text) > 100")  # At least 100 chars
        
        # Fixed query - include total_activities in SELECT when using DISTINCT
        query = f"""
            SELECT DISTINCT author, total_activities 
            FROM users 
            WHERE {' AND '.join(where_conditions)}
            ORDER BY total_activities DESC
            LIMIT 10000  -- Start with top 10k most active
        """
        
        logger.info(f"Query: {query}")
        cursor.execute(query)
        
        # Extract just the author names from results
        users = [row[0] for row in cursor.fetchall()]
        cursor.close()
        return users
    
    def _create_labeled_table(self, conn):
        """Create table for HiTOP labels"""
        cursor = conn.cursor()
        
        # Add HiTOP classification columns to existing table
        cursor.execute("""
            -- Add columns if they don't exist
            DO $$ 
            BEGIN
                -- HiTOP classification columns
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_primary_spectrum') THEN
                    ALTER TABLE users ADD COLUMN hitop_primary_spectrum TEXT;
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_scale_scores') THEN
                    ALTER TABLE users ADD COLUMN hitop_scale_scores JSONB;
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_spectrum_scores') THEN
                    ALTER TABLE users ADD COLUMN hitop_spectrum_scores JSONB;
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_risk_level') THEN
                    ALTER TABLE users ADD COLUMN hitop_risk_level TEXT;
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_risk_flags') THEN
                    ALTER TABLE users ADD COLUMN hitop_risk_flags JSONB;
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_confidence') THEN
                    ALTER TABLE users ADD COLUMN hitop_confidence REAL;
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_primary_concerns') THEN
                    ALTER TABLE users ADD COLUMN hitop_primary_concerns TEXT[];
                END IF;
                
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                              WHERE table_name='users' AND column_name='hitop_labeled_at') THEN
                    ALTER TABLE users ADD COLUMN hitop_labeled_at TIMESTAMP;
                END IF;
            END $$;
        """)
        
        # Create indexes for efficient querying
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_hitop_primary_spectrum ON users(hitop_primary_spectrum);
            CREATE INDEX IF NOT EXISTS idx_hitop_risk_level ON users(hitop_risk_level);
            CREATE INDEX IF NOT EXISTS idx_hitop_confidence ON users(hitop_confidence);
        """)
        
        conn.commit()
        logger.info("Created HiTOP label columns")
    
    def _process_and_label_users(self, conn, users: List[str]) -> int:
        """Process users and add HiTOP labels"""
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        update_cursor = conn.cursor()
        
        # Check which columns are available
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'users'
        """)
        available_columns = [row['column_name'] for row in cursor.fetchall()]
        
        labeled_count = 0
        batch_size = 100
        
        for i in range(0, len(users), batch_size):
            batch_users = users[i:i+batch_size]
            
            # Build dynamic query based on available columns
            select_columns = ['author', 'subreddit', 'total_activities']
            
            # Add optional columns if they exist
            optional_columns = [
                'combined_text', 'posting_frequency', 'temporal_pattern',
                'activity_level', 'behavioral_flags'
            ]
            
            for col in optional_columns:
                if col in available_columns:
                    select_columns.append(col)
            
            # Fetch user data
            query = f"""
                SELECT {', '.join(select_columns)}
                FROM users
                WHERE author = ANY(%s)
            """
            
            cursor.execute(query, (batch_users,))
            user_data = cursor.fetchall()
            
            for user in user_data:
                # Get text content (check multiple possible column names)
                text_content = None
                for text_col in ['combined_text', 'text', 'content']:
                    if text_col in user and user.get(text_col):
                        text_content = user[text_col]
                        break
                
                if not text_content:
                    logger.debug(f"No text content for user {user['author']}")
                    continue
                
                # Prepare metadata for classification
                metadata = {
                    'subreddit': user['subreddit'],
                    'posting_frequency': user.get('posting_frequency', 0),
                    'temporal_pattern': user.get('temporal_pattern', ''),
                    'activity_level': user.get('activity_level', ''),
                    'behavioral_flags': user.get('behavioral_flags', [])
                }
                
                # Classify the text
                results = self.classifier.classify_text(text_content, metadata)
                
                # Determine primary spectrum
                primary_spectrum = None
                if results['spectrum_scores']:
                    primary_spectrum = max(
                        results['spectrum_scores'].items(),
                        key=lambda x: x[1]
                    )[0]
                
                # Determine risk level
                risk_level = 'low'
                if results['risk_flags']:
                    critical_flags = [f for f in results['risk_flags'] 
                                    if f['severity'] == 'CRITICAL']
                    if critical_flags:
                        risk_level = 'critical'
                    else:
                        risk_level = 'moderate'
                elif results['confidence'] > 0.7:
                    risk_level = 'moderate'
                
                # Update user with HiTOP labels
                update_cursor.execute("""
                    UPDATE users SET
                        hitop_primary_spectrum = %s,
                        hitop_scale_scores = %s,
                        hitop_spectrum_scores = %s,
                        hitop_risk_level = %s,
                        hitop_risk_flags = %s,
                        hitop_confidence = %s,
                        hitop_primary_concerns = %s,
                        hitop_labeled_at = CURRENT_TIMESTAMP
                    WHERE author = %s
                """, (
                    primary_spectrum,
                    json.dumps(results['scale_scores']),
                    json.dumps(results['spectrum_scores']),
                    risk_level,
                    json.dumps(results['risk_flags']),
                    results['confidence'],
                    results['primary_concerns'],
                    user['author']
                ))
                
                labeled_count += 1
            
            if labeled_count % 500 == 0:
                conn.commit()
                logger.info(f"Labeled {labeled_count} users...")
        
        conn.commit()
        return labeled_count
    
    def _analyze_cross_subreddit_patterns(self, conn):
        """Analyze how depression users are classified in other subreddits"""
        cursor = conn.cursor()
        
        logger.info("\n" + "="*60)
        logger.info("CROSS-SUBREDDIT ANALYSIS")
        logger.info("="*60)
        
        # Get classification patterns by subreddit
        cursor.execute("""
            SELECT 
                subreddit,
                hitop_primary_spectrum,
                hitop_risk_level,
                COUNT(*) as user_count,
                AVG(hitop_confidence) as avg_confidence
            FROM users
            WHERE author IN (
                SELECT DISTINCT author 
                FROM users 
                WHERE subreddit = 'depression'
            )
            AND hitop_primary_spectrum IS NOT NULL
            GROUP BY subreddit, hitop_primary_spectrum, hitop_risk_level
            ORDER BY subreddit, user_count DESC
        """)
        
        results = cursor.fetchall()
        current_subreddit = None
        
        for row in results:
            if row[0] != current_subreddit:
                current_subreddit = row[0]
                logger.info(f"\nSubreddit: r/{current_subreddit}")
                logger.info("-" * 40)
            
            logger.info(f"  {row[1]:<20} {row[2]:<10} {row[3]:>6} users (conf: {row[4]:.2f})")
    
    def _generate_summary_stats(self, conn):
        """Generate summary statistics"""
        cursor = conn.cursor()
        
        logger.info("\n" + "="*60)
        logger.info("SUMMARY STATISTICS")
        logger.info("="*60)
        
        # Overall HiTOP spectrum distribution
        cursor.execute("""
            SELECT 
                hitop_primary_spectrum,
                COUNT(*) as count,
                AVG(hitop_confidence) as avg_confidence
            FROM users
            WHERE author IN (
                SELECT DISTINCT author FROM users WHERE subreddit = 'depression'
            )
            AND hitop_primary_spectrum IS NOT NULL
            GROUP BY hitop_primary_spectrum
            ORDER BY count DESC
        """)
        
        logger.info("\nPrimary Spectrum Distribution:")
        for row in cursor.fetchall():
            logger.info(f"  {row[0]:<25} {row[1]:>6} users (conf: {row[2]:.2f})")
        
        # Risk level distribution
        cursor.execute("""
            SELECT 
                hitop_risk_level,
                COUNT(*) as count
            FROM users
            WHERE author IN (
                SELECT DISTINCT author FROM users WHERE subreddit = 'depression'
            )
            AND hitop_risk_level IS NOT NULL
            GROUP BY hitop_risk_level
            ORDER BY 
                CASE hitop_risk_level
                    WHEN 'critical' THEN 1
                    WHEN 'moderate' THEN 2
                    WHEN 'low' THEN 3
                END
        """)
        
        logger.info("\nRisk Level Distribution:")
        for row in cursor.fetchall():
            logger.info(f"  {row[0]:<10} {row[1]:>6} users")
        
        # Top scale patterns
        cursor.execute("""
            SELECT 
                scale_name,
                COUNT(*) as occurrences,
                AVG(CAST(score AS FLOAT)) as avg_score
            FROM (
                SELECT 
                    author,
                    jsonb_object_keys(hitop_scale_scores) as scale_name,
                    hitop_scale_scores->jsonb_object_keys(hitop_scale_scores) as score
                FROM users
                WHERE author IN (
                    SELECT DISTINCT author FROM users WHERE subreddit = 'depression'
                )
                AND hitop_scale_scores IS NOT NULL
            ) scale_data
            GROUP BY scale_name
            HAVING COUNT(*) > 10
            ORDER BY occurrences DESC
            LIMIT 10
        """)
        
        logger.info("\nTop HiTOP Scales Detected:")
        for row in cursor.fetchall():
            logger.info(f"  {row[0]:<30} {row[1]:>6} occurrences (avg: {row[2]:.2f})")
        
        # Show some example classifications
        cursor.execute("""
            SELECT 
                author,
                subreddit,
                hitop_primary_spectrum,
                hitop_primary_concerns,
                hitop_confidence,
                hitop_risk_level
            FROM users
            WHERE author IN (
                SELECT DISTINCT author FROM users WHERE subreddit = 'depression'
            )
            AND hitop_primary_spectrum IS NOT NULL
            AND hitop_confidence > 0.7
            ORDER BY hitop_confidence DESC
            LIMIT 5
        """)
        
        logger.info("\nExample High-Confidence Classifications:")
        logger.info("-" * 80)
        for row in cursor.fetchall():
            logger.info(f"User: {row[0][:8]}... | Subreddit: r/{row[1]}")
            logger.info(f"  Spectrum: {row[2]} | Concerns: {row[3]}")
            logger.info(f"  Confidence: {row[4]:.2f} | Risk: {row[5]}")
            logger.info("-" * 80)


def main():
    """Run the depression subreddit analysis"""
    
    # Database configuration
    db_config = {
        "host": "localhost",
        "database": "reddit_analysis",
        "user": "postgres",
        "password": "2450!",
        "port": 5432
    }
    
    # Initialize analyzer
    analyzer = DepressionSubredditAnalyzer(db_config)
    
    # Run analysis on the preprocessed database
    # Try different database names based on what's available
    possible_dbs = ["reddit_full_features", "reddit_behavioral_hitop", "reddit_basic_cleaned"]
    
    for db_name in possible_dbs:
        try:
            logger.info(f"Attempting to analyze database: {db_name}")
            analyzer.analyze_depression_users(db_name)
            break
        except psycopg2.OperationalError as e:
            logger.warning(f"Could not connect to {db_name}: {e}")
            continue
    
    logger.info("\n✓ Depression subreddit HiTOP analysis complete!")


if __name__ == "__main__":
    main()