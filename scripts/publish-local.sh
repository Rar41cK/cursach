#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
prefix=${1:?Pass the local registry prefix, e.g. localhost:5001}
version=${2:?Pass a unique version tag}
for name in backend web; do
  image="$prefix/helpdesk-$name:$version"
  if [[ $name == backend ]]; then
    docker build --build-arg "VERSION=$version" -t "$image" ./backend
  else
    docker build -t "$image" ./web
  fi
  docker push "$image"
done
