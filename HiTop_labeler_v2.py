#!/usr/bin/env python3
"""
NewHiTop Phase 1 — HiTOP Author Labeling System v2

Changes from v1 (HiTop_labeler_A+.py):
- Reads directly from extracted/combined/ (no manual copy to aaaaa/)
- Outputs to labeled/
- Adds subreddit column to output
- Skip-if-exists for resumability
- Processing manifest for tracking
- No changes to symptom dictionary, window logic, or matching
"""

import pandas as pd
import numpy as np
import re
import os
import sys
import pickle
import glob
import csv
import time
from datetime import datetime
from collections import defaultdict
from fuzzywuzzy import fuzz
import warnings
from multiprocessing import Pool, cpu_count
import logging

warnings.filterwarnings('ignore')

# ============================================================
# Configuration
# ============================================================
INPUT_DIR = "/media/dft/Expansion/HiTop_v2/extracted/combined"
OUTPUT_DIR = "/media/dft/Expansion/HiTop_v2/labeled"
LOG_DIR = "/media/dft/Expansion/HiTop_v2/logs"
METADATA_DIR = "/media/dft/Expansion/HiTop_v2/metadata"
MANIFEST_FILE = os.path.join(METADATA_DIR, "labeling_manifest.csv")

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(METADATA_DIR, exist_ok=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(LOG_DIR,
            f"labeling_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"))
    ]
)
logger = logging.getLogger(__name__)


def write_manifest_row(subreddit, authors_processed, authors_with_symptoms, duration_sec):
    """Append a row to the labeling manifest CSV"""
    file_exists = os.path.exists(MANIFEST_FILE)
    with open(MANIFEST_FILE, 'a', newline='') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(['subreddit', 'authors_processed', 'authors_with_symptoms',
                           'duration_sec', 'timestamp'])
        writer.writerow([subreddit, authors_processed, authors_with_symptoms,
                        duration_sec, datetime.now().isoformat()])


