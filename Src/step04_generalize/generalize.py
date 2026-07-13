import json
import os
import re
import sys
import sqlglot
import urllib.request
from collections import defaultdict
from pathlib import Path
from sklearn.cluster import DBSCAN
from sentence_transformers import SentenceTransformer

# Add root folder to sys.path to resolve imports properly when running directly
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from config import (
    CANDIDATES_PATH,
    CUSTOMER_COUNT_THRESHOLD,
    EMBEDDING_MODEL,
    FINAL_OUTPUT_PATH,
    OLLAMA_MODEL,
    CLUSTERING_EPS,
)
from utils import read_jsonl, write_jsonl
from Src.step03_compare.sql_signature import parse_sql_signature


def parameterize_sql_regex(sql: str) -> str:
    """
    Fallback regex-based parameterizer that replaces specific orgids and dates with template brackets.
    """
    if not sql:
        return ""

    # Clean SQL string formatting, preserve newlines if needed, or join spaces
    s = sql.replace('\\n', '\n')
    s = s.replace('\\"', '"') # Keep double quotes to preserve quoted identifiers like "Net Qty"!

    # Replace orgid assignment (e.g. orgid = 817 or org_id = 817) with {org_id}
    s = re.sub(
        r"\b(orgid|org_id)\s*=\s*\d+", "org_id = {org_id}", s, flags=re.IGNORECASE
    )

    # Find all date literals like '2026-06-01'
    date_matches = re.findall(r"'\d{4}-\d{2}-\d{2}'", s)
    if date_matches:
        # Clean quotes to sort them chronologically
        unique_dates = sorted(list(set(d.replace("'", "") for d in date_matches)))
        
        date_map = {}
        if len(unique_dates) == 4:
            date_map[unique_dates[0]] = "{prev_start_date}"
            date_map[unique_dates[1]] = "{prev_end_date}"
            date_map[unique_dates[2]] = "{start_date}"
            date_map[unique_dates[3]] = "{end_date}"
        elif len(unique_dates) == 3:
            date_map[unique_dates[0]] = "{prev_start_date}"
            date_map[unique_dates[1]] = "{start_date}"
            date_map[unique_dates[2]] = "{end_date}"
        elif len(unique_dates) == 2:
            date_map[unique_dates[0]] = "{start_date}"
            date_map[unique_dates[1]] = "{end_date}"
        elif len(unique_dates) == 1:
            date_map[unique_dates[0]] = "{start_date}"
        else:
            # Fallback for other counts: number them chronologically
            for idx, d in enumerate(unique_dates):
                date_map[d] = f"{{date_{idx+1}}}"
        
        # Substitute each date literal (with quotes) in the SQL text
        for d_val, param in date_map.items():
            # Replace both double-escaped or standard single quoted representations
            s = s.replace(f"'{d_val}'", param)
            s = s.replace(f"\\'{d_val}\\'", param)

    return s


def has_nested_aggregate(sql_str: str) -> bool:
    """Check if the SQL contains nested aggregate functions like SUM(SUM(...))."""
    if not sql_str:
        return False
    try:
        parsed = sqlglot.parse_one(sql_str)
    except Exception:
        try:
            parsed = sqlglot.parse_one(sql_str, read="postgres")
        except Exception:
            return False

    agg_types = (sqlglot.exp.Sum, sqlglot.exp.Avg, sqlglot.exp.Count, sqlglot.exp.Max, sqlglot.exp.Min)
    for agg in parsed.find_all(agg_types):
        for arg in agg.args.values():
            if isinstance(arg, sqlglot.expressions.Expression):
                if any(arg.find_all(agg_types)):
                    return True
    return False


def guess_category(text: str) -> str:
    """
    Helper to guess a query's category based on keyword matches.
    """
    text_lower = text.lower()
    if "profit" in text_lower or "codb" in text_lower:
        return "profitability"
    elif "tacos" in text_lower or "ad" in text_lower or "spend" in text_lower:
        return "marketing"
    elif "sales" in text_lower or "revenue" in text_lower or "order" in text_lower:
        return "sales"
    elif "payment" in text_lower:
        return "payment"
    elif "activity" in text_lower or "notification" in text_lower:
        return "activity"
    elif "return" in text_lower:
        return "return"
    elif "churn" in text_lower or "customer" in text_lower:
        return "customer"
    return "general"


