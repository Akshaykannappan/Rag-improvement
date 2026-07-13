import sys
from pathlib import Path

# Insert root and Src folder into sys.path to resolve all pipeline imports cleanly
root_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(root_dir))
sys.path.insert(0, str(root_dir / "Src"))

from Src.step01_clean.clean_filter import clean_and_filter
from Src.step02_embed.embed import generate_embeddings
from Src.step03_compare.compare import compare_queries
from Src.step04_generalize.generalize import generalize_candidates


def main():
    print("=" * 60)
    print("RUNNING HELIX AI RAG SELF-IMPROVEMENT PIPELINE")
    print("=" * 60)

    print("\n[STEP 1] Running Clean & Filter...")
    clean_and_filter()

    print("\n[STEP 2] Generating Embeddings...")
    generate_embeddings()

    print("\n[STEP 3] Running Matcher & Logic Conflict Checker...")
    compare_queries()

    print("\n[STEP 4] Running Clustering & LLM Generalization...")
    generalize_candidates()

    print("\n" + "=" * 60)
    print("RAG SELF-IMPROVEMENT PIPELINE COMPLETED SUCCESSFULLY!")
    print("=" * 60)


if __name__ == "__main__":
    main()
