# Benchmarking POC

Small proof-of-concept for location benchmarking.

Included files
- `benchmark.py` — main script (functional PoC)
- `sample_analyses.json` — sample data used for tests
- `.gitignore` — repository ignore rules

Quick start
1. Initialize a local git repo and add only the three files:

```bash
git init
git add benchmark.py README.md sample_analyses.json
git commit -m "Initial import: benchmarking PoC"
```

2a. Create a public GitHub repo (web UI): create a new repo, then follow the instructions to push your local repo.

2b. Or use `gh` CLI (GitHub CLI):

```bash
gh repo create my-benchmark-poc --public --source=. --remote=origin --push
```

Notes
- If you previously tracked other files, run `git rm --cached -r .` then re-add the three files to ensure only they are tracked.
- This repo intentionally includes only `benchmark.py`, `README.md`, and `sample_analyses.json`.
# Benchmarking Feature - PoC Implementation

## Overview
This is a Proof of Concept (PoC) for the benchmarking analysis flow. The system compares a specific location analysis against comparable peer records to provide business context through statistical metrics and natural language summaries.

## Technical Approach

### 1. Geospatial Indexing (H3)
- **Resolution 8**: Coordinates are indexed into H3 cells (~0.7 km²) for efficient spatial querying[cite: 4, 7].
- **Expanding Search**: If fewer than 5 distinct users are found, the engine automatically expands the search radius from the target cell (Ring 0) up to Ring 3 (37 cells)[cite: 4, 6].

### 2. Peer Filtering Logic
To ensure a fair comparison, peers are filtered based on:
- **Category**: Must share at least one business category[cite: 4].
- **Transport Mode**: Exact match required[cite: 4].
- **Distance Tolerance**: Similar travel time (within a ±2 minute window)[cite: 4].
- **Privacy Rule**: Excludes the current user's own historical data[cite: 4, 6].

### 3. Statistical Analysis
- **Threshold**: Requires a minimum of **5 distinct users** before calculating metrics to ensure statistical validity and protect privacy[cite: 4, 6].
- **Metrics**: Calculates Median, 25th Percentile (Q1), 75th Percentile (Q3), and the user's specific Percentile Rank using SciPy[cite: 4].
- **Localization**: Generates a one-line summary in Italian for immediate business insight[cite: 4, 5].

## Performance & Results
- **Average Latency**: ~15-32ms (Tested on sample data)[cite: 7].
- **Target**: <500ms (Result: **PASS** ✅)[cite: 7].
- **Sample Test**: For the provided 20 records, the system correctly returns `INSUFFICIENT_PEERS` for cases like Bolzano or sparse Milan categories, confirming the privacy logic is robust[cite: 5, 6].

## How to Run
Ensure dependencies are installed (`pandas`, `h3`, `scipy`), then run:
```bash
python benchmark.py