def query_ollama_generalization(queries: list[str], sqls: list[str]) -> dict:
    """
    Uses Ollama (Llama 3) to generate a clean, generalized question, parameterized SQL, and category.
    """
    url = "http://localhost:11434/api/generate"
    queries_str = "\n".join(f"- {q}" for q in queries[:5])
    sqls_str = "\n".join(f"- {s}" for s in sqls[:2] if s)

    prompt = f"""You are an expert AI database architect. You are given a cluster of similar customer natural language questions and the raw SQL queries executed for them.

Customer questions in this cluster:
{queries_str}

Executed SQL statements:
{sqls_str}

Your task is to:
1. Generate a single clean, generalized natural language question representing this cluster (e.g. "show SKU-wise profit").
2. Generate a single parameterized SQL template representing the query logic.
   - Replace specific organization IDs with the parameter `{{org_id}}`.
   - Replace specific date filters with parameters `{{start_date}}` and `{{end_date}}` (or `{{prev_start_date}}` / `{{prev_end_date}}` for comparison periods).
   - DO NOT nest aggregate functions (e.g. do NOT wrap SUM() inside another SUM()). If the original query adds two aggregates (e.g. SUM(a) + LEAST(SUM(b), 0)), preserve them as siblings, not nested.
   - RETAIN all original NULL-handling and COALESCE wrappers.
   - RETAIN all original boolean operators (AND/OR). Do not alter the search criteria.
3. Assign a suitable category (e.g., profitability, sales, customer, marketing).

Return your response ONLY in JSON format with keys:
"question": "<generalized_question>",
"sql_template": "<parameterized_sql>",
"category": "<category>"
"""
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"num_predict": 2048},
    }

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120.0) as response:
            res = json.loads(response.read().decode("utf-8"))
            text = res.get("response", "").strip()

            try:
                obj = json.loads(text)
                if isinstance(obj, dict) and all(k in obj for k in ("question", "sql_template", "category")):
                    return obj
            except Exception:
                # Fallback to regex block extraction if nested wrapper text is returned
                m = re.search(r"\{.*\}", text, re.DOTALL)
                if m:
                    obj = json.loads(m.group(0))
                    if isinstance(obj, dict) and all(k in obj for k in ("question", "sql_template", "category")):
                        return obj
    except Exception as e:
        print(f"  [OLLAMA ERROR] Model call failed: {e}")
        import traceback
        traceback.print_exc()
    return None


