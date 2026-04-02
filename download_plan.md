# Reddit Data Download Plan

## Goal
Download ~150+ additional subreddits from the Academic Torrents per-subreddit archive onto the Expansion drive, adding to the ~115 subreddits already in `/media/dft/Expansion/Sean/Reddit_Dump_7.25.2025/`.

## Source
**Academic Torrents — Per-Subreddit Archive (2005-2024)**
https://academictorrents.com/details/56aa49f9653ba545f48df2e33679f014d2829c10

Top 40,000 subreddits as individual `{subreddit}_submissions.zst` and `{subreddit}_comments.zst` files. Selectively downloadable.

## Storage
- **Target directory**: `/media/dft/Expansion/Sean/Reddit_Dump_7.25.2025/`
- **Available space**: 5.1 TB free on Expansion drive
- **Estimated download size**: 200-500 GB (depends on subreddit sizes)

## Prerequisites

### Step 1: Install qbittorrent-nox (headless torrent client)
```bash
sudo apt install -y qbittorrent-nox
```
We use the headless version so it can run in a tmux session without needing a GUI.

### Step 2: Create a tmux session
```bash
tmux new -s reddit-download
```

### Step 3: Start qbittorrent-nox
```bash
qbittorrent-nox
```
On first run it will ask you to accept the legal notice. After that it starts a web UI at `http://localhost:8080`. Default credentials: admin / adminadmin (change on first login).

### Step 4: Download the .torrent file
```bash
# From the Academic Torrents page, download the .torrent file
wget -O /tmp/reddit_subreddits.torrent "https://academictorrents.com/download/56aa49f9653ba545f48df2e33679f014d2829c10.torrent"
```

### Step 5: Add torrent via Web API and select files
The torrent contains ~80,000 files (submissions + comments for ~40,000 subreddits). We need to:
1. Add the torrent to qbittorrent-nox via its Web API
2. Pause it immediately
3. Get the full file list and find the indices for our target subreddits
4. Set only those files to download, skip everything else
5. Resume the torrent

```bash
# Login to Web API
curl -c /tmp/qb_cookies.txt -X POST http://localhost:8080/api/v2/auth/login \
  -d "username=admin&password=adminadmin"

# Add torrent (paused) with save path
curl -b /tmp/qb_cookies.txt -X POST http://localhost:8080/api/v2/torrents/add \
  -F "torrents=@/tmp/reddit_subreddits.torrent" \
  -F "savepath=/media/dft/Expansion/Sean/Reddit_Dump_7.25.2025/" \
  -F "paused=true"

# Get torrent hash (needed for all subsequent API calls)
curl -b /tmp/qb_cookies.txt http://localhost:8080/api/v2/torrents/info | python3 -m json.tool

# Get file list (will be large — pipe to file)
HASH="<torrent_hash_from_above>"
curl -b /tmp/qb_cookies.txt "http://localhost:8080/api/v2/torrents/files?hash=$HASH" > /tmp/torrent_files.json

# Use Python script (Step 6) to identify file indices for target subreddits
python3 /home/dft/Desktop/Sean\ Workspace/HiTop/select_torrent_files.py

# Set file priorities: 0 = skip, 1 = normal download
# Skip ALL files first
curl -b /tmp/qb_cookies.txt -X POST http://localhost:8080/api/v2/torrents/filePrio \
  -d "hash=$HASH&id=0|1|2|...(all indices)&priority=0"

# Then enable only our target files
curl -b /tmp/qb_cookies.txt -X POST http://localhost:8080/api/v2/torrents/filePrio \
  -d "hash=$HASH&id=<target_indices>&priority=1"

# Resume torrent
curl -b /tmp/qb_cookies.txt -X POST http://localhost:8080/api/v2/torrents/resume \
  -d "hashes=$HASH"
```

### Step 6: Python script to select target files from torrent
A script will be created at `select_torrent_files.py` that:
1. Reads `/tmp/torrent_files.json`
2. Matches filenames against our target subreddit list
3. Outputs the file indices to pass to the qbittorrent API
4. Also skips any subreddits already in the download directory

### Step 7: Detach tmux and monitor
```bash
# Detach from tmux
# Press: Ctrl+B, then D

# Reattach anytime to check progress
tmux attach -t reddit-download

# Or check progress via API without reattaching
curl -b /tmp/qb_cookies.txt http://localhost:8080/api/v2/torrents/info | python3 -c "
import json, sys
data = json.load(sys.stdin)
for t in data:
    pct = t['progress'] * 100
    speed = t['dlspeed'] / 1024 / 1024
    print(f'Progress: {pct:.1f}% | Speed: {speed:.1f} MB/s | ETA: {t.get(\"eta\", \"?\")}s')
"
```

## Target Subreddits

