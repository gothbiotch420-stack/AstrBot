#!/bin/zsh
cd "${0:A:h}" || exit 1
kishin_python="$PWD/.venv312/bin/python"
if [[ ! -x "$kishin_python" ]]; then
  kishin_python="$(command -v python3)"
fi
exec "$kishin_python" kishin-ai/database-tests/native-postgres.py --pg-bin "$PWD/../work/postgres17/Postgres.app/Contents/Versions/17/bin" "$@"
