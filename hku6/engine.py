"""Entry point shared by Finder, WorkBuddy model setup, and the stdio connector."""
import argparse
from pathlib import Path


def main():
    # Each command imports just the libraries needed for its part of the app.
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("serve")
    commands.add_parser("mcp")
    setup = commands.add_parser("configure")
    setup.add_argument("launcher", type=Path)
    args = cli.parse_args()
    if args.command == "serve":
        import uvicorn
        from gateway import LOCAL_PORT
        from server import app
        # Use explicit protocols so the frozen backend has the same dependencies on every Mac.
        uvicorn.run(app, host="127.0.0.1", port=LOCAL_PORT, loop="asyncio", http="h11",
                    ws="none", lifespan="on", access_log=False, log_config=None)
    elif args.command == "mcp":
        import contextlib
        import os
        import sys
        from connector import mcp
        # The MCP SDK wraps and closes its output stream. Keep the bootloader's
        # original stdout open for its final flush and give MCP a separate descriptor.
        with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8") as output:
            with contextlib.redirect_stdout(output):
                mcp.run(transport="stdio")
    else:
        from configure_workbuddy import configure
        configure(args.launcher)


if __name__ == "__main__":
    main()
