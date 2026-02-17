#!/usr/bin/env python3
"""Append a pipeline run to pipeline_log.jsonl with model I/O and token usage."""
import json
import sys
from datetime import datetime
from pathlib import Path


def load_model_log(base: Path) -> dict:
    """Extract model input, output, and token usage from req/resp files."""
    model_log = {}
    for step, name in [(1, "step1_intent"), (2, "step2a_resolved"), (3, "step2b_sql")]:
        req_path = base / f".req{step}.json"
        resp_path = base / f".resp{step}.json"
        if not req_path.exists() or not resp_path.exists():
            continue
        try:
            req = json.loads(req_path.read_text())
            resp = json.loads(resp_path.read_text())
            messages = req.get("messages", [])
            model_input = {
                "system": next((m["content"] for m in messages if m.get("role") == "system"), ""),
                "user": next((m["content"] for m in messages if m.get("role") == "user"), ""),
            }
            model_output = resp.get("message", {}).get("content", "")
            model_log[name] = {
                "model_input": model_input,
                "model_output": model_output,
                "prompt_eval_count": resp.get("prompt_eval_count"),
                "eval_count": resp.get("eval_count"),
            }
        except (json.JSONDecodeError, KeyError):
            pass
    return model_log


def main():
    base = Path(__file__).parent
    question = sys.argv[1]
    sql = sys.argv[2]
    result_file = sys.argv[3]
    fallback = sys.argv[4].lower() == "true"

    intent = json.loads((base / "intent.json").read_text())
    resolved = json.loads((base / "resolved_intent.json").read_text())
    result = (base / result_file).read_text() if (base / result_file).exists() else ""

    model_log = load_model_log(base)

    entry = {
        "timestamp": datetime.now().isoformat(),
        "question": question,
        "step1_intent": intent,
        "step2a_resolved": resolved,
        "step2a_fallback_used": fallback,
        "step2b_sql": sql,
        "step3_result": result,
        "model_log": model_log,
    }
    log_path = base / "logs" / "pipeline_log.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
