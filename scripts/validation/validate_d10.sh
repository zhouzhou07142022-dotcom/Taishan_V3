#!/usr/bin/env bash

set -e
set -o pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

cd "$ROOT"

echo "========== ENVIRONMENT =========="

node --version
npm --version
python3 --version

echo "========== SOURCE SYNTAX =========="

find src tests -type f \( \
  -name '*.js' -o \
  -name '*.mjs' \
\) -print0 | while IFS= read -r -d '' FILE; do

    node --check "$FILE"

    echo "PASS: $FILE"

done

node --check vite.config.mjs

python3 -m py_compile \
  scripts/integration/build_d10_dataset.py \
  scripts/integration/build_d10_runtime.py

echo "========== DATABASE REPRODUCIBILITY =========="

python3 scripts/integration/build_d10_dataset.py
python3 scripts/integration/build_d10_runtime.py

echo "========== PERSISTENT TEST SUITE =========="

node --test tests/*.test.mjs

echo "========== ORIGINAL PRODUCTION BUILD =========="

npm run build

echo "========== EXPLORER INDEPENDENT BUILD =========="

node --input-type=module <<'JS'
import { build } from 'vite';
import path from 'node:path';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';

const output = path.resolve(
  'local_resources/d10/validation/explorer-build'
);

await build({

  configFile: false,

  publicDir: false,

  logLevel: 'info',

  build: {

    outDir: output,

    emptyOutDir: true,

    rollupOptions: {

      input: path.resolve('explore.html')

    }

  }

});

const html = await fs.readFile(

  path.join(output, 'explore.html'),

  'utf8'

);

assert.ok(html.includes('泰山印记'));

const assets = await fs.readdir(
  path.join(output, 'assets')
);

assert.ok(assets.some(name => name.endsWith('.js')));
assert.ok(assets.some(name => name.endsWith('.css')));

console.log('Explorer independent build: PASS');
console.log('Generated assets:', assets);

JS

echo "========== RELEASE ISOLATION =========="

python3 - <<'PY'
from pathlib import Path

production = Path("dist")

explorer = Path(
    "local_resources/d10/validation/explorer-build"
)

assert (production / "index.html").is_file()
assert (explorer / "explore.html").is_file()

assert not (production / "explore.html").exists()
assert not (production / "d10-test.html").exists()

for directory in [production, explorer]:

    for name in [
        "inscriptions.json",
        "sites.json",
        "sites.geojson",
        "culture.json",
        "extant_candidates.json",
        "media_manifest.json",
        "themes.json",
        "location_quality.json"
    ]:

        assert not list(directory.rglob(name)), (
            f"Unexpected resource: {directory}/{name}"
        )

print("Production and preview isolation: PASS")
PY

echo "========== GIT DIFF CHECK =========="

git diff --check

echo "========== D10 PREMAP VALIDATION PASS =========="
