#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
net=helpdesk-course-swarm
manager=helpdesk-course-manager
worker1=helpdesk-course-worker-a
worker2=helpdesk-course-worker-b
registry=helpdesk-course-registry
sw() { docker exec -i "$manager" docker "$@"; }
node_up() {
  local name=$1
  shift
  if ! docker container inspect "$name" >/dev/null 2>&1; then
    docker run -d --privileged --network "$net" --name "$name" --hostname "$name" "$@" \
      --entrypoint dockerd docker:28-dind --host=unix:///var/run/docker.sock \
      --storage-driver=vfs --insecure-registry "$registry:5000" >/dev/null
  else
    docker start "$name" >/dev/null
  fi
  local attempt
  for attempt in {1..60}; do
    if docker exec "$name" docker info >/dev/null 2>&1; then return; fi
    sleep 1
  done
  docker logs "$name" >&2
  return 1
}
./scripts/init-env.sh
set -a
source .env
set +a
docker network inspect "$net" >/dev/null 2>&1 || docker network create "$net" >/dev/null
if docker container inspect "$registry" >/dev/null 2>&1; then
  docker start "$registry" >/dev/null
else
  docker run -d --name "$registry" --network "$net" registry:2 >/dev/null
fi
node_up "$manager" -p "127.0.0.1:${SWARM_PORT:-8081}:8080"
node_up "$worker1"
node_up "$worker2"
manager_ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$manager")
if [[ $(sw info --format '{{.Swarm.LocalNodeState}}') != active ]]; then
  sw swarm init --advertise-addr "$manager_ip" >/dev/null
fi
token=$(sw swarm join-token -q worker)
for node in "$worker1" "$worker2"; do
  if [[ $(docker exec "$node" docker info --format '{{.Swarm.LocalNodeState}}') != active ]]; then
    docker exec "$node" docker swarm join --token "$token" "$manager_ip:2377"
  fi
done
sw node update --label-add helpdesk-storage=true "$manager" >/dev/null
create_secret() {
  sw secret inspect "$1" >/dev/null 2>&1 || printf '%s' "$2" | sw secret create "$1" - >/dev/null
}
create_secret helpdesk-course-postgres "$POSTGRES_PASSWORD"
create_secret helpdesk-course-user "$USER_PASSWORD"
create_secret helpdesk-course-operator "$OPERATOR_PASSWORD"
tag=${APP_TAG:-local}
export WEB_IMAGE="$registry:5000/helpdesk-web:$tag"
export BACKEND_IMAGE="$registry:5000/helpdesk-backend:$tag"
export DB_IMAGE="$registry:5000/postgres:17-alpine"
export CACHE_IMAGE="$registry:5000/redis:7.4-alpine"
docker image save "helpdesk-web:$tag" "helpdesk-backend:$tag" postgres:17-alpine redis:7.4-alpine | sw image load
sw tag "helpdesk-web:$tag" "$WEB_IMAGE"
sw tag "helpdesk-backend:$tag" "$BACKEND_IMAGE"
sw tag postgres:17-alpine "$DB_IMAGE"
sw tag redis:7.4-alpine "$CACHE_IMAGE"
for image in "$WEB_IMAGE" "$BACKEND_IMAGE" "$DB_IMAGE" "$CACHE_IMAGE"; do sw push "$image"; done
docker exec -i -e WEB_IMAGE -e BACKEND_IMAGE -e DB_IMAGE -e CACHE_IMAGE "$manager" \
  docker stack deploy --detach=false -c - helpdesk < deploy/swarm.yaml
sw node ls
sw stack services helpdesk
