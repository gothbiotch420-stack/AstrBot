#!/bin/zsh
cd "${0:A:h}" || exit 1
kishin_node="$PWD/../work/node-v24.24.0-darwin-arm64/bin/node"
if [[ ! -x "$kishin_node" ]]; then
  kishin_node="$(command -v node)"
fi
if [[ ! -x "$kishin_node" ]]; then
  print 'Node.js is required to run the database tests.'
  exit 1
fi
"$kishin_node" --test kishin-ai/database-tests/test-square-wallet.mjs || exit $?
exec "$kishin_node" kishin-ai/database-tests/run.mjs
