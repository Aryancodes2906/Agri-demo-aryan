#!/usr/bin/env python3
"""
ARC - Automated Recovery Controller (Same-Process Mode for Render)
Runs FastAPI in parallel with a HTTP proxy for crash drilling.
Designed for Render (Linux) where process restart works cleanly.
"""

import os
import sys
import time
import json
import signal
import socket
import threading
import hashlib
import logging
import subprocess
import urllib.request
import urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional

# FastAPI imports
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app import INITIAL_FARMS, SystemState, run_simulation_tick, logger

logging.basicConfig(level=logging.INFO, format="%(asctime)s [ARC] %(message)s")

# Configurations from Environment
LISTEN_PORT = int(os.environ.get("PORT", 8000))
APP_PORT = int(os.environ.get("APP_PORT", 8001))
HEALTH_PATH = os.environ.get("HEALTH_PATH", "/health")
STATE_PATH = os.environ.get("STATE_PATH", os.path.join(os.path.dirname(__file__), "data", "farm_state.json"))
BACKUP_PATH = STATE_PATH + ".snapshot"
APP_CMD = os.environ.get("APP_CMD", f"python app.py --port {APP_PORT}")

# Global State
health_status = "STARTING"
is_recovering = False
latest_sha256 = ""
recovery_history = []
child_process = None

def calculate_sha256(file_path: str) -> Optional[str]:
    if not os.path.exists(file_path):
        return None
    try:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            hasher.update(f.read())
        return hasher.hexdigest()
    except Exception:
        return None

def take_snapshot():
    global latest_sha256
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r") as f:
                json.load(f)
            with open(STATE_PATH, "rb") as src, open(BACKUP_PATH, "wb") as dst:
                dst.write(src.read())
            latest_sha256 = calculate_sha256(BACKUP_PATH)
            logger.info(f"Snapshot: {latest_sha256[:12]}...")
        except Exception as e:
            logger.warning(f"Snapshot skip: {e}")

def restore_state() -> bool:
    try:
        if os.path.exists(BACKUP_PATH):
            with open(BACKUP_PATH, "rb") as src, open(STATE_PATH, "wb") as dst:
                dst.write(src.read())
            logger.info("State restored from snapshot")
            return True
    except Exception as e:
        logger.warning(f"Restore failed: {e}")
    return False

def corrupt_state():
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "wb") as f:
        f.write(b"CORRUPTED_DATA_0xDEADBEEF_NO_JSON_PARSER_CAN_READ_THIS!!!")

def send_json(handler, data, code=200):
    body = json.dumps(data).encode()
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    handler.wfile.write(body)

def send_503_handler(handler):
    html = b'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Restoring...</title>