def generalize_candidates():
    # Reset flagged file from previous run
    flagged_path = FINAL_OUTPUT_PATH.parent / "flagged_for_manual_review.jsonl"
    if flagged_path.exists():
        flagged_path.unlink()

    # 1. Load candidates from new_candidates.jsonl
    if not CANDIDATES_PATH.exists():
        print(f"Error: Candidate queries file not found at {CANDIDATES_PATH}")
        print("Please run step03_compare.py first.")
        sys.exit(1)

    print(f"Loading candidate queries from {CANDIDATES_PATH}...")
    candidates = read_jsonl(CANDIDATES_PATH)
    if not candidates:
        print("No new candidates to generalize. Exiting.")
        sys.exit(0)

    print(f"Loaded {len(candidates)} candidates.")

    # 2. Re-embed query texts for clustering
    print(f"Loading embedding model: {EMBEDDING_MODEL}...")
    model = SentenceTransformer(EMBEDDING_MODEL)

    messages = [c["message"] for c in candidates]
    print(f"Generating embeddings for {len(messages)} candidates...")
    embeddings = model.encode(messages, convert_to_numpy=True, show_progress_bar=True)

    # 3. Cluster using DBSCAN (cosine distance)
    # eps=0.25 corresponds to 1 - 0.75 (similarity threshold of 0.75)
    print("Clustering candidates using DBSCAN...")
    dbscan = DBSCAN(eps=CLUSTERING_EPS, min_samples=1, metric="cosine")
    labels = dbscan.fit_predict(embeddings)

    clusters = defaultdict(list)
    for label, cand in zip(labels, candidates):
        clusters[label].append(cand)

    print(f"Identified {len(clusters)} clusters.")

    # 4. Filter by Distinct Org threshold and generalize
    promoted_entries = []
    skipped_clusters_count = 0
    promoted_idx = 1

    for label, cluster_cands in clusters.items():
        # Get unique org_ids in this cluster
        org_ids = [c.get("org_id") for c in cluster_cands if c.get("org_id") is not None]
        unique_orgs = set(org_ids)

        if len(unique_orgs) < CUSTOMER_COUNT_THRESHOLD:
            # Volume threshold not met -> Ignore/Keep monitoring
            skipped_clusters_count += 1
            continue

        print(
            f"\nPromoting Cluster {label}: size={len(cluster_cands)}, distinct orgs={len(unique_orgs)} (Threshold: {CUSTOMER_COUNT_THRESHOLD})"
        )

        cluster_queries = [c["message"] for c in cluster_cands]
        cluster_sqls = [c["sql"] for c in cluster_cands if c.get("sql")]

        # Guard against empty SQL templates in the cluster
        if not cluster_sqls:
            print(f"  Warning: Skipping Cluster {label} because it contains no executed SQL statements (needed for RAG template).")
            skipped_clusters_count += 1
            continue

        # Try to generalize via local LLM
        entry = query_ollama_generalization(cluster_queries, cluster_sqls)

        if not entry:
            # Heuristic Fallback
            # Shortest message is usually the cleanest generalized question
            gen_question = min(cluster_queries, key=len)
            # Find the first available SQL statement and parameterize it
            raw_sql = cluster_sqls[0] if cluster_sqls else ""
            gen_sql = parameterize_sql_regex(raw_sql)
            gen_category = guess_category(gen_question)
            entry = {
                "question": gen_question,
                "sql_template": gen_sql,
                "category": gen_category,
            }
            print(f"➔ Generalized using heuristics fallback.")
        else:
            print(f"➔ Generalized using local LLM.")

        # Safety gate: verify metrics overlap with question keywords
        val_sig = parse_sql_signature(entry["sql_template"])
        valid_promotion = False
        reason = ""
        
        if not val_sig or not val_sig.get("metrics"):
            if not entry["sql_template"]:
                reason = "Empty SQL template"
            else:
                # If sql glot couldn't parse metrics, let it pass for PoC (failsafe)
                valid_promotion = True
        else:
            q_words = set(re.findall(r"\b\w+\b", entry["question"].lower()))
            
            # Map canonical metrics to natural synonyms
            metric_synonyms = {
                "revenue": {"revenue", "sales", "sale", "turnover", "net_sales", "gross_sales"},
                "units": {"units", "quantity", "qty", "order", "orders", "shipped"},
                "ad_spend": {"ad", "ads", "spend", "advertising", "tacos"},
                "profit": {"profit", "loss", "earnings", "margin"},
                "codb": {"codb", "cost", "expense", "fees", "discount", "discounts", "charge", "charges"},
                "amount": {"amount", "settlement", "settled"}
            }
            
            matched_metrics = []
            for metric in val_sig["metrics"]:
                syns = {metric}
                if metric in metric_synonyms:
                    syns.update(metric_synonyms[metric])
                for part in metric.split("_"):
                    syns.add(part)
                
                if syns.intersection(q_words):
                    matched_metrics.append(metric)
                    
            if matched_metrics:
                valid_promotion = True
            else:
                reason = f"No overlap between question and SQL metrics: SQL has {val_sig['metrics']}, but question does not mention them."

        if valid_promotion:
            # Second safety gate: logic-preservation check against reference SQL
            raw_sql = cluster_sqls[0] if cluster_sqls else ""
            if raw_sql:
                clean_raw_sql = raw_sql.replace('\\n', '\n').replace('\\"', '"').strip()
                if (clean_raw_sql.startswith('"') and clean_raw_sql.endswith('"')) or (clean_raw_sql.startswith("'") and clean_raw_sql.endswith("'")):
                    clean_raw_sql = clean_raw_sql[1:-1]
                
                # Check 1: COALESCE count check
                ref_coalesce = clean_raw_sql.lower().count("coalesce")
                gen_coalesce = entry["sql_template"].lower().count("coalesce")
                if ref_coalesce > gen_coalesce:
                    valid_promotion = False
                    reason = f"NULL-handling (COALESCE) was removed (ref SQL had {ref_coalesce} vs gen template: {gen_coalesce})"
                
                # Check 2: Boolean operator counts
                if valid_promotion:
                    and_pattern = re.compile(r"\band\b", re.IGNORECASE)
                    or_pattern = re.compile(r"\bor\b", re.IGNORECASE)
                    ref_ands = len(and_pattern.findall(clean_raw_sql))
                    gen_ands = len(and_pattern.findall(entry["sql_template"]))
                    ref_ors = len(or_pattern.findall(clean_raw_sql))
                    gen_ors = len(or_pattern.findall(entry["sql_template"]))
                    
                    if ref_ands != gen_ands or ref_ors != gen_ors:
                        valid_promotion = False
                        reason = f"Boolean operator changed (AND count: ref={ref_ands}/gen={gen_ands}, OR count: ref={ref_ors}/gen={gen_ors})"
                
                # Check 3: Nested aggregate function check
                if valid_promotion:
                    if has_nested_aggregate(entry["sql_template"]):
                        valid_promotion = False
                        reason = "Invalid nested aggregate function call (e.g. SUM inside SUM)"

        if valid_promotion:
            # Assign unique ID
            entry["id"] = f"gen_{promoted_idx:03d}"
            promoted_entries.append(entry)
            promoted_idx += 1
            print(f"  ID:           {entry['id']}")
            print(f"  Question:     {entry['question']}")
            print(f"  SQL Template: {entry['sql_template']}")
            print(f"  Category:     {entry['category']}")
        else:
            print(f"  [WARNING] Safety gate rejected cluster {label}: {reason}")
            flagged_entry = {
                "cluster_id": int(label),
                "question": entry["question"],
                "sql_template": entry["sql_template"],
                "category": entry["category"],
                "reason": reason
            }
            with open(flagged_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(flagged_entry, ensure_ascii=False) + "\n")

    # 5. Write final approved RAG entries
    if promoted_entries:
        FINAL_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        write_jsonl(FINAL_OUTPUT_PATH, promoted_entries)
        print("\n" + "=" * 50)
        print("GENERALIZATION STEP COMPLETED")
        print("=" * 50)
        print(f"Total Clusters Evaluated:   {len(clusters)}")
        print(f"Clusters Skipped (Low Vol): {skipped_clusters_count}")
        print(
            f"Promoted RAG Entries:       {len(promoted_entries)} (➔ {FINAL_OUTPUT_PATH.name})"
        )
        print("=" * 50)
    else:
        print("\nNo clusters met the customer volume threshold of 3. No entries written.")


if __name__ == "__main__":
    generalize_candidates()
