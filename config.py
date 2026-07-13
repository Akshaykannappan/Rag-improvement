import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# --- Paths ---
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "Data"
LOGS_DIR = BASE_DIR / "logs"

RAW_CHAT_LOG = DATA_DIR / "healix_data_sample"
EXISTING_RAG_DATASET = DATA_DIR / "sample_rag_dataset.json"

CLEANED_QUERIES_PATH = BASE_DIR / "Src" / "step01_clean" / "cleaned_queries.jsonl"
EMBEDDINGS_PATH = BASE_DIR / "Src" / "step02_embed" / "embeddings.pkl"
CANDIDATES_PATH = BASE_DIR / "Src" / "step03_compare" / "new_candidates.jsonl"
CONFLICTS_LOG = BASE_DIR / "Src" / "step03_compare" / "conflicts.jsonl"
FINAL_OUTPUT_PATH = BASE_DIR / "Src" / "step04_generalize" / "approved_rag_entries.jsonl"

# --- Cleaning step ---
MIN_QUERY_LENGTH = 10        # chars — below this, treat as fragment/noise

# --- Embedding step ---
EMBEDDING_MODEL = "all-MiniLM-L6-v2"   # sentence-transformers local model

# --- Comparison step ---
SIMILARITY_THRESHOLD = 0.85  # cosine similarity above this = "match found"


# --- Promotion step ---
CUSTOMER_COUNT_THRESHOLD = 2  # min distinct orgs asking before promoting to RAG
CLUSTERING_EPS = 0.20         # DBSCAN epsilon representing 1 - SIMILARITY_THRESHOLD (0.75)

# --- Ollama (if used for generalization/classification) ---
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:e2b")