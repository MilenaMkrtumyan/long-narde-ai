from __future__ import annotations

import json
import mimetypes
import re
import threading
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Optional

from ..ai import ALGORITHMS, MAX_DEPTH, MAX_SIMULATIONS, describe, make_agent
from ..engine import GameState, steps_from_dicts
from ..experiments.arena import run_match
from ..experiments.benchmark import DEFAULT_SPECS, rows_to_csv, run_benchmark
from ..experiments.compare import compare_algorithms
from ..experiments.positions import PHASE_DESCRIPTIONS, PHASES, generate_position
from .jobs import JobManager
from .session import GameSession, PlayerSpec

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
RESULTS_DIR = Path(__file__).resolve().parents[2] / "results"


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class NardeApp:

    def __init__(self) -> None:
        self.jobs = JobManager()
        self.sessions: dict[str, GameSession] = {}
        self._lock = threading.Lock()
        self.routes: list[tuple[str, re.Pattern, Callable]] = []
        self._register()

    def route(self, method: str, pattern: str):
        def deco(fn):
            self.routes.append((method, re.compile("^" + pattern + "$"), fn))
            return fn
        return deco

    def dispatch(self, method: str, path: str, body: dict) -> Any:
        for m, rx, fn in self.routes:
            if m == method:
                match = rx.match(path)
                if match:
                    return fn(body, *match.groups())
        raise ApiError("not found", 404)

    def session(self, gid: str) -> GameSession:
        s = self.sessions.get(gid)
        if s is None:
            raise ApiError("unknown game", 404)
        return s

    def _register(self) -> None:
        r = self.route

        @r("GET", "/api/info")
        def info(_body):
            return {
                "algorithms": ALGORITHMS,
                "max_depth": MAX_DEPTH,
                "max_simulations": MAX_SIMULATIONS,
                "phases": {p: PHASE_DESCRIPTIONS[p] for p in PHASES},
                "default_benchmark_specs": DEFAULT_SPECS,
            }

        @r("POST", "/api/game/new")
        def new_game(body):
            players = []
            for color in ("white", "black"):
                p = body.get(color, {"kind": "human"})
                kind = p.get("kind", "human")
                if kind not in ("human", "ai"):
                    raise ApiError("player kind must be human or ai")
                spec = p.get("spec") if kind == "ai" else None
                if spec is not None:
                    make_agent(spec)
                players.append(PlayerSpec(kind, spec))
            seed = body.get("seed")
            gid = uuid.uuid4().hex[:10]
            sess = GameSession(gid, (players[0], players[1]), seed=None if seed in (None, "") else int(seed))
            with self._lock:
                self.sessions[gid] = sess
                if len(self.sessions) > 50:
                    oldest = next(iter(self.sessions))
                    del self.sessions[oldest]
            return sess.view()

        @r("GET", "/api/game/([0-9a-f]+)")
        def get_game(_body, gid):
            return self.session(gid).view()

        @r("POST", "/api/game/([0-9a-f]+)/roll")
        def roll(_body, gid):
            s = self.session(gid)
            s.roll()
            return s.view()

        @r("POST", "/api/game/([0-9a-f]+)/step")
        def step(body, gid):
            s = self.session(gid)
            s.step(steps_from_dicts([body])[0])
            return s.view()

        @r("POST", "/api/game/([0-9a-f]+)/undo")
        def undo(_body, gid):
            s = self.session(gid)
            s.undo()
            return s.view()

        @r("POST", "/api/game/([0-9a-f]+)/reset_turn")
        def reset_turn(_body, gid):
            s = self.session(gid)
            s.reset_turn()
            return s.view()

        @r("POST", "/api/game/([0-9a-f]+)/confirm")
        def confirm(_body, gid):
            s = self.session(gid)
            s.confirm()
            return s.view()

        @r("POST", "/api/game/([0-9a-f]+)/ai")
        def ai_move(_body, gid):
            s = self.session(gid)
            if s.ai_busy:
                raise ApiError("the AI is already thinking")
            job = self.jobs.submit("ai_move", lambda prog, stop, job: s.ai_choose(prog, stop))
            return {"job": job.id}

        @r("POST", "/api/analyze")
        def analyze(body):
            state = GameState.from_dict(body["state"])
            dice = _dice(body)
            spec = body.get("spec") or {"algorithm": "expectiminimax_pruned", "depth": 2}
            agent = make_agent(spec)
            seed = int(body.get("seed", 0))

            def run(prog, stop, job):
                res = agent.choose(state, dice, progress=prog, should_stop=stop, seed=seed)
                return dict(res.to_dict(), name=describe(spec), player=state.to_move,
                            position=state.to_dict())

            return {"job": self.jobs.submit("analyze", run).id}

        @r("POST", "/api/position/random")
        def random_position(body):
            phase = body.get("phase", "middlegame")
            seed = int(body.get("seed", 1))
            state, dice = generate_position(phase, seed)
            return {"state": state.to_dict(), "dice": list(dice), "phase": phase, "seed": seed,
                    "pips": [state.pip_count(0), state.pip_count(1)]}

        @r("POST", "/api/compare")
        def compare(body):
            state = GameState.from_dict(body["state"])
            dice = _dice(body)
            specs = body.get("specs") or []
            if len(specs) < 2:
                raise ApiError("select at least two algorithms")
            for sp in specs:
                make_agent(sp)
            seed = int(body.get("seed", 0))
            job = self.jobs.submit(
                "compare",
                lambda prog, stop, job: compare_algorithms(state, dice, specs, seed, prog, stop),
                queue="experiment")
            return {"job": job.id}

        @r("POST", "/api/arena")
        def arena(body):
            a, b = body.get("a"), body.get("b")
            if not a or not b:
                raise ApiError("two agents are required")
            make_agent(a)
            make_agent(b)
            games = max(1, min(500, int(body.get("games", 10))))
            seed = int(body.get("seed", 1))
            measure = bool(body.get("measure_pruning", True))

            def run(prog, stop, job):
                job.partial["records"] = []

                def on_game(rec):
                    job.partial["records"].append(rec)

                res = run_match(a, b, games, seed, measure, prog, stop, on_game)
                _save_json(f"arena_seed{seed}_{games}g.json", res)
                return res

            return {"job": self.jobs.submit("arena", run, queue="experiment").id}

        @r("POST", "/api/benchmark")
        def benchmark(body):
            specs = body.get("specs") or DEFAULT_SPECS
            for sp in specs:
                make_agent(sp)
            per_phase = max(1, min(30, int(body.get("per_phase", 12))))
            seed = int(body.get("seed", 2024))
            ref = body.get("reference_depth", 2)
            ref = None if ref in (None, 0, "0", "") else max(1, min(3, int(ref)))

            def run(prog, stop, job):
                res = run_benchmark(specs, per_phase, seed, ref, 0, prog, stop)
                _save_json(f"benchmark_seed{seed}_{per_phase * 3}inst.json", res)
                (RESULTS_DIR / f"benchmark_seed{seed}_{per_phase * 3}inst.csv").write_text(
                    rows_to_csv(res["rows"]))
                res["csv"] = rows_to_csv(res["rows"])
                return res

            return {"job": self.jobs.submit("benchmark", run, queue="experiment").id}

        @r("GET", "/api/job/([0-9a-f]+)")
        def job_status(_body, jid):
            job = self.jobs.get(jid)
            if job is None:
                raise ApiError("unknown job", 404)
            return job.view()

        @r("POST", "/api/job/([0-9a-f]+)/cancel")
        def job_cancel(_body, jid):
            if not self.jobs.cancel(jid):
                raise ApiError("unknown job", 404)
            return {"ok": True}


