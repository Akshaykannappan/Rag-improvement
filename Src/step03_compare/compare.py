import csv
import json
import os
import pickle
import re
import sys
import urllib.request
from pathlib import Path
import numpy as np

# Add root folder to sys.path to resolve imports properly when running directly
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from config import (
    CANDIDATES_PATH,
    CLEANED_QUERIES_PATH,
    CONFLICTS_LOG,
    EXISTING_RAG_DATASET,
    EMBEDDINGS_PATH,
    RAW_CHAT_LOG,
    SIMILARITY_THRESHOLD,
    OLLAMA_MODEL,
)
from utils import write_jsonl
from Src.step03_compare.sql_signature import parse_sql_signature
from Src.step03_compare.column_mappings import TIME_GRAIN_KEYWORDS


def build_raw_chat_lookup(raw_path: Path) -> dict:
    """
    Parses the raw chat log CSV and pairs each user query with the subsequent assistant response.
    Returns a lookup dict: (user_message.strip(), user_created_at) -> { 'sql': ..., 'orgid': ... }
    """
    csv.field_size_limit(sys.maxsize)

    if not raw_path.exists():
        print(f"Warning: Raw chat log not found at {raw_path}")
        return {}

    print(f"Parsing raw chat log from {raw_path} to build query-to-response lookup...")
    with open(raw_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # Reverse rows to traverse chronologically (oldest first)
    rows.reverse()

    lookup = {}
    user_streak = []

    for row in rows:
        role = row.get("role")
        if role == "user":
            user_streak.append(row)
        elif role == "assistant" and user_streak:
            sql = row.get("?column?")
            asst_msg = row.get("message", "")

            # Extract orgid from assistant SQL query or message text
            orgid = None
            if sql and sql != "NULL":
                m = re.search(r"\b(orgid|org_id)\b\s*=\s*(\d+)", sql, re.IGNORECASE)
                if m:
                    orgid = int(m.group(2))
            if not orgid and asst_msg:
                m2 = re.search(
                    r"(?:organization|org)\s*(?:id)?\s*:\s*\**(\d+)",
                    asst_msg,
                    re.IGNORECASE,
                )
                if m2:
                    orgid = int(m2.group(1))

            meta = {
                "sql": sql if sql != "NULL" else None,
                "orgid": orgid,
                "assistant_message": asst_msg,
            }

            # Map the extracted metadata to every user message in this streak
            for u_row in user_streak:
                user_msg = u_row.get("message", "").strip()
                user_time = u_row.get("created_at")
                key = (user_msg, user_time)
                lookup[key] = meta

            user_streak = []

    print(f"Created lookup table with {len(lookup)} paired sessions.")
    return lookup


def cosine_similarity(v1, v2):
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return np.dot(v1, v2) / (norm1 * norm2)


def query_ollama_logic_check(candidate_text, candidate_sql, rag_text, rag_sql):
    """
    Sends a query to local Ollama Llama 3 model to check if candidate and RAG entries have the same logic.
    Returns (classification, explanation) or (None, error_str) if connection fails.
    """
    url = "http://localhost:11434/api/generate"
    prompt = f"""Compare the following two query items and determine if they represent the EXACT same business logic and analytical scope.

Item 1 (Candidate Query):
- Text: {candidate_text}
- SQL: {candidate_sql or "Not available"}

Item 2 (Existing RAG Query):
- Text: {rag_text}
- SQL: {rag_sql or "Not available"}

Answer only with:
"SAME" if they have the exact same logic and scope (e.g., same aggregations, grouping, metrics, and filters).
"DIFFERENT" if they differ in logic, scope, metrics, dimensions, or time grains (e.g., one is daily vs. weekly, or sku-wise vs. channel-wise).

Provide a one-line explanation first, followed by your final classification on the next line (either 'SAME' or 'DIFFERENT').
"""
    payload = {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False}

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5.0) as response:
            res = json.loads(response.read().decode("utf-8"))
            text = res.get("response", "").strip()
            lines = [l.strip() for l in text.split("\n") if l.strip()]

            classification = "SAME"
            for line in reversed(lines):
                if "SAME" in line.upper():
                    classification = "SAME"
                    break
                elif "DIFFERENT" in line.upper():
                    classification = "DIFFERENT"
                    break
            return classification, text
    except Exception as e:
        return None, str(e)


def heuristic_logic_check(candidate_text, rag_text, rag_sql=None):
    """
    Fallback deterministic heuristic comparison between two query texts.
    Returns (classification, explanation)
    """
    c_lower = candidate_text.lower()
    r_lower = rag_text.lower()

    # 1. Time grain check
    # SKIP this check if the RAG SQL already uses {start_date}/{end_date} placeholders.
    # Those placeholders mean the template handles ANY time period, so a user asking
    # "for last month" is NOT structurally different — it's just a date filter parameter.
    rag_has_date_params = rag_sql and (
        "{start_date}" in rag_sql or "{end_date}" in rag_sql
    )
    if not rag_has_date_params:
        time_words = [
            "day",
            "daily",
            "week",
            "weekly",
            "month",
            "monthly",
            "quarter",
            "quarterly",
            "year",
            "yearly",
        ]
        c_grains = {TIME_GRAIN_KEYWORDS[w] for w in time_words if w in c_lower}
        r_grains = {TIME_GRAIN_KEYWORDS[w] for w in time_words if w in r_lower}
        if c_grains != r_grains:
            return (
                "DIFFERENT",
                f"Time grain mismatch: candidate={c_grains} vs RAG={r_grains}",
            )

    # 2. Dimension checks
    dimensions = ["sku", "channel", "state", "brand", "parent"]
    for dim in dimensions:
        c_has = dim in c_lower
        r_has = dim in r_lower
        if c_has != r_has:
            return "DIFFERENT", f"Dimension mismatch on '{dim}'"

    # 3. Metric checks
    metrics = [
        "profit",
        "tacos",
        "revenue",
        "sales",
        "payment",
        "activity",
        "return",
        "churn",
    ]
    for met in metrics:
        c_has = met in c_lower
        r_has = met in r_lower
        if c_has != r_has:
            return "DIFFERENT", f"Metric mismatch on '{met}'"

    return "SAME", "Heuristics suggest identical logic and scope"


