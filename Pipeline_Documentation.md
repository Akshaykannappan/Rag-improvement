# Helix AI RAG Self-Improvement Pipeline — Technical Documentation

This document provides a simple, file-by-file explanation of the RAG Self-Improvement Pipeline. It explains what each file does, the logic and algorithms used, and how the entire system functions.

---

## 1. System Architecture & Data Flow

The pipeline runs sequentially from **Step 1 to Step 4**. It processes raw historical customer conversations and produces clean, generalized questions and SQL templates ready to be added to the chatbot's RAG database.

```mermaid
flowchart TD
    subgraph Input Data
        A[Data/healix_data_sample]:::data
        B[Data/sample_rag_dataset.json]:::data
    end

    subgraph Step 1: Cleaning
        clean_py[Src/step01_clean/clean_filter.py]:::code
        clean_out[Src/step01_clean/cleaned_queries.jsonl]:::data
        A --> clean_py
        clean_py --> clean_out
    end

    subgraph Step 2: Embedding
        embed_py[Src/step02_embed/embed.py]:::code
        embed_out[Src/step02_embed/embeddings.pkl]:::data
        clean_out & B --> embed_py
        embed_py --> embed_out
    end

    subgraph Step 3: Comparing
        compare_py[Src/step03_compare/compare.py]:::code
        sig_py[Src/step03_compare/sql_signature.py]:::code
        map_py[Src/step03_compare/column_mappings.py]:::code
      
        cand_out[Src/step03_compare/new_candidates.jsonl]:::data
        conf_out[Src/step03_compare/conflicts.jsonl]:::data
      
        embed_out --> compare_py
        compare_py <--> sig_py & map_py
        compare_py --> cand_out
        compare_py --> conf_out
    end

    subgraph Step 4: Generalizing
        gen_py[Src/step04_generalize/generalize.py]:::code
        final_json[Src/step04_generalize/approved_rag_entries.json]:::data
        flag_json[Src/step04_generalize/flagged_for_manual_review.jsonl]:::data
      
        cand_out --> gen_py
        gen_py --> final_json
        gen_py --> flag_json
    end

    classDef data fill:#d4ebf2,stroke:#1a73e8,stroke-width:1.5px,color:#000;
    classDef code fill:#e8f0fe,stroke:#1a73e8,stroke-width:1.5px,color:#000;
```

---

## 2. Input Data (The Data Folder)

### [Data/healix_data_sample](<file:///Users/akshay/Documents/forcesight/Rag%20/Data/healix_data_sample>)

* **What is it?** A CSV file containing 1,000 logs of historical customer chats.
* **Columns**:
  * `message`: The user or assistant text.
  * `role`: Who sent the message (`user` or `assistant`).
  * `?column?`: The raw SQL query executed behind the scenes during that chat.
  * `created_at`: The timestamp.

### [Data/sample_rag_dataset.json](<file:///Users/akshay/Documents/forcesight/Rag%20/Data/sample_rag_dataset.json>)

* **What is it?** A JSON file containing our 116 existing RAG questions.
* **Fields**:
  * `id`: e.g. `q001`
  * `question`: e.g. *"What was my sale yesterday?"*
  * `sql_template`: Reusable SQL code with parameters like `{org_id}` and `{start_date}`.
  * `category`: e.g. `profitability`, `sales`.

---

## 3. Global Files (Root Folder)

### [config.py](<file:///Users/akshay/Documents/forcesight/Rag%20/config.py>)

* **Purpose**: The central control board. It defines all file paths and pipeline settings so we don't have to write them repeatedly.
* **Key Values**:
  * `MIN_QUERY_LENGTH = 10`: Ignores queries shorter than 10 characters.
  * `SIMILARITY_THRESHOLD = 0.75`: Questions must be at least 75% similar to match RAG.
  * `CUSTOMER_COUNT_THRESHOLD = 3`: A question must be asked by at least 3 unique organizations before it is promoted.

### [main.py](<file:///Users/akshay/Documents/forcesight/Rag%20/main.py>)

* **Purpose**: The orchestrator. Running `python main.py` triggers all 4 steps in order:
  1. `clean_and_filter()`
  2. `generate_embeddings()`
  3. `compare_queries()`
  4. `generalize_candidates()`

---

## 4. Shared Utilities & Import Tool

### [Src/utils.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/utils.py>)

