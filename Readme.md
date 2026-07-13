# Helix AI RAG Self-Improvement Pipeline

A pipeline that consumes customer chat logs and raw SQL executions, filters out noise, runs embedding matches against existing RAG questions, identifies logic coverage gaps, and automatically clusters and generalizes high-volume user queries to promote them into new RAG entries.

---

## Folder & Component Structure

The project has been refactored into a modular, step-based directory structure inside `Src/`:

* **[config.py](file:///Users/akshay/Documents/forcesight/Rag%20/config.py)**: Central configuration file for paths, thresholds, and Ollama settings.
* **[main.py](file:///Users/akshay/Documents/forcesight/Rag%20/main.py)**: Orchestrator file to run the entire pipeline end-to-end with a single command.
* **[Src/utils.py](file:///Users/akshay/Documents/forcesight/Rag%20/Src/utils.py)**: Shared file reading/writing utility functions.
* **`Src/step01_clean/`**:
  * **[clean_filter.py](file:///Users/akshay/Documents/forcesight/Rag%20/Src/step01_clean/clean_filter.py)**: Preprocesses raw chat CSV logs, strips noise, formatting instructions, and generic tag triggers.
* **`Src/step02_embed/`**:
  * **[embed.py](file:///Users/akshay/Documents/forcesight/Rag%20/Src/step02_embed/embed.py)**: Batches and generates vector embeddings for candidate queries and RAG questions using `all-MiniLM-L6-v2`.
* **`Src/step03_compare/`**:
  * **[compare.py](file:///Users/akshay/Documents/forcesight/Rag%20/Src/step03_compare/compare.py)**: Paires user queries to their SQL output via consecutive message streak-pairing, computes embedding similarities, and routes results to covered queries, new candidates, or logic conflicts.
  * **[column_mappings.py](file:///Users/akshay/Documents/forcesight/Rag%20/Src/step03_compare/column_mappings.py)**: Decouples pipeline logic from production column names by mapping database columns to canonical metrics, dimensions, and time grains.
  * **[sql_signature.py](file:///Users/akshay/Documents/forcesight/Rag%20/Src/step03_compare/sql_signature.py)**: Decodes raw SQL strings into structural AST signatures (`aggregations`, `metrics`, and `dimensions`) using `sqlglot`.
* **`Src/step04_generalize/`**:
  * **[generalize.py](file:///Users/akshay/Documents/forcesight/Rag%20/Src/step04_generalize/generalize.py)**: Groups new candidate queries using DBSCAN semantic clustering, filters groups against a customer volume threshold, parameterizes SQL logic, runs safety gates, and generates approved RAG entries.

---

## Installation & Setup

Set up a virtual environment and install dependencies:

```bash
# Initialize Python 3.11 virtual environment
python3.11 -m venv .venv

# Activate virtual environment
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

---

## Running the Pipeline

To run the entire pipeline end-to-end, execute:

```bash
python main.py
```

To run individual steps separately:

```bash
# Step 1: Clean and filter raw chat logs
PYTHONPATH=.:Src python Src/step01_clean/clean_filter.py

# Step 2: Batch-encode candidates and existing RAG questions
PYTHONPATH=.:Src python Src/step02_embed/embed.py

# Step 3: Match logic signatures and classify
PYTHONPATH=.:Src python Src/step03_compare/compare.py

# Step 4: Cluster and generalize new templates
PYTHONPATH=.:Src python Src/step04_generalize/generalize.py
```

To import the raw text query files into the baseline RAG dataset JSON:

```bash
python Src/import_rag.py
```

---

## Disclaimers & Calibration Notes

* **RAG Dataset Configuration**: The baseline RAG templates are compiled from raw txt files in the `query/` folder into `Data/sample_rag_dataset.json` using `import_rag.py`.
* **Placeholder Thresholds**: The threshold configurations in `config.py` (like `SIMILARITY_THRESHOLD = 0.75` and `CUSTOMER_COUNT_THRESHOLD = 3`) are tuned to your production query volume and distributions.