def compare_queries():
    # 1. Load the generated embeddings pickle file
    if not EMBEDDINGS_PATH.exists():
        print(f"Error: Embeddings file not found at {EMBEDDINGS_PATH}")
        print("Please run step02_embed.py first.")
        sys.exit(1)

    with open(EMBEDDINGS_PATH, "rb") as f:
        data = pickle.load(f)

    cleaned_queries = data.get("cleaned_queries", [])
    rag_dataset = data.get("rag_dataset", [])

    if not cleaned_queries or not rag_dataset:
        print("Error: Empty datasets in embeddings file.")
        sys.exit(1)

    # 2. Build mapping of user query -> raw assistant SQL + orgid
    raw_lookup = build_raw_chat_lookup(RAW_CHAT_LOG)

    new_candidates = []
    conflicts = []
    skipped_count = 0
    fallback_count = 0

    print(f"\nProcessing {len(cleaned_queries)} cleaned queries against RAG dataset...")

    for q in cleaned_queries:
        message = q["message"]
        created_at = q.get("created_at")
        cand_emb = q["embedding"]

        # Calculate similarity with all RAG embeddings
        similarities = []
        for r in rag_dataset:
            sim = cosine_similarity(cand_emb, r["embedding"])
            similarities.append((sim, r))

        # Find best matching RAG entry
        similarities.sort(key=lambda x: x[0], reverse=True)
        max_sim, best_match = similarities[0]

        # Lookup raw metadata
        lookup_key = (message.strip(), created_at)
        metadata = raw_lookup.get(lookup_key, {"sql": None, "orgid": None})
        raw_sql = metadata.get("sql")
        org_id = metadata.get("orgid")

        if max_sim < SIMILARITY_THRESHOLD:
            # Classification: No Match -> New Candidate
            new_candidates.append(
                {
                    "message": message,
                    "created_at": created_at,
                    "org_id": org_id,
                    "sql": raw_sql,
                    "max_similarity": float(max_sim),
                }
            )
        else:
            # Classification: Semantic Match -> Compare logic structure
            cand_sig = parse_sql_signature(raw_sql)
            rag_sig = parse_sql_signature(best_match.get("sql_template"))

            if cand_sig is not None and rag_sig is not None:
                # Direct structural signature comparison
                if cand_sig == rag_sig:
                    # Same logic -> Skip (already covered)
                    skipped_count += 1
                else:
                    # Different logic -> Conflict
                    conflicts.append(
                        {
                            "message": message,
                            "created_at": created_at,
                            "org_id": org_id,
                            "candidate_sql": raw_sql,
                            "candidate_signature": cand_sig,
                            "matched_rag_id": best_match["id"],
                            "matched_rag_question": best_match["question"],
                            "matched_rag_sql": best_match["sql_template"],
                            "matched_rag_signature": rag_sig,
                            "similarity": float(max_sim),
                            "conflict_reason": "Structural SQL signature mismatch",
                        }
                    )
            else:
                # Ambiguous Case: Fallback to LLM check or text heuristics
                fallback_count += 1
                classification, explanation = compare_logic_with_llm_or_heuristics(
                    message, raw_sql, best_match["question"], best_match["sql_template"]
                )

                if classification == "SAME":
                    # Same logic -> Skip
                    skipped_count += 1
                else:
                    conflicts.append(
                        {
                            "message": message,
                            "created_at": created_at,
                            "org_id": org_id,
                            "candidate_sql": raw_sql,
                            "candidate_signature": cand_sig,
                            "matched_rag_id": best_match["id"],
                            "matched_rag_question": best_match["question"],
                            "matched_rag_sql": best_match["sql_template"],
                            "matched_rag_signature": rag_sig,
                            "similarity": float(max_sim),
                            "conflict_reason": f"Fallback check resulted in DIFFERENT: {explanation}",
                        }
                    )

    # 3. Write outputs to flat files
    CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFLICTS_LOG.parent.mkdir(parents=True, exist_ok=True)

    write_jsonl(CANDIDATES_PATH, new_candidates)
    write_jsonl(CONFLICTS_LOG, conflicts)

    print("\n" + "=" * 50)
    print("COMPARISON PIPELINE COMPLETED")
    print("=" * 50)
    print(f"Total Queries Evaluated:    {len(cleaned_queries)}")
    print(f"New Candidates Found:       {len(new_candidates)} (➔ {CANDIDATES_PATH.name})")
    print(f"Logic Conflicts/Anomalies:  {len(conflicts)} (➔ {CONFLICTS_LOG.name})")
    print(f"Queries Already Covered:    {skipped_count} (Skipped)")
    print(f"Fallback Checks Run:        {fallback_count}")
    print("=" * 50)


def compare_logic_with_llm_or_heuristics(candidate_text, candidate_sql, rag_text, rag_sql):
    # Try Ollama first
    classification, explanation = query_ollama_logic_check(
        candidate_text, candidate_sql, rag_text, rag_sql
    )
    if classification is not None:
        return classification, explanation

    # Fallback to local text heuristics
    classification, explanation = heuristic_logic_check(candidate_text, rag_text, rag_sql)
    return classification, explanation


if __name__ == "__main__":
    compare_queries()