def _dice(body: dict) -> tuple[int, int]:
    d = body.get("dice")
    if not d or len(d) != 2:
        raise ApiError("dice must be two numbers")
    d1, d2 = int(d[0]), int(d[1])
    if not (1 <= d1 <= 6 and 1 <= d2 <= 6):
        raise ApiError("dice values must be between 1 and 6")
    return d1, d2


def _save_json(name: str, data: dict) -> None:
    try:
        RESULTS_DIR.mkdir(exist_ok=True)
        (RESULTS_DIR / name).write_text(json.dumps(data, indent=1, default=str))
    except OSError:
        pass


def make_handler(app: NardeApp, quiet: bool = False):
    class Handler(BaseHTTPRequestHandler):
        server_version = "LongNardeAI/1.0"

        def log_message(self, fmt, *args):
            if not quiet and not self.path.startswith("/api/job/"):
                super().log_message(fmt, *args)

        def _send_json(self, payload: Any, status: int = 200) -> None:
            data = json.dumps(payload, allow_nan=False, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _handle_api(self, method: str) -> None:
            body: dict = {}
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    try:
                        body = json.loads(self.rfile.read(length))
                    except json.JSONDecodeError:
                        self._send_json({"error": "invalid JSON"}, 400)
                        return
            try:
                result = app.dispatch(method, self.path.split("?")[0], body)
                self._send_json(result)
            except ApiError as e:
                self._send_json({"error": str(e)}, e.status)
            except (ValueError, KeyError, TypeError) as e:
                self._send_json({"error": str(e)}, 400)

        def do_GET(self):
            if self.path.startswith("/api/"):
                self._handle_api("GET")
                return
            rel = self.path.split("?")[0].lstrip("/") or "index.html"
            target = (WEB_DIR / rel).resolve()
            if not str(target).startswith(str(WEB_DIR)) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix == ".js":
                ctype = "text/javascript"
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") else ""))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if not self.path.startswith("/api/"):
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._handle_api("POST")

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    app = NardeApp()
    try:
        httpd = ThreadingHTTPServer((host, port), make_handler(app))
    except OSError as exc:
        app.jobs.shutdown()
        raise SystemExit(
            f"Cannot start on port {port}: {exc.strerror}.\n"
            f"Another program (perhaps another copy of Long Narde AI) is using it.\n"
            f"Try:  python3 run.py --port {port + 1}") from None
    httpd.daemon_threads = True
    url =f"http://{host}:{httpd.server_address[1]}/"
    print(f"Long Narde AI running at {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping…")
    finally:
        app.jobs.shutdown()
        httpd.server_close()


def start_background(host: str = "127.0.0.1", port: int = 0) -> tuple[ThreadingHTTPServer, NardeApp, str]:
    app = NardeApp()
    httpd = ThreadingHTTPServer((host, port), make_handler(app, quiet=True))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, app, f"http://{host}:{httpd.server_address[1]}"