class HiTOPAuthorLabeler:
    def __init__(self, fuzzy_threshold=85):
        self.hitop_symptoms = self.load_hitop_symptoms()
        self.current_file = None
        self.fuzzy_threshold = fuzzy_threshold

        self.compiled_patterns = {}
        for spectrum, symptoms in self.hitop_symptoms.items():
            self.compiled_patterns[spectrum] = [
                (symptom, re.compile(r'\b' + re.escape(symptom.lower()) + r'\b'))
                for symptom in symptoms
            ]

        self.clinical_terms = [
            'diagnosed', 'diagnosis', 'medication', 'therapy', 'therapist',
            'psychiatrist', 'counselor', 'treatment', 'prescribed', 'disorder'
        ]
        self.colloquial_terms = [
            'big sad', 'brain fog', 'exec dysfunction', 'spiral', 'triggered',
            'dissociating', 'panic mode', 'meltdown', 'shutdown', 'masking'
        ]
        self.help_seeking_terms = [
            'anyone else', 'need advice', 'what helps', 'looking for support',
            'how do you cope', 'tips for', 'struggling with'
        ]
        self.clinical_patterns = [
            re.compile(r'\b' + term + r'\b', re.IGNORECASE) for term in self.clinical_terms
        ]
        self.colloquial_patterns = [
            re.compile(r'\b' + term + r'\b', re.IGNORECASE) for term in self.colloquial_terms
        ]
        self.help_patterns = [
            re.compile(term, re.IGNORECASE) for term in self.help_seeking_terms
        ]

    def load_hitop_symptoms(self):
        """Identical symptom dictionary from v1 — 193 symptoms across 6 spectrums"""
        return {
            'internalizing': [
                'depression', 'depressed', 'dysphoria', 'sadness', 'sad', 'lassitude', 'insomnia',
                'suicidality', 'suicidal', 'suicide', 'kill myself', 'end it all', 'anxiety',
                'anxious', 'worry', 'worried', 'nervousness', 'nervous', 'panic', 'phobia', 'fear',
                'emotional lability', 'mood swings', 'separation insecurity', 'abandonment fears',
                'submissiveness', 'perseveration', 'anhedonia', 'social anxiety', 'performance anxiety',
                'generalized anxiety', 'ptsd', 'trauma', 'obsessive', 'compulsive', 'ocd',
                'eating disorder', 'anorexia', 'bulimia', 'sexual dysfunction', 'irritability',
                'irritable', 'guilt', 'guilty', 'shame', 'ashamed', 'hopelessness', 'hopeless',
                'pessimism', 'pessimistic', 'fatigue', 'tired', 'exhausted', 'concentration problems',
                'cant focus', 'worthlessness', 'worthless', 'tearfulness', 'crying', 'appetite changes',
                'weight changes', 'psychomotor agitation', 'memory problems', 'restlessness', 'restless',
                'tension', 'tense', 'muscle tension', 'avoidance', 'avoiding', 'checking',
                'reassurance seeking', 'agoraphobia', 'social phobia', 'specific phobia'
            ],
            'thought_disorder': [
                'delusions', 'delusional', 'hallucinations', 'hallucinating', 'hearing voices',
                'seeing things', 'disorganization', 'disorganized', 'peculiarity', 'unusual beliefs',
                'magical thinking', 'unusual experiences', 'perceptual aberrations', 'fantasy proneness',
                'dissociation', 'dissociating', 'depersonalization', 'derealization', 'mania', 'manic',
                'grandiosity', 'grandiose', 'racing thoughts', 'flight of ideas', 'psychotic', 'psychosis',
                'paranoid ideation', 'paranoid', 'paranoia', 'suspiciousness', 'suspicious',
                'eccentric behavior', 'cognitive slippage', 'loose associations', 'reality distortion',
                'bizarre behavior', 'catatonia', 'thought disorder', 'disorganized thinking',
                'persecution delusions', 'grandiose delusions', 'somatic delusions', 'auditory hallucinations',
                'visual hallucinations', 'tactile hallucinations', 'negative symptoms', 'cognitive deficits'
            ],
            'detachment': [
                'emotional detachment', 'emotionally numb', 'emotional numbness', 'numb', 'anhedonia',
                'social withdrawal', 'withdrawn', 'isolation', 'isolated', 'alone', 'lonely',
                'romantic disinterest', 'intimacy avoidance', 'inexpressivity', 'flat affect',
                'avolition', 'lack of motivation', 'unmotivated', 'introversion', 'introverted',
                'social avoidance', 'blunted affect', 'reduced emotional expression', 'social discomfort',
                'interpersonal coldness', 'lack of close relationships', 'no friends', 'restricted emotional range',
                'apathy', 'apathetic', 'indifference', 'indifferent', 'dont care'
            ],
            'disinhibited_externalizing': [
                'impulsivity', 'impulsive', 'rash action', 'irresponsibility', 'irresponsible',
                'unreliability', 'unreliable', 'distractibility', 'distracted', 'attention problems',
                'adhd', 'add', 'disorganization', 'poor planning', 'risk taking', 'risky',
                'sensation seeking', 'thrill seeking', 'antisocial behavior', 'rule violations',
                'substance use', 'alcohol abuse', 'alcoholic', 'drug abuse', 'drugs', 'addiction',
                'substance dependence', 'inattention', 'hyperactivity', 'hyperactive', 'restlessness',
                'conduct problems', 'delinquency', 'aggressive behavior', 'aggressive', 'theft',
                'stealing', 'destruction of property', 'fighting', 'physical aggression', 'tolerance',
                'withdrawal', 'craving', 'urges', 'failed quit attempts', 'substance problems',
                'fidgeting', 'motor restlessness', 'poor concentration', 'mind wandering',
                'forgetfulness', 'forgetful', 'reckless behavior', 'reckless'
            ],
            'antagonistic_externalizing': [
                'manipulativeness', 'manipulative', 'exploitation', 'exploiting', 'deceitfulness',
                'deceitful', 'lying', 'liar', 'dishonesty', 'dishonest', 'callousness', 'callous',
                'lack of empathy', 'no empathy', 'grandiosity', 'narcissism', 'narcissistic',
                'aggression', 'hostile', 'hostility', 'rudeness', 'rude', 'interpersonal cruelty',
                'cruel', 'domineering', 'controlling', 'control freak', 'suspiciousness',
                'paranoid thinking', 'fraud', 'financial crimes', 'arrogance', 'arrogant',
                'superiority feelings', 'superior', 'exploitation of others', 'lack of remorse',
                'no remorse', 'superficial charm', 'entitlement', 'entitled', 'privilege expectations',
                'vindictiveness', 'vindictive', 'revenge seeking', 'revenge', 'pathological lying',
                'violence', 'violent'
            ],
            'somatoform': [
                'somatic distress', 'physical complaints', 'health anxiety', 'hypochondriasis',
                'hypochondriac', 'pain complaints', 'chronic pain', 'pain', 'fatigue', 'tired',
                'exhaustion', 'exhausted', 'gastrointestinal symptoms', 'stomach problems', 'gi issues',
                'cardiovascular symptoms', 'heart problems', 'chest pain', 'neurological symptoms',
                'headaches', 'migraines', 'conversion symptoms', 'body dysmorphic concerns',
                'medical preoccupation', 'health worries', 'physical symptoms'
            ]
        }

    def create_word_windows(self, text, window_size=150, overlap=50):
        if not text or pd.isna(text):
            return []
        words = text.split()
        if len(words) <= window_size:
            return [text]
        step = window_size - overlap
        return [' '.join(words[i:i + window_size]) for i in range(0, len(words), step)]

    def load_pickle_file(self, filepath):
        try:
            logger.info(f"Loading: {os.path.basename(filepath)}")
            with open(filepath, 'rb') as f:
                data = pickle.load(f)
            if isinstance(data, pd.DataFrame):
                logger.info(f"Loaded DataFrame with shape: {data.shape}")
                self.current_file = os.path.basename(filepath)
                return data
            else:
                logger.warning(f"File contains {type(data)}, not a DataFrame")
                return None
        except Exception as e:
            logger.error(f"Error loading file: {str(e)}")
            return None

    def detect_symptoms_in_text(self, text, use_fuzzy=False):
        if pd.isna(text) or not isinstance(text, str):
            return {}, 0, 0, 0

        text_lower = text.lower()
        detected = defaultdict(list)

        for spectrum, patterns in self.compiled_patterns.items():
            for symptom, pattern in patterns:
                if pattern.search(text_lower):
                    detected[spectrum].append(symptom)

        clinical_count = sum(1 for p in self.clinical_patterns if p.search(text))
        colloquial_count = sum(1 for p in self.colloquial_patterns if p.search(text))
        help_seeking_count = sum(1 for p in self.help_patterns if p.search(text))

        return dict(detected), clinical_count, colloquial_count, help_seeking_count

    def process_author_texts(self, df, subreddit_name=''):
        if 'author' not in df.columns:
            logger.error("'author' column not found in data")
            return None

        text_columns = ['submission_titles', 'submission_selftext', 'comment_text']
        available_columns = [col for col in text_columns if col in df.columns]

        if not available_columns:
            logger.error("No text columns found")
            return None

        logger.info(f"Analyzing text columns: {available_columns}")
        logger.info(f"Processing {len(df)} rows...")

        BATCH_SIZE = 10000
        SAVE_EVERY_N_BATCHES = 20  # Save every 200k rows (raised from 10)

        author_results = []
        processed_count = 0
        batch_count = 0
        temp_results = []

        temp_dir = os.path.join(OUTPUT_DIR, 'temp_batches')
        os.makedirs(temp_dir, exist_ok=True)
        base_filename = os.path.splitext(os.path.basename(self.current_file))[0] if self.current_file else 'unknown'

        start_time = time.time()

        for idx, row in df.iterrows():
            author = row['author']
            if author in ['[deleted]', '[removed]', 'AutoModerator', None, np.nan]:
                continue

            processed_count += 1
            if processed_count % 5000 == 0:
                elapsed = time.time() - start_time
                rate = processed_count / elapsed if elapsed > 0 else 0
                remaining = (len(df) - processed_count) / rate if rate > 0 else 0
                logger.info(f"  {processed_count:,}/{len(df):,} rows "
                           f"({processed_count/len(df)*100:.1f}%) "
                           f"| {rate:.0f} rows/s | ETA: {remaining/60:.0f}m")

            all_occurrences = defaultdict(list)
            total_windows = 0
            windows_with_symptoms = 0
            total_clinical = 0
            total_colloquial = 0
            total_help_seeking = 0
            field_results = {}

            total_text_length = 0
            for text_field in available_columns:
                text_content = str(row[text_field]) if not pd.isna(row[text_field]) else ""
                total_text_length += len(text_content)

            use_smaller_windows = total_text_length > 50000

            for text_field in available_columns:
                field_detected = defaultdict(list)
                field_windows = 0
                field_windows_with_symptoms = 0
                field_clinical = 0
                field_colloquial = 0
                field_help = 0

                text_content = str(row[text_field]) if not pd.isna(row[text_field]) else ""

                if use_smaller_windows:
                    windows = self.create_word_windows(text_content, window_size=100, overlap=25)
                else:
                    windows = self.create_word_windows(text_content)

                field_windows = len(windows)
                total_windows += field_windows

                for window in windows:
                    detected, clinical, colloquial, help_seeking = self.detect_symptoms_in_text(
                        window, use_fuzzy=False)

                    if detected:
                        field_windows_with_symptoms += 1
                        windows_with_symptoms += 1
                        for spectrum, symptoms in detected.items():
                            field_detected[spectrum].extend(symptoms)
                            all_occurrences[spectrum].extend(symptoms)

                    field_clinical += clinical
                    field_colloquial += colloquial
                    field_help += help_seeking
                    total_clinical += clinical
                    total_colloquial += colloquial
                    total_help_seeking += help_seeking

                field_results[text_field] = {
                    'windows': field_windows,
                    'windows_with_symptoms': field_windows_with_symptoms,
                    'detected': dict(field_detected),
                    'clinical': field_clinical,
                    'colloquial': field_colloquial,
                    'help_seeking': field_help
                }

            # Build author profile — v2 adds subreddit column
            author_profile = {
                'author': author,
                'subreddit': subreddit_name or row.get('subreddit', ''),
                'total_posts': 1,
                'total_windows': total_windows,
                'windows_analyzed': total_windows
            }

            for field in available_columns:
                if field in field_results:
                    author_profile[f'{field}_windows'] = field_results[field]['windows']
                    author_profile[f'{field}_windows_with_symptoms'] = field_results[field]['windows_with_symptoms']

            all_symptoms = []
            all_symptoms_with_duplicates = []
            spectrum_count = 0

            for spectrum in self.hitop_symptoms.keys():
                symptoms = all_occurrences.get(spectrum, [])

                author_profile[f'{spectrum}_all_occurrences'] = ', '.join(symptoms)
                author_profile[f'{spectrum}_total_occurrences'] = len(symptoms)

                unique_symptoms = []
                seen = set()
                for symptom in symptoms:
                    if symptom not in seen:
                        unique_symptoms.append(symptom)
                        seen.add(symptom)

                author_profile[f'{spectrum}_symptoms'] = ', '.join(unique_symptoms)
                author_profile[f'{spectrum}_count'] = len(unique_symptoms)

                if unique_symptoms:
                    spectrum_count += 1
                all_symptoms.extend(unique_symptoms)
                all_symptoms_with_duplicates.extend(symptoms)

            author_profile['total_unique_symptoms'] = len(set(all_symptoms))
            author_profile['total_symptom_occurrences'] = len(all_symptoms_with_duplicates)

            spectrum_counts = {s: author_profile[f'{s}_count'] for s in self.hitop_symptoms.keys()}
            if any(spectrum_counts.values()):
                dominant = max(spectrum_counts.items(), key=lambda x: x[1])
                author_profile['dominant_spectrum'] = dominant[0]
                author_profile['dominant_spectrum_count'] = dominant[1]
            else:
                author_profile['dominant_spectrum'] = 'none'
                author_profile['dominant_spectrum_count'] = 0

            author_profile['windows_with_symptoms'] = windows_with_symptoms
            author_profile['symptom_consistency'] = windows_with_symptoms / total_windows if total_windows > 0 else 0
            author_profile['avg_symptoms_per_window'] = len(all_symptoms_with_duplicates) / total_windows if total_windows > 0 else 0
            author_profile['spectrum_diversity'] = spectrum_count
            author_profile['clinical_language_count'] = total_clinical
            author_profile['colloquial_count'] = total_colloquial
            author_profile['help_seeking_language'] = total_help_seeking

            temp_results.append(author_profile)

            if len(temp_results) >= BATCH_SIZE:
                batch_count += 1
                if batch_count % SAVE_EVERY_N_BATCHES == 0:
                    logger.info(f"Saving intermediate results at {processed_count:,} rows...")
                    batch_filename = f"{base_filename}_batch_{batch_count//SAVE_EVERY_N_BATCHES}.pkl"
                    batch_path = os.path.join(temp_dir, batch_filename)
                    author_results.extend(temp_results)
                    temp_df = pd.DataFrame(author_results)
                    with open(batch_path, 'wb') as f:
                        pickle.dump(temp_df, f)
                    logger.info(f"Saved {len(temp_df):,} results to {batch_filename}")
                    temp_results = []
                else:
                    author_results.extend(temp_results)
                    temp_results = []

        if temp_results:
            author_results.extend(temp_results)

        duration = time.time() - start_time
        logger.info(f"Completed processing {processed_count:,} rows in {duration:.0f}s")

        # Clean up temp files
        temp_files = glob.glob(os.path.join(temp_dir, f"{base_filename}_batch_*.pkl"))
        for temp_file in temp_files:
            try:
                os.remove(temp_file)
            except Exception:
                pass

        return pd.DataFrame(author_results)

    def summarize_and_save(self, author_df, input_filename):
        base = os.path.splitext(os.path.basename(input_filename))[0]

        author_pkl_path = os.path.join(OUTPUT_DIR, f'{base}_hitop_authors.pkl')
        with open(author_pkl_path, 'wb') as f:
            pickle.dump(author_df, f)
        logger.info(f'Saved author-level results to: {author_pkl_path}')

        summary = {
            'file': base,
            'total_authors': len(author_df),
            'authors_with_symptoms': int((author_df['total_unique_symptoms'] > 0).sum()),
            'mean_symptom_consistency': author_df['symptom_consistency'].mean(),
            'mean_total_unique_symptoms': author_df['total_unique_symptoms'].mean(),
        }

        for field in ['submission_titles', 'submission_selftext', 'comment_text']:
            if f'{field}_windows' in author_df.columns:
                summary[f'mean_{field}_windows'] = author_df[f'{field}_windows'].mean()
                if f'{field}_windows_with_symptoms' in author_df.columns:
                    total_w = author_df[f'{field}_windows'].sum()
                    summary[f'mean_{field}_symptom_rate'] = (
                        author_df[f'{field}_windows_with_symptoms'].sum() / total_w
                        if total_w > 0 else 0
                    )

        summary_df = pd.DataFrame([summary])
        summary_csv_path = os.path.join(OUTPUT_DIR, f'{base}_summary.csv')
        summary_df.to_csv(summary_csv_path, index=False)
        logger.info(f'Saved summary to: {summary_csv_path}')

    def process_file(self, filepath):
        df = self.load_pickle_file(filepath)
        if df is None:
            return None

        # Extract subreddit name from filename (e.g., "depression_combined.pkl" → "depression")
        subreddit_name = os.path.basename(filepath).replace('_combined.pkl', '')

        author_df = self.process_author_texts(df, subreddit_name=subreddit_name)
        if author_df is None or author_df.empty:
            logger.warning(f"No results generated for {subreddit_name}")
            return None

        self.summarize_and_save(author_df, filepath)
        return author_df


