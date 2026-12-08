"""Command line.

  claudegotchi                 run the bridge (pythonw -m claudegotchi runs it without a window)
  claudegotchi install         add the Claude Code hooks and start the bridge at login
  claudegotchi uninstall       undo both
  claudegotchi stop | restart  stop the background bridge (e.g. to flash the board) / start it again
  claudegotchi --demo          run with made-up data (for screenshots and videos)
  claudegotchi screenshot      save the device screen as PNG (the bridge must be running)
"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys
from pathlib import Path

HOME = Path.home() / ".claudegotchi"
ENV_FILES = (Path.cwd() / ".env", HOME / ".env")


def load_env(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines); real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def setup_logging(verbose: bool) -> None:
    HOME.mkdir(exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(HOME / "bridge.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    if sys.stderr and sys.stderr.isatty():
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main(argv: list[str] | None = None) -> None:
    for f in ENV_FILES:
        load_env(f)
    ap = argparse.ArgumentParser(prog="claudegotchi", description="ClaudeGotchi PC bridge")
    sub = ap.add_subparsers(dest="cmd")
    run = sub.add_parser("run", help="run the bridge (default)")
    for p in (ap, run):
        p.add_argument("--port", default=os.environ.get("GOTCHI_PORT") or None, help="serial port (auto-detected)")
        p.add_argument("--http-port", type=int, default=int(os.environ.get("GOTCHI_HTTP_PORT") or 47615))
        p.add_argument("--usage-interval", type=int, default=int(os.environ.get("GOTCHI_USAGE_INTERVAL") or 120))
        p.add_argument("--demo", action="store_true", help="made-up data, the real game is not touched")
        p.add_argument("-v", "--verbose", action="store_true")
    inst = sub.add_parser("install", help="add Claude Code hooks + start at login")
    inst.add_argument("--no-autostart", action="store_true")
    inst.add_argument("--no-hooks", action="store_true")
    sub.add_parser("uninstall", help="remove the hooks and the autostart entry")
    for name in ("stop", "restart"):
        c = sub.add_parser(name, help=f"{name} the background bridge")
        c.add_argument("--http-port", type=int, default=int(os.environ.get("GOTCHI_HTTP_PORT") or 47615))
    shot = sub.add_parser("screenshot", help="save the device screen as PNG")
    shot.add_argument("-o", "--output", default="screenshot.png")
    shot.add_argument("--tab", type=int, help="switch to this tab first (0 pet, 1 usage, 2 today, 3 codes, 4 gacha)")
    shot.add_argument("--mood", help="demo mode only: sleep, idle, thinking, working, waiting, done")
    shot.add_argument("--http-port", type=int, default=int(os.environ.get("GOTCHI_HTTP_PORT") or 47615))
    args = ap.parse_args(argv)

    if args.cmd in ("install", "uninstall"):
        from . import install
        remove = args.cmd == "uninstall"
        if not getattr(args, "no_hooks", False):
            install.edit_settings(remove)
        if not getattr(args, "no_autostart", False):
            install.edit_autostart(remove)
        return

    if args.cmd in ("stop", "restart"):
        import time
        import urllib.request
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{args.http_port}/quit", timeout=5).read()
            print("bridge stopped")
            time.sleep(1.5)
        except OSError:
            print("no bridge was running")
        if args.cmd == "restart":
            from . import install
            install.start_background()
        return

    if args.cmd == "screenshot":
        import urllib.parse
        import urllib.request
        q = {k: v for k, v in (("tab", args.tab), ("mood", args.mood)) if v is not None}
        url = f"http://127.0.0.1:{args.http_port}/shot?{urllib.parse.urlencode(q)}"
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                Path(args.output).write_bytes(r.read())
        except OSError as e:
            sys.exit(f"screenshot failed ({e}); is the bridge running and the device connected?")
        print(f"saved {args.output}")
        return

    setup_logging(args.verbose)
    from .app import App
    try:
        app = App(args.port, args.http_port, args.usage_interval, demo_mode=args.demo)
    except OSError as e:
        logging.error("port %d busy: the bridge is probably already running (%s)", args.http_port, e)
        sys.exit(1)
    app.run()


if __name__ == "__main__":
    main()
