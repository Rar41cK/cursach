#!/usr/bin/env bash
set -euo pipefail
cluster=${1:-helpdesk-course}
registry=helpdesk-course-kind-registry
port=${REGISTRY_PORT:-5001}
kind_bin=${KIND_BIN:-kind}
nodes=$("$kind_bin" get nodes --name "$cluster")
[[ -n $nodes ]]
if docker container inspect "$registry" >/dev/null 2>&1; then
  docker start "$registry" >/dev/null
else
  docker run -d --name "$registry" -p "127.0.0.1:$port:5000" registry:2 >/dev/null
fi
if [[ $(docker inspect -f '{{json .NetworkSettings.Networks.kind}}' "$registry") == null ]]; then
  docker network connect kind "$registry"
fi
while IFS= read -r node; do
  dir="/etc/containerd/certs.d/localhost:$port"
  docker exec "$node" mkdir -p "$dir"
  printf '[host."http://%s:5000"]\n' "$registry" | docker exec -i "$node" cp /dev/stdin "$dir/hosts.toml"
done <<< "$nodes"
printf 'localhost:%s\n' "$port"
