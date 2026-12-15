# Local development on macOS

Open the AstrBot folder in VS Code. Select .venv312/bin/python as the interpreter.

The KISHIN standalone server and its Python tests use the standard library. The full AstrBot framework has a separate dependency stack configured in the root pyproject.toml. It is not required for this preview.

Run the offline preview with Preview.command or `.venv312/bin/python kishin-ai/offline.py` from the repository root. Visit http://127.0.0.1:8765. Stop it with Control C.

This preview displays the interface. Chat, account changes, and payments are disabled. It clears inherited environment variables, blocks outgoing connections and POST requests, and binds only to loopback. It does not read production secrets or connect to customer data.

Run Python regression tests with `cd kishin-ai && ../.venv312/bin/python -m unittest discover`.

Run `DatabaseTests.command` from the repository root for the eight SQL suites. They use a disposable embedded PostgreSQL database with synthetic users. The separate test package pins PGlite and its lockfile. See database-tests/README.md for setup and limitations. No migrations or test data are applied to Supabase by this runner.
