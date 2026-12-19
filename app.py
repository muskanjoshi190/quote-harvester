"""
Quote Harvester - local web dashboard.

Run with:  python app.py
Then open http://127.0.0.1:5055 (a browser tab opens automatically).
"""
from __future__ import annotations

import socket
import threading
import time
import webbrowser

from flask import Flask, Response, jsonify, render_template, request

import scraper

app = Flask(__name__)

LOCK = threading.Lock()
STOP_FLAG = threading.Event()
STATE = {
    "status": "idle",          # idle | running | done | stopped | error
    "page": 0,
    "max_pages": None,
    "error": "",
    "logs": [],                # [{"i": 1, "t": "12:00:01", "m": "..."}]
    "quotes": scraper.load_saved(),
    "started": None,
    "finished": None,
}
if STATE["quotes"]:
    STATE["status"] = "done"


def _log(message: str) -> None:
    with LOCK:
        STATE["logs"].append({"i": len(STATE["logs"]) + 1, "t": time.strftime("%H:%M:%S"), "m": message})
        del STATE["logs"][:-300]


def _worker(max_pages, delay) -> None:
    previous = STATE["quotes"]
    collected: list[dict] = []

    def on_event(event):
        if event["type"] == "log":
            _log(event["message"])
        elif event["type"] == "page":
            with LOCK:
                collected.extend(event["quotes"])
                STATE["quotes"] = list(collected)
                STATE["page"] = event["page"]

    try:
        scraper.scrape(max_pages, delay, on_event=on_event, should_stop=STOP_FLAG.is_set)
        if collected:
            scraper.save_all(collected)
            _log(f"Saved {len(collected)} quotes to the output folder (JSON, TXT, CSV)")
        with LOCK:
            STATE["status"] = "stopped" if STOP_FLAG.is_set() else "done"
    except scraper.ScrapeError as exc:
        _log(f"Error: {exc}")
        with LOCK:
            STATE["status"] = "error"
            STATE["error"] = str(exc)
            if not collected:
                STATE["quotes"] = previous        # keep earlier data if nothing new arrived
    except Exception as exc:                          # never let the thread die silently
        _log(f"Unexpected error: {exc}")
        with LOCK:
            STATE["status"] = "error"
            STATE["error"] = f"Unexpected error: {exc}"
            if not collected:
                STATE["quotes"] = previous
    finally:
        with LOCK:
            STATE["finished"] = time.time()


@app.get("/")
def index():
    return render_template("index.html", source=scraper.BASE_URL.replace("https://", ""),
                           min_delay=scraper.MIN_DELAY, timeout=scraper.TIMEOUT)


@app.get("/api/status")
def status():
    since = request.args.get("since", 0, type=int)
    with LOCK:
        return jsonify({
            "status": STATE["status"],
            "page": STATE["page"],
            "max_pages": STATE["max_pages"],
            "error": STATE["error"],
            "count": len(STATE["quotes"]),
            "logs": [l for l in STATE["logs"] if l["i"] > since],
        })


@app.get("/api/quotes")
def quotes():
    with LOCK:
        data = list(STATE["quotes"])
    return jsonify({"quotes": data, "stats": scraper.summarize(data)})


@app.post("/api/start")
def start():
    with LOCK:
        if STATE["status"] == "running":
            return jsonify({"error": "A scrape is already running"}), 409
        body = request.get_json(silent=True) or {}
        pages = body.get("pages")
        pages = int(pages) if str(pages).isdigit() and int(pages) > 0 else None
        try:
            delay = max(float(body.get("delay", scraper.MIN_DELAY)), scraper.MIN_DELAY)
        except (TypeError, ValueError):
            delay = scraper.MIN_DELAY
        STOP_FLAG.clear()
        STATE.update(status="running", page=0, max_pages=pages, error="", logs=[],
                     quotes=[], started=time.time(), finished=None)
    threading.Thread(target=_worker, args=(pages, delay), daemon=True).start()
    return jsonify({"ok": True})


@app.post("/api/stop")
def stop():
    STOP_FLAG.set()
    return jsonify({"ok": True})


@app.get("/download/<fmt>")
def download(fmt: str):
    with LOCK:
        data = list(STATE["quotes"])
    makers = {
        "json": (scraper.to_json, "application/json"),
        "txt": (scraper.to_text, "text/plain"),
        "csv": (scraper.to_csv, "text/csv"),
    }
    if fmt not in makers:
        return jsonify({"error": "Unknown format"}), 404
    make, mime = makers[fmt]
    return Response(make(data), mimetype=f"{mime}; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=quotes.{fmt}"})


def free_port(start: int = 5055) -> int:
    for port in range(start, start + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


if __name__ == "__main__":
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Quote Harvester is running at {url}\n  Press Ctrl+C to stop.\n")
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
