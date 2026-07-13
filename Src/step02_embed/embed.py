import os
import sys
import pickle
from pathlib import Path
from sentence_transformers import SentenceTransformer

# Add root folder to sys.path to resolve imports properly when running directly or as a module
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from config import CLEANED_QUERIES_PATH, EXISTING_RAG_DATASET, EMBEDDING_MODEL, EMBEDDINGS_PATH
from utils import read_jsonl, load_json


def generate_embeddings():
    # 1. Load cleaned customer queries
    if not CLEANED_QUERIES_PATH.exists():
        print(f"Error: Cleaned queries file not found at {CLEANED_QUERIES_PATH}")
        print("Please run step01_clean_filter.py first.")
        sys.exit(1)

    print(f"Loading cleaned queries from {CLEANED_QUERIES_PATH}...")
    cleaned_queries = read_jsonl(CLEANED_QUERIES_PATH)
    print(f"Loaded {len(cleaned_queries)} cleaned queries.")

    # 2. Load existing RAG dataset
    if not EXISTING_RAG_DATASET.exists():
        print(f"Error: Existing RAG dataset file not found at {EXISTING_RAG_DATASET}")
        sys.exit(1)

    print(f"Loading existing RAG dataset from {EXISTING_RAG_DATASET}...")
    rag_dataset = load_json(EXISTING_RAG_DATASET)
    print(f"Loaded {len(rag_dataset)} existing RAG questions.")

    # 3. Load embedding model
    print(f"Loading embedding model: {EMBEDDING_MODEL}...")
    model = SentenceTransformer(EMBEDDING_MODEL)

    # 4. Generate embeddings for cleaned queries
    cleaned_messages = [q["message"] for q in cleaned_queries]
    cleaned_embeddings = []
    if cleaned_messages:
        print(f"Generating embeddings for {len(cleaned_messages)} cleaned queries...")
        cleaned_embeddings = model.encode(
            cleaned_messages,
            convert_to_numpy=True,
            show_progress_bar=True
        )

    # 5. Generate embeddings for RAG dataset
    rag_questions = [r["question"] for r in rag_dataset]
    rag_embeddings = []
    if rag_questions:
        print(f"Generating embeddings for {len(rag_questions)} RAG questions...")
        rag_embeddings = model.encode(
            rag_questions,
            convert_to_numpy=True,
            show_progress_bar=True
        )

    # 6. Structure output data
    print("Structuring and mapping embeddings to records...")
    embedded_cleaned_queries = []
    for q, emb in zip(cleaned_queries, cleaned_embeddings):
        embedded_cleaned_queries.append({
            "message": q["message"],
            "created_at": q.get("created_at"),
            "embedding": emb
        })

    embedded_rag_dataset = []
    for r, emb in zip(rag_dataset, rag_embeddings):
        embedded_rag_dataset.append({
            "id": r.get("id"),
            "question": r.get("question"),
            "sql_template": r.get("sql_template"),
            "category": r.get("category"),
            "embedding": emb
        })

    output_data = {
        
        "cleaned_queries": embedded_cleaned_queries,
        "rag_dataset": embedded_rag_dataset
    }

    # Ensure output directory exists and save using pickle
    print(f"Saving embeddings to {EMBEDDINGS_PATH}...")
    EMBEDDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(EMBEDDINGS_PATH, "wb") as f:
        pickle.dump(output_data, f, protocol=pickle.HIGHEST_PROTOCOL)

    print("Embeddings generated and saved successfully!")


if __name__ == "__main__":
    generate_embeddings()
