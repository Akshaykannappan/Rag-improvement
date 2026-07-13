import re
import json
from pathlib import Path

# --- Paths ---
BASE_DIR = Path(__file__).resolve().parent.parent
QUERY_DIR = BASE_DIR / "query"
OUTPUT_PATH = BASE_DIR / "Data" / "sample_rag_dataset.json"


def parameterize_imported_sql(sql: str) -> str:
    # 1. Clean whitespace
    sql = sql.strip()

    # 2. Replace orgid variables
    sql = re.sub(r"\$orgid\$", "{org_id}", sql, flags=re.IGNORECASE)
    sql = re.sub(r":org_id", "{org_id}", sql, flags=re.IGNORECASE)
    sql = re.sub(r":orgid", "{org_id}", sql, flags=re.IGNORECASE)

    # 3. Replace common named date parameters
    sql = re.sub(r":start_date", "{start_date}", sql, flags=re.IGNORECASE)
    sql = re.sub(r":startDate", "{start_date}", sql, flags=re.IGNORECASE)
    sql = re.sub(r":end_date", "{end_date}", sql, flags=re.IGNORECASE)
    sql = re.sub(r":endDate", "{end_date}", sql, flags=re.IGNORECASE)

    # 4. Find ISO date literals (quoted, e.g., '2025-12-13T18:30:00Z' or '2025-12-13')
    date_pattern = re.compile(
        r"['\"](\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)['\"]"
    )
    dates = date_pattern.findall(sql)
    if dates:
        unique_dates = []
        for d in dates:
            if d not in unique_dates:
                unique_dates.append(d)

        unique_dates.sort()

        date_map = {}
        if len(unique_dates) == 4:
            date_map[unique_dates[0]] = "{prev_start_date}"
            date_map[unique_dates[1]] = "{prev_end_date}"
            date_map[unique_dates[2]] = "{start_date}"
            date_map[unique_dates[3]] = "{end_date}"
        elif len(unique_dates) == 2:
            date_map[unique_dates[0]] = "{start_date}"
            date_map[unique_dates[1]] = "{end_date}"
        elif len(unique_dates) == 1:
            date_map[unique_dates[0]] = "{start_date}"
        else:
            for idx, d in enumerate(unique_dates):
                date_map[d] = f"{{date_{idx+1}}}"

        for d_val, param in date_map.items():
            sql = sql.replace(f"'{d_val}'", param)
            sql = sql.replace(f'"{d_val}"', param)

    return sql


def guess_category(text: str) -> str:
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
    return "general"


def import_rag_data():
    if not QUERY_DIR.exists():
        print(f"Error: query folder not found at {QUERY_DIR}")
        return

    records = []
    txt_files = list(QUERY_DIR.glob("*.txt"))
    print(f"Found {len(txt_files)} text files in {QUERY_DIR}...")

    # Sort files naturally by name
    def natural_keys(path):
        text = path.stem
        return [
            int(c) if c.isdigit() else c.lower() for c in re.split(r"(\d+)", text)
        ]

    txt_files.sort(key=natural_keys)

    for idx, path in enumerate(txt_files):
        try:
            content = path.read_text(encoding="utf-8")
        except Exception as e:
            print(f"Failed to read {path.name}: {e}")
            continue

        # Parse question: and sql_query: fields
        question_match = re.search(
            r"^question:\s*(.*)$", content, re.IGNORECASE | re.MULTILINE
        )
        sql_match = re.search(
            r"sql_query:\s*([\s\S]*)$", content, re.IGNORECASE
        )

        if not question_match or not sql_match:
            print(f"Warning: Skipping file {path.name} (missing fields)")
            continue

        question = question_match.group(1).strip()
        sql_raw = sql_match.group(1).strip()

        # Parameterize SQL query
        sql_template = parameterize_imported_sql(sql_raw)

        # Build entry
        entry = {
            "id": f"q{idx+1:03d}",
            "question": question,
            "sql_template": sql_template,
            "category": guess_category(question),
        }
        records.append(entry)

    # Ensure output directory exists
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=4, ensure_ascii=False)

    print(
        f"Consolidated RAG dataset created successfully at {OUTPUT_PATH}!"
    )
    print(f"Total entries loaded: {len(records)}")


if __name__ == "__main__":
    import_rag_data()
