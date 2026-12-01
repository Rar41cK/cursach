#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${KUBECONFIG:?Set the path to the classroom kubeconfig}"
: "${KUBE_CONTEXT:?Set the classroom Kubernetes context}"
port=${CHECK_PORT:-18082}
kubectl --context "$KUBE_CONTEXT" -n helpdesk port-forward --address 127.0.0.1 svc/web "$port:8080" >/dev/null &
forward=$!
trap 'kill "$forward" 2>/dev/null || true' EXIT
version=${1:?Pass the expected APP_VERSION}
shift
python3 tests/smoke.py --url "http://127.0.0.1:$port" --version "$version" "$@"
