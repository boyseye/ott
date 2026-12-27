#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
  echo "Usage: scripts/deploy.sh COMMIT_SHA PATH_TO_ott-images.tar.gz" >&2
  exit 2
fi
revision=$1
archive=$2
case "$revision" in *[!0-9a-f]*|'') exit 2 ;; esac
[ "${#revision}" -eq 40 ] || exit 2
[ -r "$archive" ] || { echo "Cannot read image archive" >&2; exit 1; }
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
expected=$(git -C "$root" rev-parse HEAD)
[ "$expected" = "$revision" ] || { echo "Check out the release commit before deployment" >&2; exit 1; }

docker load --input "$archive"
for service in web collector; do
  docker image inspect "ott-$service:$revision" >/dev/null
done
export OTT_REVISION="$revision"
docker compose --project-name ott --file "$root/compose.yaml" up -d --no-build --pull never --wait
actual=$(mktemp)
trap 'rm -f "$actual"' EXIT
for origin in "http://127.0.0.1:${OTT_PORT:-8080}" "https://ott.lakeview.ai.kr"; do
  for asset in index.html app.js registry.js rank.js style.css posters.json; do
    curl --fail --silent --show-error --max-time 10 --retry 3 "$origin/$asset?release=$revision" -o "$actual"
    cmp "$root/site/$asset" "$actual" || { echo "Unexpected release at $origin/$asset" >&2; exit 1; }
  done
  for asset in subtitle-recommendations.txt subtitle-totals.txt; do
    if [ -f "$root/site/$asset" ]; then
      curl --fail --silent --show-error --max-time 10 --retry 3 "$origin/$asset?release=$revision" -o "$actual"
      cmp "$root/site/$asset" "$actual"
    fi
  done
done
echo "Verified $revision at https://ott.lakeview.ai.kr/"