def process_single_file(filepath):
    """Process a single file — used by multiprocessing"""
    subreddit = os.path.basename(filepath).replace('_combined.pkl', '')

    # Skip if already labeled
    output_path = os.path.join(OUTPUT_DIR,
        f"{os.path.splitext(os.path.basename(filepath))[0]}_hitop_authors.pkl")
    if os.path.exists(output_path):
        logger.info(f"Skipping {subreddit} - already labeled")
        return subreddit, 'skipped', 0, 0

    start_time = time.time()
    labeler = HiTOPAuthorLabeler()
    author_df = labeler.process_file(filepath)

    duration = time.time() - start_time

    if author_df is not None and not author_df.empty:
        authors_processed = len(author_df)
        authors_with_symptoms = int((author_df['total_unique_symptoms'] > 0).sum())
        write_manifest_row(subreddit, authors_processed, authors_with_symptoms, duration)
        return subreddit, 'success', authors_processed, authors_with_symptoms
    else:
        write_manifest_row(subreddit, 0, 0, duration)
        return subreddit, 'empty', 0, 0


def process_all_files(target_subreddits=None):
    """Process all combined pickle files.

    Args:
        target_subreddits: Optional list of subreddit names to process.
                          If None, processes all *_combined.pkl files in INPUT_DIR.
    """
    pickle_files = glob.glob(os.path.join(INPUT_DIR, "*_combined.pkl"))

    if target_subreddits:
        pickle_files = [f for f in pickle_files
                       if os.path.basename(f).replace('_combined.pkl', '') in target_subreddits]

    if not pickle_files:
        logger.warning(f"No pickle files found in {INPUT_DIR}")
        return

    # Sort by file size (smallest first)
    pickle_files.sort(key=lambda x: os.path.getsize(x))

    logger.info("=" * 60)
    logger.info("NewHiTop v2 — HiTOP Author Labeler")
    logger.info("=" * 60)
    logger.info(f"Input: {INPUT_DIR}")
    logger.info(f"Output: {OUTPUT_DIR}")
    logger.info(f"Files to process: {len(pickle_files)}")

    num_workers = min(cpu_count(), 8)
    logger.info(f"Using {num_workers} CPU cores")

    with Pool(processes=num_workers) as pool:
        results = pool.map(process_single_file, pickle_files)

    # Summary
    successful = [r for r in results if r[1] == 'success']
    skipped = [r for r in results if r[1] == 'skipped']
    empty = [r for r in results if r[1] == 'empty']

    total_authors = sum(r[2] for r in results)
    total_with_symptoms = sum(r[3] for r in results)

    logger.info(f"\n{'=' * 60}")
    logger.info(f"Labeling complete:")
    logger.info(f"  Successful: {len(successful)}")
    logger.info(f"  Skipped (already done): {len(skipped)}")
    logger.info(f"  Empty: {len(empty)}")
    logger.info(f"  Total authors labeled: {total_authors:,}")
    logger.info(f"  Authors with symptoms: {total_with_symptoms:,}")
    logger.info(f"  Manifest: {MANIFEST_FILE}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        targets = set(sys.argv[1:])
        logger.info(f"Processing specific subreddits: {targets}")
        process_all_files(target_subreddits=targets)
    else:
        process_all_files()
