import json
import time
import pandas as pd
import h3
from scipy import stats


# Load and prepare the data - filter completed analyses and add H3 indices
def prepare_data(analyses_data):
    df = pd.DataFrame(analyses_data)
    
    # Keep only completed analyses (non-empty analysis_completed array)
    df['is_complete'] = df['analysis_completed'].apply(
        lambda x: isinstance(x, list) and len(x) > 0
    )
    df = df[df['is_complete']].copy()
    
    # Add H3 cells at resolution 8 (about 73m x 73m squares)
    df['h3_cell'] = df.apply(
        lambda row: h3.latlng_to_cell(
            float(row['latitude']),
            float(row['longitude']),
            8
        ),
        axis=1
    )
    
    # Numeric types
    df['location_score'] = pd.to_numeric(df['location_score'], errors='coerce')
    df['distance_minutes'] = df['input_params'].apply(
        lambda x: x.get('distance_minutes') if isinstance(x, dict) else None
    )
    df['distance_minutes'] = pd.to_numeric(df['distance_minutes'], errors='coerce')
    
    return df


def get_categories(analysis):
    return analysis.get('input_params', {}).get('categories', [])


def get_transport(analysis):
    return analysis.get('input_params', {}).get('transport_mode', '')


def filter_by_criteria(current_analysis, candidates):
    # Extract what we're looking for
    target_cats = set(get_categories(current_analysis))
    target_transport = get_transport(current_analysis)
    target_dist = current_analysis.get('input_params', {}).get('distance_minutes', 0)
    target_user = current_analysis.get('user_id')
    
    filtered = candidates.copy()
    
    # Different user (privacy)
    filtered = filtered[filtered['user_id'] != target_user]
    
    # At least one matching category
    def has_matching_cat(row):
        cats = set(get_categories(row.to_dict()))
        return len(cats & target_cats) > 0
    
    filtered = filtered[filtered.apply(has_matching_cat, axis=1)]
    
    # Same transport mode
    def has_matching_transport(row):
        transport = row.to_dict().get('input_params', {}).get('transport_mode', '')
        return transport == target_transport
    
    filtered = filtered[filtered.apply(has_matching_transport, axis=1)]
    
    # Similar distance (within +/- 2 minutes)
    def has_similar_dist(row):
        params = row.to_dict().get('input_params', {})
        distance = params.get('distance_minutes')
        if distance is None:
            return False
        return target_dist - 2 <= distance <= target_dist + 2
    
    filtered = filtered[filtered.apply(has_similar_dist, axis=1)]
    
    return filtered


def get_h3_cells(h3_cell, ring):
    # Get all H3 cells within this radius
    return list(h3.grid_disk(h3_cell, ring))


def find_peers(current_analysis, df, current_h3_cell, min_users=5):
    # Try each expansion ring - start local, expand outward if needed
    for ring in [0, 1, 2, 3]:
        ring_cells = get_h3_cells(current_h3_cell, ring)
        analyses_in_ring = df[df['h3_cell'].isin(ring_cells)]
        
        peers = filter_by_criteria(current_analysis, analyses_in_ring)
        distinct_users = peers['user_id'].nunique()
        
        # Found enough unique users? We're good
        if distinct_users >= min_users:
            return peers, distinct_users
    
    # Never found 5+ users even after expanding to ring 3
    return pd.DataFrame(), 0


def calc_stats(current_score, peer_scores):
    scores = peer_scores.dropna().values
    if len(scores) == 0:
        return None, None, None, None
    
    median = float(pd.Series(scores).median())
    p25 = float(pd.Series(scores).quantile(0.25))
    p75 = float(pd.Series(scores).quantile(0.75))
    
    # Where does our score rank among peers?
    pct_rank = float(stats.percentileofscore(scores, current_score, kind='rank'))
    
    return median, p25, p75, pct_rank


def make_italian_summary(score, median, pct_rank, peer_count):
    # Friendly Italian text about how you're doing
    if score >= median:
        verb = "supera"
    else:
        verb = "sta sotto"
    
    # Position in peer group
    if pct_rank >= 75:
        position = "tra i migliori del panel"
    elif pct_rank >= 50:
        position = "nella fascia alta"
    elif pct_rank >= 25:
        position = "nella fascia media"
    else:
        position = "in fondo al panel"
    
    return f"Score {score} {verb} la mediana ({median:.0f}); {position} tra {peer_count} competitor."


def calculate_benchmark(analysis_id, df, full_data):
    # Find the analysis
    target = df[df['analysis_id'] == analysis_id]
    if len(target) == 0:
        return {
            "status": "ERROR_ANALYSIS_NOT_FOUND",
            "peers_count": 0
        }
    
    # Get full record (for input_params)
    current_record = None
    for rec in full_data:
        if rec.get('analysis_id') == analysis_id:
            current_record = rec
            break
    
    if current_record is None:
        return {
            "status": "ERROR_ANALYSIS_NOT_FOUND",
            "peers_count": 0
        }
    
    target_row = target.iloc[0]
    current_score = target_row['location_score']
    current_h3 = target_row['h3_cell']
    
    # Find peer group with expansion
    peers, distinct_users = find_peers(current_record, df, current_h3, min_users=5)
    
    # Not enough peers?
    if distinct_users < 5:
        return {
            "status": "INSUFFICIENT_PEERS",
            "peers_count": len(peers),
            "median_score": None,
            "percentile_25": None,
            "percentile_75": None,
            "percentile_rank": None,
            "summary_it": "Non abbastanza competitor per il benchmark."
        }
    
    # Calculate metrics
    median, p25, p75, pct_rank = calc_stats(current_score, peers['location_score'])
    summary = make_italian_summary(current_score, median, pct_rank, len(peers))
    
    return {
        "status": "SUCCESS",
        "peers_count": len(peers),
        "median_score": median,
        "percentile_25": p25,
        "percentile_75": p75,
        "percentile_rank": pct_rank,
        "summary_it": summary
    }


# Test it out
if __name__ == "__main__":
    start = time.time()
    
    print("=" * 70)
    print("BENCHMARKING POC - QUICK TEST")
    print("=" * 70)
    
    print("\n[1/4] Loading data...")
    try:
        with open('sample_analyses.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"✓ Loaded {len(data)} analyses")
    except Exception as e:
        print(f"✗ Error: {e}")
        exit()
    
    print("\n[2/4] Preparing data...")
    try:
        df = prepare_data(data)
        print(f"✓ Prepared {len(df)} complete analyses")
    except Exception as e:
        print(f"✗ Error: {e}")
        exit()
    
    test_id = "dcfd3ab1-0db7-4f92-a4ab-2b305037368f"
    print(f"\n[3/4] Benchmarking {test_id[:8]}...")
    try:
        result = calculate_benchmark(test_id, df, data)
        print("✓ Done")
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        exit()
    
    print("\n[4/4] Results:")
    print("-" * 70)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    
    elapsed = time.time() - start
    
    print("\n" + "=" * 70)
    print(f"Execution time: {elapsed*1000:.2f}ms")
    if elapsed < 0.5:
        print("Performance: PASS (target <500ms)")
    else:
        print("Performance: SLOW")
    print("=" * 70)
    
    # Save output
    with open("benchmark_result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"\nSaved to benchmark_result.json")
