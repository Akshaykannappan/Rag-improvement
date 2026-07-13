import re
import sys
from pathlib import Path
import sqlglot
import sqlglot.expressions as exp

# Add root folder to sys.path to resolve imports properly when running directly
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from Src.step03_compare.column_mappings import COLUMN_TO_METRIC, DIMENSION_KEYWORDS, TIME_GRAIN_KEYWORDS


def parse_sql_signature(sql_str):
    """
    Parses a raw SQL query string and extracts a canonical signature:
    - aggregations: list of functions used (SUM, AVG, COUNT, etc.)
    - metrics: list of business metrics (profit, revenue, ad_spend, etc.)
    - dimensions: channel, sku, state, etc. (sorted list)
    - time_grain: daily, monthly, quarterly, yearly
    """
    if not sql_str or sql_str == "NULL":
        return None

    # Unescape newlines and backslashed double quotes from database log format
    sql_str = sql_str.replace('\\n', '\n')
    sql_str = sql_str.replace('\\"', '"')
    
    # Strip outer single/double quotes if the whole query is wrapped in them
    if (sql_str.startswith('"') and sql_str.endswith('"')) or (sql_str.startswith("'") and sql_str.endswith("'")):
        sql_str = sql_str[1:-1]

    try:
        # Parse using sqlglot (Postgres parser is robust)
        parsed = sqlglot.parse_one(sql_str, read="postgres")
    except Exception as e:
        # Fallback to default SQL parser if Postgres throws a parsing error
        try:
            parsed = sqlglot.parse_one(sql_str)
        except Exception as e2:
            print(f"sqlglot parsing failed: {e2}")
            return None

    # Extract all columns and aggregation functions in SELECT
    select_columns = []
    aggregations = set()
    
    # Traverse all SELECT expressions in the query tree (handles subqueries, CTEs, and Unions)
    for select_node in parsed.find_all(exp.Select):
        for select_expr in select_node.expressions:
            for col in select_expr.find_all(exp.Column):
                select_columns.append(col.name.lower())
            for func in select_expr.find_all((exp.Sum, exp.Avg, exp.Count, exp.Max, exp.Min)):
                aggregations.add(func.key.upper())

    # Extract all columns in GROUP BY
    group_columns = []
    group_clause = parsed.args.get("group")
    if group_clause:
        for col in group_clause.find_all(exp.Column):
            group_columns.append(col.name.lower())

    # Extract all columns in WHERE
    where_columns = []
    where_clause = parsed.args.get("where")
    if where_clause:
        for col in where_clause.find_all(exp.Column):
            where_columns.append(col.name.lower())

    # Map SELECT columns to canonical metrics (exact match or substring match fallback)
    metrics = set()
    for col in select_columns:
        if col in COLUMN_TO_METRIC:
            metrics.add(COLUMN_TO_METRIC[col])
        else:
            for m_col, m_name in COLUMN_TO_METRIC.items():
                if m_col in col:
                    metrics.add(m_name)
                    break

    # Map select + group + where columns to dimensions (exact or substring match fallback)
    dimensions = set()
    all_referenced_cols = set(select_columns + group_columns + where_columns)
    for col in all_referenced_cols:
        if col in DIMENSION_KEYWORDS:
            dimensions.add(DIMENSION_KEYWORDS[col])
        else:
            for d_col, d_name in DIMENSION_KEYWORDS.items():
                if d_col in col:
                    dimensions.add(d_name)
                    break

    # Detect time grain from raw SQL text
    time_grain = None
    sql_lower = sql_str.lower()
    for keyword, grain in TIME_GRAIN_KEYWORDS.items():
        if re.search(r'\b' + re.escape(keyword) + r'\b', sql_lower):
            time_grain = grain
            break

    if not metrics:
        return None

    return {
        "aggregations": sorted(list(aggregations)),
        "metrics": sorted(list(metrics)),
        "dimensions": sorted(list(dimensions)),
    }


if __name__ == "__main__":
    # Test queries standalone
    test_queries = [
        "SELECT SUM(profit) FROM orders WHERE org_id = 817 AND date BETWEEN '2026-06-01' AND '2026-07-01'",
        "SELECT channel, SUM(cost_of_doing_business) AS codb FROM channel_costs WHERE org_id = 10 GROUP BY channel",
        "SELECT channel, SUM(profitrevenue) AS revenue, SUM(ABS(profitfees)) AS commission FROM orders WHERE orgid = 10 AND channel = 'Myntra' GROUP BY channel",
        "SELECT orderdate, SUM(grossqty) AS total_gross_units, SUM(netqty) AS total_net_units FROM fs_skuwise_ordertable WHERE orgid = 1362 GROUP BY orderdate",
        'SELECT sku, SUM(storagefees) as "Storage Fees" FROM orders WHERE orgid = 10 AND orderdate >= \'2026-06-01\' GROUP BY sku',
    ]

    print("=" * 60)
    print("STANDALONE SQL SIGNATURE PARSER TEST")
    print("=" * 60)
    for i, q in enumerate(test_queries):
        print(f"Query {i+1}: {q}")
        sig = parse_sql_signature(q)
        print(f"Signature: {sig}")
