"""Entrypoint for running the MasterPi Studio Hub Server directly."""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    host = os.environ.get("MASTERPI_HOST", "0.0.0.0")
    port = int(os.environ.get("MASTERPI_PORT", "8765"))
    uvicorn.run("server.app:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
