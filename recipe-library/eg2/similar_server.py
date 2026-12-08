#!/usr/bin/env python3
"""一锅出 · 浏览搜索「意思相近」本机小接口（EmbeddingGemma 2）。

- GET /similar?q=...&exclude=id1,id2&k=3
  用 query 指令前缀编码查询，对 vectors-doc-768.f32 算余弦，返回最多 k 条库内卡。
- GET /health  → {"ok": true, "model_loaded": bool, "n": int}
- 模型按需加载；空闲 IDLE_EXIT_SEC 无请求后进程退出（不常驻吃满内存）。
- 只绑 127.0.0.1（手机 LAN 默认到不了；失败时浏览页静默降级）。

启动（推荐用仓库里的 start.command，或）：
  ~/probe-embeddinggemma2/.venv/bin/python similar_server.py
环境变量：EG2_SIMILAR_PORT（默认 8766）、EG2_IDLE_EXIT_SEC（默认 600）、
         EG2_HF_HOME、EG2_MODEL_SNAPSHOT
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
META_PATH = HERE / "vectors-meta.json"
DOC_PATH = HERE / "vectors-doc-768.f32"
PORT = int(os.environ.get("EG2_SIMILAR_PORT", "8766"))
IDLE_EXIT_SEC = float(os.environ.get("EG2_IDLE_EXIT_SEC", "600"))
HOST = "127.0.0.1"

_lock = threading.Lock()
_last_hit = time.monotonic()
_model = None
_meta = None
_ids = None
_names = None
_browseable = None  # bool mask aligned with rows
_Vdoc = None
_dim = 768


def _load_vectors() -> None:
    global _meta, _ids, _names, _browseable, _Vdoc, _dim
    if _Vdoc is not None:
        return
    import numpy as np

    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    n = int(meta["n_rows"])
    dim = int(meta.get("dim", 768))
    raw = np.fromfile(DOC_PATH, dtype="<f4")
    if raw.size != n * dim:
        raise RuntimeError(f"doc vectors size mismatch: {raw.size} != {n}*{dim}")
    V = raw.reshape(n, dim)
    ids = []
    names = []
    browseable = []
    for c in meta["cards"]:
        ids.append(c["id"])
        names.append(c.get("name") or c["id"])
        browseable.append(bool(c.get("in_browse_index", True)))
    _meta = meta
    _ids = ids
    _names = names
    _browseable = browseable
    _Vdoc = V
    _dim = dim


def _model_path() -> str:
    import glob

    snap = os.environ.get("EG2_MODEL_SNAPSHOT", "").strip()
    if snap and Path(snap).is_dir():
        return snap
    hf = os.environ.get("EG2_HF_HOME", os.path.expanduser("~/probe-embeddinggemma2/.cache"))
    matches = sorted(
        glob.glob(os.path.join(hf, "hub", "models--google--embeddinggemma-2", "snapshots", "*"))
    )
    if not matches:
        raise RuntimeError(f"找不到 EmbeddingGemma 2 快照（HF_HOME={hf}）")
    return matches[0]


def _get_model():
    global _model
    with _lock:
        if _model is not None:
            return _model
        os.environ.setdefault(
            "HF_HOME",
            os.environ.get("EG2_HF_HOME", os.path.expanduser("~/probe-embeddinggemma2/.cache")),
        )
        os.environ["HF_HUB_OFFLINE"] = "1"
        import torch
        from sentence_transformers import SentenceTransformer

        snap = _model_path()
        device = "mps" if torch.backends.mps.is_available() else "cpu"
        _model = SentenceTransformer(
            snap, device=device, model_kwargs={"dtype": torch.float32}
        )
        return _model


def _unload_model() -> None:
    global _model
    with _lock:
        _model = None


def search(q: str, exclude: set[str], k: int = 3) -> list[dict]:
    _load_vectors()
    q = (q or "").strip()
    if not q or k <= 0:
        return []
    model = _get_model()
    import numpy as np

    qv = model.encode([q], prompt_name="query", normalize_embeddings=True)[0]
    scores = _Vdoc @ qv
    order = np.argsort(-scores, kind="stable")
    out = []
    for j in order:
        cid = _ids[j]
        if not _browseable[j]:
            continue
        if cid in exclude:
            continue
        out.append({"id": cid, "name": _names[j]})
        if len(out) >= k:
            break
    return out


def _touch() -> None:
    global _last_hit
    _last_hit = time.monotonic()


def _idle_watch(httpd: ThreadingHTTPServer) -> None:
    while True:
        time.sleep(5)
        idle = time.monotonic() - _last_hit
        if idle >= IDLE_EXIT_SEC:
            # 空闲退出：卸模型并停服务，避免常驻占内存
            _unload_model()
            try:
                httpd.shutdown()
            except Exception:
                pass
            return


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        _touch()
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        _touch()
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/health":
            try:
                _load_vectors()
                self._json(
                    200,
                    {
                        "ok": True,
                        "model_loaded": _model is not None,
                        "n": len(_ids or []),
                        "vector": "doc",
                        "port": PORT,
                        "idle_exit_sec": IDLE_EXIT_SEC,
                    },
                )
            except Exception as e:
                self._json(500, {"ok": False, "error": str(e)})
            return

        if path == "/similar":
            q = (qs.get("q") or [""])[0]
            exclude_raw = (qs.get("exclude") or [""])[0]
            exclude = {x for x in exclude_raw.split(",") if x}
            try:
                k = int((qs.get("k") or ["3"])[0])
            except ValueError:
                k = 3
            k = max(0, min(k, 8))
            t0 = time.monotonic()
            try:
                items = search(q, exclude, k=k)
                self._json(
                    200,
                    {
                        "ok": True,
                        "query": q,
                        "items": items,
                        "vector": "doc",
                        "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    },
                )
            except Exception as e:
                self._json(
                    500,
                    {
                        "ok": False,
                        "query": q,
                        "items": [],
                        "error": str(e),
                        "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    },
                )
            return

        self._json(404, {"ok": False, "error": "not found"})


def main() -> int:
    if not META_PATH.is_file() or not DOC_PATH.is_file():
        print(f"缺少向量文件：需要 {META_PATH.name} 与 {DOC_PATH.name}", file=sys.stderr)
        return 1
    _load_vectors()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(
        f"eg2 similar listening on http://{HOST}:{PORT}/similar  "
        f"(doc vectors n={len(_ids)}, idle exit {IDLE_EXIT_SEC:.0f}s)",
        flush=True,
    )
    threading.Thread(target=_idle_watch, args=(httpd,), daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _unload_model()
        httpd.server_close()
        print("eg2 similar stopped", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
