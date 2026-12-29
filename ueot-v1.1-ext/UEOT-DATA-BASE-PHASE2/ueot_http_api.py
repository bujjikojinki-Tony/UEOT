#!/usr/bin/env python3
"""
UEOT Phase 1 轻量本地 HTTP API（ueot_http_api.py，仅使用 Python 标准库）

提供只读查询与受控写入端点：
  GET  /health
  GET  /summary
  GET  /audit/verify
  GET  /consistency?ueo_id=...&cfg=...&params=p1,p2
  GET  /occupies/check?fp_ueo_id=...&cfg=...&params=p1,p2[&t_valid=...]
  GET  /replay?ueo_id=...&prop=...&cfg=...&t_valid=...&t_as_of=...[&allow_prospective=false]
  GET  /propagate?start_node=...[&confirmed_nodes=...]
  POST /actors
  POST /snapshots
  POST /assertions
  POST /cae/promote

所有写操作均经 UEOTSQLiteEngine 执行治理校验与追加式审计哈希链写入。
"""

from __future__ import annotations

import argparse
import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union
from urllib.parse import parse_qs, urlparse

from ueot_db_engine import Actor, QualifiedAssertion, REDLINES, UEOTSQLiteEngine


class BadRequestJSONError(Exception):
    """P1-L1: 请求体 JSON 语法畸形或非 JSON Object 时抛出，映射为 HTTP 400 Bad Request。"""


