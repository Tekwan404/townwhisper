import os
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo
import uvicorn


def main():
    if "PHASE0_DSN" not in os.environ:
        os.environ["PHASE0_DSN"] = make_conninfo(
            host=os.environ.get("PHASE0_DB_HOST", "db"),
            user="phase0", dbname="phase0", password=os.environ["PHASE0_DB_PASSWORD"],
        )
    with psycopg.connect(os.environ["PHASE0_DSN"], connect_timeout=5) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(31459, 31458)")
        for migration in sorted((Path(__file__).resolve().parents[1] / "db").glob("*.sql")):
            conn.execute(migration.read_text(encoding="utf-8"))
    from server import app, run

    run(uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=8765)))


if __name__ == "__main__":
    main()
