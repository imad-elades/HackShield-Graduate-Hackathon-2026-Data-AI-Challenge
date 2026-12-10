"""Lancement: python -m vericlaim.service --port 8000"""

import argparse

from .app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Service HTTP VeriClaim")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--workdir", default=None, help="repertoire des dossiers (defaut results/service)")
    args = parser.parse_args()

    import uvicorn

    uvicorn.run(create_app(workdir=args.workdir), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