def _make_handler(db_path: str):
    class UEOTRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # 保持测试输出整洁，不向 stderr 刷屏
            return

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> Dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise BadRequestJSONError(f"Invalid Content-Length header: {exc}") from exc
            if length < 0:
                raise BadRequestJSONError("Content-Length must be non-negative")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise BadRequestJSONError(f"Malformed JSON request body: {exc}") from exc
            if not isinstance(data, dict):
                raise BadRequestJSONError("JSON request body must be an object")
            return data

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            def q1(name: str, default: Optional[str] = None) -> Optional[str]:
                vals = qs.get(name)
                return vals[0] if vals else default

            try:
                if path == "/health":
                    self._send_json(HTTPStatus.OK, {"status": "OK", "redlines": dict(REDLINES)})
                    return

                with UEOTSQLiteEngine(db_path) as engine:
                    if path == "/summary":
                        self._send_json(HTTPStatus.OK, engine.get_summary())
                        return

                    if path == "/audit/verify":
                        exp_head = q1("expected_head_hash")
                        exp_min_raw = q1("expected_min_seq")
                        exp_min = int(exp_min_raw) if exp_min_raw is not None else None
                        res = engine.verify_audit_chain(
                            expected_head_hash=exp_head,
                            expected_min_seq=exp_min,
                        )
                        code = HTTPStatus.OK if res["valid"] else HTTPStatus.CONFLICT
                        self._send_json(code, res)
                        return

                    if path == "/audit/checkpoint":
                        ckpt = engine.export_audit_checkpoint()
                        self._send_json(HTTPStatus.OK, ckpt)
                        return

                    if path == "/consistency":
                        ueo_id = q1("ueo_id", "")
                        cfg = q1("cfg", "")
                        params = [p.strip() for p in (q1("params", "") or "").split(",") if p.strip()]
                        res = engine.check_2d3d_cae_consistency(ueo_id, cfg, params)
                        self._send_json(HTTPStatus.OK, res)
                        return

                    if path == "/occupies/check":
                        fp_ueo_id = q1("fp_ueo_id", "")
                        cfg = q1("cfg", "")
                        params = [p.strip() for p in (q1("params", "") or "").split(",") if p.strip()]
                        tv_raw = q1("t_valid")
                        t_valid = int(tv_raw) if tv_raw is not None else None
                        res = engine.check_occupies_cross_layer_consistency(fp_ueo_id, cfg, params, t_valid=t_valid)
                        self._send_json(HTTPStatus.OK, res)
                        return

                    if path == "/replay":
                        ueo_id = q1("ueo_id", "")
                        prop = q1("prop", "")
                        cfg = q1("cfg", "")
                        t_valid = int(q1("t_valid", "0") or "0")
                        t_as_of = int(q1("t_as_of", "0") or "0")
                        allow_prospective = (q1("allow_prospective", "false") or "false").lower() == "true"
                        hits = engine.query_historical_replay(
                            ueo_id=ueo_id,
                            prop=prop,
                            cfg=cfg,
                            t_valid=t_valid,
                            t_as_of=t_as_of,
                            allow_prospective=allow_prospective,
                        )
                        self._send_json(HTTPStatus.OK, {"count": len(hits), "hits": hits})
                        return

                    if path == "/propagate":
                        start_node = q1("start_node", "")
                        cn_raw = q1("confirmed_nodes", "") or ""
                        confirmed = [x.strip() for x in cn_raw.split(",") if x.strip()]
                        res = engine.propagate_change_from_db(start_node, confirmed_nodes=confirmed)
                        self._send_json(HTTPStatus.OK, res)
                        return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown GET endpoint: {path}"})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
                with UEOTSQLiteEngine(db_path) as engine:
                    if path == "/actors":
                        actor = Actor(
                            actor_id=body["actor_id"],
                            actor_type=body["actor_type"],
                            role=body["role"],
                        )
                        engine.register_actor(actor)
                        self._send_json(HTTPStatus.CREATED, {"status": "CREATED", "actor_id": actor.actor_id})
                        return

                    if path == "/snapshots":
                        h = engine.freeze_cfg_snapshot(body["cfg"], body.get("payload", {}))
                        self._send_json(HTTPStatus.CREATED, {"status": "FROZEN", "cfg": body["cfg"], "snapshot_hash": h})
                        return

                    if path == "/assertions":
                        asn = QualifiedAssertion(
                            aid=body["aid"],
                            ueo_id=body["ueo_id"],
                            prop=body["prop"],
                            value=body["value"],
                            unit=body["unit"],
                            value_role=body["value_role"],
                            context=body.get("context", "API_WRITE"),
                            cfg=body["cfg"],
                            t_from=int(body["t_from"]),
                            t_to=int(body["t_to"]),
                            recorded_at=int(body["recorded_at"]),
                            provenance=body.get("provenance", {"channel": "local_http_api"}),
                            authority_holder=body["authority_holder"],
                            is_human_authority=bool(body["is_human_authority"]),
                        )
                        engine.add_assertion(asn, ledger=body.get("ledger", "historical"))
                        self._send_json(HTTPStatus.CREATED, {"status": "RECORDED", "aid": asn.aid})
                        return

                    if path == "/cae/promote":
                        res = engine.promote_cae_output(
                            pkg=body["pkg_id"],
                            target_cfg=body["target_cfg"],
                            t_valid=int(body.get("t_valid", 120)),
                            signer_id=body.get("signer_id"),
                            signer_is_human=body.get("signer_is_human"),
                            new_aid=body["new_aid"],
                            t_from=int(body.get("t_from", 100)),
                            t_to=int(body.get("t_to", 300)),
                            recorded_at=int(body.get("recorded_at", 125)),
                            supersedes_aid=body.get("supersedes_aid"),
                            allow_ncr_degrade=bool(body.get("allow_ncr_degrade", False)),
                            ncr_aid=body.get("ncr_aid"),
                        )
                        code = HTTPStatus.OK if res["promoted"] else HTTPStatus.UNPROCESSABLE_ENTITY
                        self._send_json(code, res)
                        return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown POST endpoint: {path}"})
            except BadRequestJSONError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except PermissionError as exc:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
            except ValueError as exc:
                self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    return UEOTRequestHandler


def start_api_server(
    db_path: Union[str, Path],
    host: str = "127.0.0.1",
    port: int = 0,
) -> Tuple[ThreadingHTTPServer, threading.Thread, str]:
    """启动本地随机端口 HTTP API（供自检与 E2E 测试调用，测试结束必须 shutdown/server_close）。"""
    server = ThreadingHTTPServer((host, port), _make_handler(str(db_path)))
    actual_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://{host}:{actual_port}"


def main() -> None:
    parser = argparse.ArgumentParser(description="UEOT Phase 1 Local HTTP API Server")
    parser.add_argument("--db", required=True, help="Path to SQLite database file")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server, _thread, url = start_api_server(args.db, host=args.host, port=args.port)
    print(f"UEOT Phase 1 HTTP API listening on {url} (db={args.db})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
