#!/usr/bin/env python3
"""Lightweight Google Stitch Streamable HTTP MCP client for MasterPi Studio.

Talks to https://stitch.googleapis.com/mcp (or /mcp/v2, /mcp/v1) using
X-Goog-Api-Key from the STITCH_API_KEY environment variable.

Usage:
  python3 scripts/stitch_mcp.py list-tools
  python3 scripts/stitch_mcp.py call <tool_name> '{"arg": "val"}'
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, Optional

import httpx

DEFAULT_URLS = [
    "https://stitch.googleapis.com/mcp",
    "https://stitch.googleapis.com/mcp/v2",
    "https://stitch.googleapis.com/mcp/v1",
]


def _get_api_key() -> str:
    key = (
        os.environ.get("STITCH_RAW_KEY", "").strip()
        or os.environ.get("STITCH_MCP_API_KEY", "").strip()
        or os.environ.get("STITCH_API_KEY", "").strip()
    )
    if not key:
        print("Error: STITCH_RAW_KEY / STITCH_MCP_API_KEY / STITCH_API_KEY is not set.", file=sys.stderr)
        sys.exit(2)
    return key


class StitchMCPClient:
    def __init__(self, endpoint: str, api_key: str, timeout: float = 300.0) -> None:
        self.endpoint = endpoint
        self.api_key = api_key
        self.timeout = timeout
        self.session_id: Optional[str] = None
        self._req_id = 0

    def _headers(self) -> Dict[str, str]:
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "X-Goog-Api-Key": self.api_key,
        }
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        return h

    def _parse_response(self, resp: httpx.Response) -> Dict[str, Any]:
        sid = resp.headers.get("mcp-session-id") or resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid
        ctype = resp.headers.get("content-type", "")
        text = resp.text.strip()
        if "text/event-stream" in ctype or text.startswith("data:") or "\ndata:" in text:
            last_obj: Dict[str, Any] = {}
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("data:"):
                    payload = line[5:].strip()
                    if payload and payload != "[DONE]":
                        try:
                            last_obj = json.loads(payload)
                        except json.JSONDecodeError:
                            pass
            return last_obj
        if not text:
            return {}
        return resp.json()

    def rpc(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self._req_id += 1
        body: Dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": self._req_id,
            "method": method,
        }
        if params is not None:
            body["params"] = params
        with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
            resp = client.post(self.endpoint, headers=self._headers(), json=body)
            if resp.status_code >= 400:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:600]}")
            return self._parse_response(resp)

    def initialize(self) -> Dict[str, Any]:
        res = self.rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "masterpi-studio-stitch", "version": "1.0.0"},
            },
        )
        # Send initialized notification (best-effort)
        try:
            with httpx.Client(timeout=15.0, follow_redirects=False) as client:
                client.post(
                    self.endpoint,
                    headers=self._headers(),
                    json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                )
        except Exception:
            pass
        return res

    def list_tools(self) -> Dict[str, Any]:
        return self.rpc("tools/list", {})

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        return self.rpc("tools/call", {"name": name, "arguments": arguments})


def main() -> None:
    parser = argparse.ArgumentParser(description="Google Stitch MCP client")
    parser.add_argument("--endpoint", default=os.environ.get("STITCH_MCP_URL", DEFAULT_URLS[0]))
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list-tools")
    p_call = sub.add_parser("call")
    p_call.add_argument("tool_name")
    p_call.add_argument("arguments_json", nargs="?", default="{}")
    args = parser.parse_args()

    client = StitchMCPClient(args.endpoint, _get_api_key())
    client.initialize()
    if args.cmd == "list-tools":
        out = client.list_tools()
    else:
        tool_args = json.loads(args.arguments_json)
        out = client.call_tool(args.tool_name, tool_args)
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
