#!/usr/bin/env python3
"""Serve the pipeline dashboard. Run from project root: python3 dashboard/serve_dashboard.py"""
import json
import subprocess
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).parent
PROJECT_ROOT = BASE.parent
LOG_FILE = PROJECT_ROOT / "logs" / "pipeline_log.jsonl"
RUN_SCRIPT = PROJECT_ROOT / "run_query.sh"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/" or path == "/dashboard.html":
            self.serve_file(BASE / "dashboard.html", "text/html")
        elif path == "/api/logs":
            self.serve_logs()
        else:
            self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/query":
            self.handle_query()
        else:
            self.send_error(404)

    def serve_file(self, filepath, content_type):
        try:
            body = filepath.read_bytes()
        except FileNotFoundError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def serve_logs(self):
        entries = []
        if LOG_FILE.exists():
            for line in LOG_FILE.read_text().strip().splitlines():
                if line.strip():
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        body = json.dumps(entries, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def handle_query(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8")
        try:
            data = json.loads(body)
            question = data.get("question", "").strip()
        except json.JSONDecodeError:
            self.send_json(400, {"error": "Invalid JSON"})
            return
        if not question:
            self.send_json(400, {"error": "Question is required"})
            return

        if not RUN_SCRIPT.exists():
            self.send_json(500, {"error": "run_query.sh not found"})
            return

        try:
            subprocess.run(
                [str(RUN_SCRIPT), question],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            self.send_json(504, {"error": "Pipeline timed out"})
            return
        except Exception as e:
            self.send_json(500, {"error": str(e)})
            return

        entries = []
        if LOG_FILE.exists():
            for line in LOG_FILE.read_text().strip().splitlines():
                if line.strip():
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        last_run = entries[-1] if entries else None

        self.send_json(200, {"success": True, "run": last_run})

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # Suppress default logging


if __name__ == "__main__":
    port = 8765
    print(f"Dashboard: http://localhost:{port}")
    print("Press Ctrl+C to stop")
    HTTPServer(("", port), Handler).serve_forever()