<style>body{background:#0f172a;color:#f8fafc;font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0}
.card{background:#1e293b;border:1px solid #334155;padding:2rem;border-radius:16px;text-align:center;max-width:400px}
.spinner{width:40px;height:40px;border:4px solid #334155;border-top:4px solid #10b981;border-radius:50%;animation:spin 1s linear infinite;margin:0 auto 1rem}
@keyframes spin{0%{transform:rotate(0)}100%{transform:rotate(360deg)}}h2{color:#34d399;margin-bottom:.5rem}p{color:#94a3b8;font-size:.9rem}</style>
<script>setTimeout(()=>location.reload(),1500)</script></head><body><div class="card"><div class="spinner"></div><h2>ARC Restoring...</h2><p>Self-healing backend recovery...</p></div></body></html>'''
    handler.send_response(503)
    handler.send_header("Content-Type", "text/html")
    handler.send_header("Content-Length", str(len(html)))
    handler.end_headers()
    handler.wfile.write(html)

class DrillHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.__handle()

    def do_POST(self):
        self.__handle()

    def __handle(self):
        global is_recovering, health_status

        path = self.path

        if path == "/__drill/status":
            send_json(self, {
                "health": health_status,
                "is_recovering": is_recovering,
                "latest_sha256": latest_sha256,
                "history": recovery_history
            })
            return

        if path in ("/__drill/crash",):
            logger.warning("Drill: crash")
            is_recovering = True
            health_status = "RESTARTING"
            send_json(self, {"status": "CRASH_TRIGGERED"})
            return

        if path in ("/__drill/corrupt",):
            logger.warning("Drill: corrupt+crash")
            corrupt_state()
            is_recovering = True
            health_status = "RESTARTING"
            restore_state()
            send_json(self, {"status": "CORRUPT_AND_CRASH"})
            return

        send_503_handler(self)

class Handler(BaseHTTPRequestHandler):
    """Main proxy handler - forwards to FastAPI backend."""
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.handle_req("GET")

    def do_POST(self):
        self.handle_req("POST")

    def handle_req(self, method):
        if self.path.startswith("/__drill/"):
            DrillHandler().do_GET()
            return

        # Proxy to FastAPI
        target = f"http://127.0.0.1:{APP_PORT}{self.path}"
        body = None
        if "Content-Length" in self.headers:
            body = self.rfile.read(int(self.headers["Content-Length"]))

        try:
            req = urllib.request.Request(target, data=body, method=method)
            with urllib.request.urlopen(req, timeout=5) as resp:
                self._send(resp.read(), resp.status, list(resp.getheaders()))
        except urllib.error.HTTPError as e:
            self._send(e.read(), e.code, [])
        except:
            send_503_handler(self)

    def _send(self, body, code, headers):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            if k.lower() not in ("transfer-encoding", "content-length"):
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

def check_health() -> bool:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{APP_PORT}{HEALTH_PATH}")
        with urllib.request.urlopen(req, timeout=1) as resp:
            return resp.status == 200
    except:
        return False

def start_backend():
    global child_process
    logger.info(f"Starting backend: {APP_CMD}")
    child_process = subprocess.Popen(APP_CMD, shell=True)

def kill_backend():
    global child_process
    if child_process and child_process.poll() is None:
        logger.warning("Killing backend process...")
        try:
            child_process.terminate()
            child_process.wait(timeout=4)
        except:
            child_process.kill()
            child_process.wait()
        child_process = None

def main():
    global health_status, is_recovering, child_process, recovery_history

    logger.info("ARC Supervisor Initializing...")

    os.makedirs(os.path.join(os.path.dirname(__file__), "data"), exist_ok=True)
    take_snapshot()

    # Start FastAPI as external process
    start_backend()

    # Wait for startup
    for _ in range(10):
        if check_health():
            health_status = "HEALTHY"
            logger.info("Backend health check passed")
            break
        time.sleep(0.5)

    # Start HTTP proxy/drill server
    server = HTTPServer(("0.0.0.0", LISTEN_PORT), Handler)
    logger.info(f"ARC Listening on 0.0.0.0:{LISTEN_PORT} (proxy + drill)")

    def shutdown(sig, frame):
        logger.info("Shutting down...")
        kill_backend()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Health monitor loop
    last_snapshot = 0
    while True:
        time.sleep(1)
        try:
            if check_health():
                health_status = "HEALTHY"
                if time.time() - 15 > last_snapshot:
                    take_snapshot()
                    last_snapshot = time.time()
            elif not is_recovering:
                logger.error("CRASH DETECTED! Self-healing...")
                is_recovering = True
                health_status = "RESTARTING"

                restore_state()
                start_backend()

                for _ in range(10):
                    time.sleep(0.5)
                    if check_health():
                        logger.info(f"RECOVERY COMPLETE in {round(time.time(), 2)}s")
                        health_status = "HEALTHY"
                        recovery_history.append({"timestamp": str(time.time()), "status": "RESTORED_OK"})
                        break

                time.sleep(2)  # Give port time to release on Windows
                is_recovering = False
        except Exception as e:
            logger.error(f"Monitor error: {e}")

if __name__ == "__main__":
    main()