#!/bin/bash
# Usage: ./run_query.sh "How many patients had glaucoma?"
# Requires: jq, curl, sqlite3, and the instruction files in the same directory.

set -e
QUESTION="${1:?Usage: $0 \"your question here\"}"
cd "$(dirname "$0")"
LOG_RESULT_FILE=".pipeline_result_$$.txt"
STEP2A_FALLBACK="false"

# ---- Step 1: Intent ----
echo ""
echo "========== STEP 1: Intent =========="
echo "User question: $QUESTION"
REQ1=$(jq -n --rawfile sys prompts/schema_and_instructions.txt --arg q "$QUESTION" \
  '{model: "llama3.1:8b", stream: false, options: {temperature: 0}, messages: [{role: "system", content: $sys}, {role: "user", content: ("User question: " + $q)}]}')
echo "$REQ1" > .req1.json
RESP1=$(curl -s -X POST http://localhost:11434/api/chat \
  -H "Content-Type: application/json" \
  -d "$REQ1")
echo "$RESP1" > .resp1.json
INTENT_JSON=$(echo "$RESP1" | jq -r '.message.content')
echo "$INTENT_JSON" > intent.json
echo "Identified intent:"
echo "$INTENT_JSON" | jq '.' 2>/dev/null || echo "$INTENT_JSON"
echo ""
echo "--- Tokens ---"
echo "$RESP1" | jq -r '"\(.prompt_eval_count // "?") in / \(.eval_count // "?") out"' 2>/dev/null || echo "?"
echo ""
echo "--- Model input (system) ---"
echo "$REQ1" | jq -r '.messages[0].content' 2>/dev/null
echo ""
echo "--- Model input (user) ---"
echo "$REQ1" | jq -r '.messages[1].content' 2>/dev/null
echo ""
echo "--- Model output (raw) ---"
echo "$RESP1" | jq -r '.message.content' 2>/dev/null
echo ""

# ---- Step 2a: Value resolution (Python, deterministic) ----
echo "========== STEP 2a: Value Resolution (Python) =========="
python3 resolve_intent.py
echo "Resolved values:"
cat resolved_intent.json | jq '.' 2>/dev/null || cat resolved_intent.json
echo ""

# ---- Step 2b: SQL generation ----
echo "========== STEP 2b: SQL Generation =========="
REQ3=$(jq -n --rawfile sys prompts/sql_generator_instructions.txt --slurpfile intent resolved_intent.json \
  '{model: "llama3.1:8b", stream: false, options: {temperature: 0}, messages: [{role: "system", content: $sys}, {role: "user", content: ("Resolved intent:\n" + ($intent[0] | tostring) + "\n\nGenerate the SQL for table Data. Output only the SQL.")}]}')
echo "$REQ3" > .req3.json
RESP3=$(curl -s -X POST http://localhost:11434/api/chat \
  -H "Content-Type: application/json" \
  -d "$REQ3")
echo "$RESP3" > .resp3.json
SQL_RAW=$(echo "$RESP3" | jq -r '.message.content')
SQL=$(echo "$SQL_RAW" | grep -v '^```' | sed 's/^\s*//;s/\s*$//' | tr '\n' ' ' | sed 's/  */ /g')
# Fix: "in" operator should use OR not AND (LLM sometimes gets this wrong)
if jq -e '.filters[]? | select(.operator=="in")' resolved_intent.json >/dev/null 2>&1; then
  SQL=$(echo "$SQL" | sed 's/ AND DrugEye LIKE/ OR DrugEye LIKE/g; s/ AND DiagnosisEye LIKE/ OR DiagnosisEye LIKE/g')
fi
echo "Generated SQL:"
echo "  $SQL"
echo ""
echo "--- Tokens ---"
echo "$RESP3" | jq -r '"\(.prompt_eval_count // "?") in / \(.eval_count // "?") out"' 2>/dev/null || echo "?"
echo ""
echo "--- Model input (system) ---"
echo "$REQ3" | jq -r '.messages[0].content' 2>/dev/null
echo ""
echo "--- Model input (user) ---"
echo "$REQ3" | jq -r '.messages[1].content' 2>/dev/null
echo ""
echo "--- Model output (raw) ---"
echo "$RESP3" | jq -r '.message.content' 2>/dev/null
echo ""

# ---- Step 3: Run SQL ----
echo "========== STEP 3: Execute =========="
if [ -f data/data.db ]; then
  sqlite3 -header -column data/data.db "$SQL" | tee "$LOG_RESULT_FILE"
else
  echo "No data.db found. Create it first: sqlite3 data/data.db -cmd \".mode csv\" \".import data/Data.csv Data\" \"\""
  touch "$LOG_RESULT_FILE"
fi

# ---- Append to pipeline log (with model I/O and token usage) ----
echo ""
echo "========== Logged to pipeline_log.jsonl =========="
python3 append_pipeline_log.py "$QUESTION" "$SQL" "$LOG_RESULT_FILE" "$STEP2A_FALLBACK"

# Cleanup temp files
rm -f "$LOG_RESULT_FILE" .req1.json .req2.json .req3.json .resp1.json .resp2.json .resp3.json
