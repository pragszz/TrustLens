"""`trustlens` command line.

  trustlens pipeline [stage ...]   run DVC stages (default: all) — same code `dvc repro` calls
  trustlens serve [--port 8080]    API (+ built UI if frontend/dist exists)
  trustlens mcp [--http]           MCP server (stdio or streamable HTTP on :7000)
  trustlens demo                   bootstrap sample data + serve (fastest way to see it)
  trustlens scan FILE.csv|FILE.jsonl [--images DIR] [--out verdicts.csv]
                                   check a company's whole catalogue offline (pack: TRUSTLENS_PACK)
"""
from __future__ import annotations

import argparse
import sys


def main() -> None:
    ap = argparse.ArgumentParser(prog="trustlens")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pipeline"); p.add_argument("stages", nargs="*")
    s = sub.add_parser("serve"); s.add_argument("--host", default="0.0.0.0"); s.add_argument("--port", type=int, default=8080)
    m = sub.add_parser("mcp"); m.add_argument("--http", action="store_true"); m.add_argument("--port", type=int, default=7000)
    d = sub.add_parser("demo"); d.add_argument("--port", type=int, default=8080)
    sc = sub.add_parser("scan", help="check a catalogue file (CSV or JSONL) offline")
    sc.add_argument("file", help="listings as CSV or JSON lines (same format as POST /api/catalogs)")
    sc.add_argument("--images", help="folder the image/image_path column is relative to "
                                     "(default: the file's folder)")
    sc.add_argument("--out", help="verdicts CSV to write (default: FILE.verdicts.csv)")
    sc.add_argument("--no-verify", action="store_true", help="screen only; skip the Verifier agent")
    a = ap.parse_args()
    if a.cmd == "pipeline":
        from trustlens.pipeline.stages import main as run
        run(a.stages)
    elif a.cmd in ("serve", "demo"):
        import uvicorn
        from trustlens import runtime
        runtime.catalogue()          # bootstrap before accepting traffic
        uvicorn.run("trustlens.api.server:root", host=getattr(a, "host", "0.0.0.0"), port=a.port)
    elif a.cmd == "scan":
        from trustlens.scan import scan
        scan(a.file, images=a.images, out=a.out, verify=not a.no_verify)
    elif a.cmd == "mcp":
        from trustlens import mcp_server
        sys.argv = ["trustlens-mcp"] + (["--http", "--port", str(a.port)] if a.http else [])
        mcp_server.main()


if __name__ == "__main__":
    main()
