#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
prefix=${1:?Pass the local registry prefix, e.g. localhost:5001}
version=${2:?Pass a unique version tag}
for name in backend web; do
  image="$prefix/helpdesk-$name:$version"
  args=()
  if [[ $name == backend ]]; then args=(--build-arg "VERSION=$version"); fi
  docker build "${args[@]}" -t "$image" "./$name"
  docker push "$image"
done