### Already Downloaded (~115 subreddits)
abusesurvivors, abusiveparents, abusiverelationships, AcademicBiblical, AcademicPhilosophy, AcademicPsychology, AcademicQuran, ADHD, ADHD_partners, ADHD_Programmers, AliensAmongUs, AliensAndUFOs, AskAcademia, AskAcademiaUK, AskConservatives, AskMen, AskMenRelationships, AskStatistics, askteenboys, AskTeenGirls, AskTeens, atheism, autism, Autistic, AutisticAdults, AutisticPeeps, AutisticWithADHD, CanadianPolitics, ChemResearch, christiandatingadvice, ClinicalPsychology, clinicalresearch, costa_rica, dating, dating_advice, datingadvice, datingadviceformen, DatingAfterThirty, DatingOverSixty, Debate, domesticviolence, DrugNerds, evilautism, FemaleDatingStrategy, Finland, ForeverAloneDating, ForeverAloneWomen, FreedomNewsPolitics, FringeTheory, gayrelationships, Harvard, iamverysmart, Iceland, Incels, IncelsInAction, IncelsWithoutHate, incest, incest_relationships, learnmachinelearning, MachineLearning, ManyATrueNerd, math, MathHelp, mit, NarcAbuseAndDivorce, NarcissisticAbuse, NarcissisticMothers, NarcissisticSpouses, neurodiversity, Nonbinaryteens, PansexualTeens, Physics, PhysicsHelp, PhysicsStudents, PoliticalOpinions, PoliticalPhilosophy, PoliticalRaceplay, PoliticalScience, princeton, psychologyofsex, psychologyresearch, psychologystudents, raisedbyborderlines, raisedbynarcissists, raisedbywolves, relationship_advice, relationshipadvice, relationshipgoals, relationships, relationships_advice, relationship_tips, religion, religiousfruitcake, research, researchchemicals, sociology, sociopath, SpicyAutism, SpicyChatAI, stanford, teenageengineering, teenagers, therapyabuse, TopConspiracy, ToxicMoldExposure, ToxicRelationships, traumacore, traumatizeThemBack, troubledteens, truechildfree, truegaming, TrueNarcissisticAbuse, TruthLeaks, Truthoffmychest, TwoXADHD, TwoXChromosomes, TwoXIndia, uchicago, ufo, UFObelievers, UFOs, UFOs_Archives, UFOscience, yale

### New Subreddits to Download (~150+ targets)

#### Mental Health — Core Clinical (High Priority)
- Anxiety
- bipolar
- BipolarReddit
- BPD
- BorderlinePDisorder
- CPTSD
- depression
- depression_help
- depressed
- dysthymia
- mentalhealth
- mentalillness
- OCD
- PTSD
- Psychosis
- schizophrenia
- schizoaffective
- Schizotypal
- socialanxiety
- SuicideWatch
- selfharm
- lonely
- Agoraphobia
- PanicAttack
- PanicDisorder
- HealthAnxiety
- thanatophobia

#### Dissociative & Trauma
- DID
- dpdr
- Dissociation
- OSDD
- traumatoolbox

#### Eating Disorders
- EatingDisorders
- EDAnonymous
- fuckeatingdisorders
- bingeeatingdisorder
- AnorexiaNervosa
- bulimia
- ARFID
- ProRecovery

#### Substance Use & Addiction
- addiction
- alcoholism
- StopDrinking
- leaves (cannabis quitting)
- OpiatesRecovery
- REDDITORSINRECOVERY
- PornAddiction
- pornfree
- NoFap
- stopdrinking

#### Personality Disorders
- NPD
- ASPD
- AvPD
- Codependency
- DependentPersonalityDisorder

#### Neurodevelopmental
- aspergers
- AutismInWomen
- adhdwomen
- aspergirls
- AutismTranslated
- SensoryProcessingDisorder

#### Therapy & Treatment
- TalkTherapy
- therapy
- EMDR
- CBT
- DBT
- Meditation
- psychotherapy

#### General — High Volume (Incidental Self-Disclosure)
- AskReddit
- offmychest
- TrueOffMyChest
- confession
- CasualConversation
- unpopularopinion
- vent
- rant
- Advice
- needadvice
- DecidingToBeBetter
- selfimprovement
- GetMotivated
- internetparents
- MomForAMinute
- DadForAMinute

#### Relationship & Support
- survivorsofabuse
- DeadBedrooms
- divorce
- BreakUps
- ExNoContact
- JustNoSO
- JustNoMIL
- JustNoFamily
- emotionalabuse
- loveafterporn

#### Hobby & Lifestyle Controls
- gaming
- movies
- books
- cooking
- gardening
- photography
- fitness
- running
- cycling
- woodworking
- knitting
- golf
- tennis
- swimming
- boardgames
- hiking
- camping
- fishing
- DIY
- HomeImprovement

#### Finance & Career Controls
- personalfinance
- investing
- FinancialPlanning
- careerguidance
- cscareerquestions
- sysadmin
- learnprogramming
- todayilearned
- askscience

#### Regional Controls
- australia
- canada
- unitedkingdom
- london
- toronto
- seattle
- nyc
- losangeles
- chicago
- sanfrancisco

## Estimated Timeline
- **Download**: 1-5 days depending on connection speed and seeder availability
- **Processing (zst → pickle)**: 1-2 days using existing pipeline
- **HiTOP labeling**: 2-4 days for new subreddits

## Post-Download Steps
1. Verify all target files downloaded completely
2. Run `new_zst_to_pickle_A+.py` with `BASE_DIR` pointing to the download directory
3. Modify pipeline for cross-subreddit author tracking (separate task)
4. Run HiTOP labeling on new data
5. Load into PostgreSQL

## Notes
- The torrent may not have every subreddit listed above (smaller subs may not be in the top 40k). The selection script will report which targets were found and which were missing.
- Some subreddit names are case-sensitive in the torrent files. The selection script will do case-insensitive matching.
- The Expansion drive is exFAT or NTFS — both handle large files fine but NTFS on Linux can be slow for heavy writes. Monitor write speeds; if slow, consider reformatting to ext4 (would erase drive contents).
- qbittorrent-nox runs entirely in the terminal. No desktop GUI needed.