* **Purpose**: Contains shared functions to read and write different file types (`CSV`, `JSON`, and `JSONL`) throughout the pipeline.

### [Src/import_rag.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/import_rag.py>)

* **Purpose**: A setup script. It imports raw `.txt` query files from a `query/` folder, removes hardcoded customer details, guesses categories, and saves them into the baseline `sample_rag_dataset.json`.

---

## 5. Step-by-Step Files & Functionality

### Step 1: Cleaning & Filtering (`Src/step01_clean/`)

#### [clean_filter.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/step01_clean/clean_filter.py>)

* **Purpose**: Filters out conversational noise (like *"hi"*, *"thanks"*, *"show table"*).
* **Core Functions**:
  * `is_noise()`: Evaluates words. It checks if the query contains e-commerce keywords (e.g. `profit`, `amazon`, `orders`, `return`). If the query is short and has no e-commerce keywords, it is dropped. It explicitly keeps messages starting with `@` (triggers for custom reports).
  * `is_formatting_request()`: Filters out requests asking only for simple layout edits.
* **Output**: Writes kept user messages to `cleaned_queries.jsonl`.

---

### Step 2: Vector Embeddings (`Src/step02_embed/`)

#### [embed.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/step02_embed/embed.py>)

* **Purpose**: Converts text questions into math vectors (embeddings) representing the "meaning" of the words.
* **Core Functionality**:
  * Loads a local pre-trained NLP model (`all-MiniLM-L6-v2`) via the `sentence-transformers` library.
  * Encodes the cleaned customer questions and existing RAG questions.
* **Output**: Saves the vectors to `embeddings.pkl` so Step 3 can load them quickly.

---

### Step 3: Comparison & Matching (`Src/step03_compare/`)

#### [compare.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/step03_compare/compare.py>)

* **Purpose**: Matches user queries to RAG templates. It calculates similarity and checks SQL logic.
* **Core Functions**:
  * `cosine_similarity()`: Mathematical calculation to find how close two question vectors are.
  * `compare_queries()`:
    * If similarity is **< 0.75** $\rightarrow$ writes to `new_candidates.jsonl` (New Question).
    * If similarity is **>= 0.75** $\rightarrow$ parses SQL signatures using `sql_signature.py`.
      * Signature Matches $\rightarrow$ Already Covered (ignored).
      * Signature Mismatch $\rightarrow$ writes to `conflicts.jsonl` (Logic Conflict).

#### [sql_signature.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/step03_compare/sql_signature.py>)

* **Purpose**: Parses SQL structures.
* **Core Functionality**:
  * Uses the python package `sqlglot` to parse the query structure. It extracts:
    * Aggregations (`SUM`, `AVG`, `COUNT`).
    * Column metrics (`profit`, `revenue`).
    * Grouping/Filtering columns (`channel`, `sku`, `state`).

#### [column_mappings.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/step03_compare/column_mappings.py>)

* **Purpose**: Decouples column names from logic. Maps column names like `wt_profit_withads...` or `we_grossqty` to canonical business metrics (`profit`, `units`) so they can be compared consistently.

---

### Step 4: Clustering & Generalization (`Src/step04_generalize/`)

#### [generalize.py](<file:///Users/akshay/Documents/forcesight/Rag%20/Src/step04_generalize/generalize.py>)

* **Purpose**: Takes new candidates, clusters similar ones, and promotes them to the RAG database.
* **Core Functionality**:
  * **DBSCAN Clustering**: Groups similar candidate texts using unsupervised machine learning.
  * **Volume Check**: Verifies if the question was asked by $\ge 3$ different organization IDs.
  * **LLM Generalization**: Calls Ollama to rewrite the user queries into a clean general question and parameterized SQL query.
  * **Regex Parameterizer**: A fallback method that automatically replaces specific dates and organization IDs with `{start_date}` and `{org_id}` parameters.
  * **Safety Gates**:
    * *Overlap Gate*: Rejects questions that don't mention the metrics queried in SQL.
    * *Logic Gate*: Rejects queries where the LLM accidentally deleted `COALESCE` statements or changed filters (`AND`/`OR`).
    * *Nested Aggregate Check*: Rejects invalid nested functions (e.g. `SUM(SUM(...))`).
* **Outputs**:
  * `approved_rag_entries.json`: Approved templates ready for production.
  * `flagged_for_manual_review.jsonl`: Queries that had high volume but failed safety checks.
