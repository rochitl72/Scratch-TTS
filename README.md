# Text-to-SQL for Medical Eye-Care Dataset

A natural language to SQL pipeline that lets users query a medical eye-care dataset using plain English. Built with **Llama 3.1 8B** (via Ollama), using only HTTP/curl—no Python SDK or agent frameworks.

**Repository:** [https://github.com/rochitl72/Scratch-TTS](https://github.com/rochitl72/Scratch-TTS)

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Setup (macOS / Linux)](#setup-macos--linux)
- [Setup (Windows)](#setup-windows)
- [How to Run](#how-to-run)
- [Web Dashboard](#web-dashboard)
- [File Structure](#file-structure)
- [Example Queries](#example-queries)
- [Troubleshooting](#troubleshooting)

---

## Overview

Users ask questions in natural language (e.g., *"How many patients had glaucoma?"*). The system:

1. **Identifies intent** — Maps the question to columns, filters, and aggregation (count/list)
2. **Resolves values** — Python (deterministic): converts user-friendly terms (e.g., "right eye") to storage format (e.g., `1`)
3. **Generates SQL** — Produces a valid `SELECT` query
4. **Executes** — Runs the query on the dataset and returns results

The model **never sees the actual data**. It uses only the schema (Description.csv) to understand intent. Data access happens only in the final SQL execution step.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  User Question (natural language)                                            │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 1: Intent Classification (LLM, temperature=0)                         │
│  Input:  prompts/schema_and_instructions.txt + user question                 │
│  Output: intent.json                                                         │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 2a: Value Resolution (Python, deterministic)                           │
│  Input:  intent.json                                                         │
│  Output: resolved_intent.json                                                │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 2b: SQL Generation (LLM, temperature=0)                                 │
│  Input:  prompts/sql_generator_instructions.txt + resolved_intent.json       │
│  Output: SELECT query                                                        │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 3: Execute                                                             │
│  Input:  generated SQL                                                       │
│  Output: Query results                                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Prerequisites

| Requirement | Purpose |
|-------------|---------|
| **Ollama** | Runs Llama 3.1 8B locally |
| **Llama 3.1 8B** | `ollama pull llama3.1:8b` |
| **jq** | Builds and parses JSON for curl |
| **curl** | Sends HTTP requests to Ollama |
| **sqlite3** | Runs generated SQL on the dataset |
| **Python 3** | Value resolution (Step 2a), logging, dashboard |
| **Bash** | Runs `run_query.sh` (on Windows: Git Bash or WSL) |

---

## Setup (macOS / Linux)

### 1. Clone the repository

```bash
git clone https://github.com/rochitl72/Scratch-TTS.git
cd Scratch-TTS
```

### 2. Install Ollama and pull the model

- Download from [ollama.ai](https://ollama.ai) and install
- Run: `ollama pull llama3.1:8b`
- Ensure Ollama is running (`ollama serve` or open the Ollama app)

### 3. Install jq (macOS)

```bash
brew install jq
```

### 4. Create the SQLite database (one-time)

```bash
sqlite3 data/data.db -cmd ".mode csv" ".import data/Data.csv Data" ""
```

> If `data/data.db` already exists and you get import errors: `rm -f data/data.db` then run the import again.

### 5. Make the script executable

```bash
chmod +x run_query.sh
```

---

## Setup (Windows)

### 1. Clone the repository

```powershell
git clone https://github.com/rochitl72/Scratch-TTS.git
cd Scratch-TTS
```

### 2. Install prerequisites

| Tool | How to install |
|------|----------------|
| **Ollama** | Download from [ollama.ai](https://ollama.ai), install, then run `ollama pull llama3.1:8b` |
| **Git for Windows** | [git-scm.com](https://git-scm.com/download/win) — includes Git Bash (needed for `run_query.sh`) |
| **Python 3** | [python.org](https://www.python.org/downloads/) — check "Add Python to PATH" |
| **jq** | [jqlang.github.io/jq/download](https://jqlang.github.io/jq/download/) — or `choco install jq` |
| **SQLite** | [sqlite.org/download](https://www.sqlite.org/download.html) — add `sqlite3.exe` to PATH |

### 3. Create the SQLite database (one-time)

Open **Git Bash** or **Command Prompt** in the project folder:

```bash
sqlite3 data/data.db ".mode csv" ".import data/Data.csv Data" ""
```

Or using PowerShell (if sqlite3 is in PATH):

```powershell
sqlite3 data/data.db ".mode csv" ".import data/Data.csv Data" ""
```

### 4. Run queries

Use **Git Bash** (not CMD or PowerShell) to run the shell script:

```bash
./run_query.sh "How many patients have cataract?"
```

Or use the **Web Dashboard** (see below) — it works from any browser.

---

## How to Run

### Terminal (macOS / Linux / Git Bash on Windows)

```bash
./run_query.sh "Your question here"
```

### Examples

```bash
./run_query.sh "How many patients had glaucoma?"
./run_query.sh "How many patients visited the Retina Clinic?"
./run_query.sh "How many patients are having problem in right eye?"
./run_query.sh "How many patients have drug for only right eye?"
./run_query.sh "How many patients wear glasses?"
./run_query.sh "How many patients had diabetic retinopathy?"
```

---

## Web Dashboard

A web UI lets you run queries from the browser and view history:

```bash
python3 dashboard/serve_dashboard.py
```

Then open **http://localhost:8765** in your browser.

- **Enter your question** in the input field and click **Run Query**
- **History** — View all past runs with intent, SQL, and results
- Works on Windows too (run the Python script from Command Prompt or PowerShell)

---

## File Structure

```
Scratch-TTS/
├── data/
│   ├── Data.csv             # Dataset (patient/visit records)
│   ├── Description.csv      # Schema metadata
│   └── data.db              # SQLite DB (create via setup; not in git)
├── logs/
│   └── pipeline_log.jsonl   # Run history (created on first run)
├── prompts/
│   ├── schema_and_instructions.txt      # Step 1: intent classifier
│   ├── sql_generator_instructions.txt   # Step 2b: SQL generator
│   └── value_resolver_instructions.txt  # Legacy
├── dashboard/
│   ├── dashboard.html       # Web UI
│   └── serve_dashboard.py   # Serves dashboard on port 8765
├── run_query.sh             # Main pipeline script
├── resolve_intent.py        # Step 2a: value resolver
├── append_pipeline_log.py   # Logging helper
├── intent.json              # Runtime (Step 1 output)
├── resolved_intent.json     # Runtime (Step 2a output)
└── README.md
```

---

## Example Queries

| User Question | Result Type |
|---------------|-------------|
| How many patients had glaucoma? | Count |
| How many patients visited the Retina Clinic? | Count |
| How many patients are having problem in right eye? | Count (DrugEye 1 or 3) |
| How many patients have drug for only right eye? | Count (DrugEye 1 only) |
| How many patients wear glasses? | Count |
| How many patients had diabetic retinopathy? | Count |
| How many on 4 times a day medication? | Count |

---

## Troubleshooting

### "Connection refused" when running

- **Cause:** Ollama is not running  
- **Fix:** Start Ollama app or run `ollama serve`

### "No data.db found"

- **Cause:** SQLite database not created  
- **Fix:** Run the import command from Setup step 4

### "Model not found"

- **Fix:** `ollama pull llama3.1:8b`

### "jq not found"

- **macOS:** `brew install jq`  
- **Windows:** Install from [jqlang.github.io/jq](https://jqlang.github.io/jq/download/) or `choco install jq`

### Windows: "bash: ./run_query.sh: Permission denied"

- Use Git Bash (not CMD)  
- Or: `bash run_query.sh "your question"`

### Different results on same query

- Temperature is set to 0 for deterministic output. If you still see variation, ensure Ollama is using the same model.

---

## Tech Stack

- **LLM:** Llama 3.1 8B (Ollama)
- **API:** Ollama REST API (`localhost:11434/api/chat`)
- **Orchestration:** Bash (`run_query.sh`)
- **Data:** SQLite, JSON (jq)

---

## License

Internal use only.
