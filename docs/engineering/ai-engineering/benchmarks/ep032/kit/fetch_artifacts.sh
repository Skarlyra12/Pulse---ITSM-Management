#!/bin/sh
# EP-03.2: fetch and verify the semantic experiment's pinned artifacts (embeddings-lock.json)
# into dist/ep032/ (git-ignored). Run from the repository root. Downloads only: PyPI wheels and
# the public model files at a pinned revision. Sends no repository content anywhere. Fails on
# any hash mismatch. pip is not used: in the sandbox it cannot read its CA bundle (*.pem deny).
set -eu
LOCK=docs/engineering/ai-engineering/benchmarks/ep032/kit/embeddings-lock.json
D=dist/ep032
mkdir -p "$D/wheels" "$D/site" "$D/src" "$D/model"
/usr/bin/python3 -I -c "import json,sys; [print(p['url'], p['file'], p['sha256'], p['name']) for p in json.load(open(sys.argv[1]))['packages']]" "$LOCK" |
while read -r url file sha name; do
  curl -sSfL -o "$D/wheels/$file" "$url"
  echo "$sha  $D/wheels/$file" | shasum -a 256 -c -
  if [ "$name" = model2vec ]; then target="$D/src"; else target="$D/site"; fi
  /usr/bin/python3 -I -m zipfile -e "$D/wheels/$file" "$target"
done
REV=$(/usr/bin/python3 -I -c "import json,sys; print(json.load(open(sys.argv[1]))['model']['revision'])" "$LOCK")
for f in config.json tokenizer.json model.safetensors; do
  curl -sSfL -o "$D/model/$f" "https://huggingface.co/minishlab/potion-base-8M/resolve/$REV/$f"
done
echo "f65d0f325faadc1e121c319e2faa41170d3fa07d8c89abd48ca5358d9a223de2  $D/model/model.safetensors" | shasum -a 256 -c -
test "$(git hash-object --no-filters "$D/model/config.json")" = 7df26884a1aaaefbd7a30b37c32a25477cfb4c0e
test "$(git hash-object --no-filters "$D/model/tokenizer.json")" = 3e511f68ccf95c33b9ffd214a94c6d25bdb3034f
echo "artifacts verified"
