#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${KUBECONFIG:?Point KUBECONFIG at the dedicated classroom cluster}"
: "${KUBE_CONTEXT:?Set KUBE_CONTEXT, e.g. kind-helpdesk-course}"
k=(kubectl --context "$KUBE_CONTEXT")
./scripts/init-env.sh
"${k[@]}" create namespace helpdesk --dry-run=client -o yaml | "${k[@]}" apply -f -
if ! "${k[@]}" -n helpdesk get secret helpdesk-config >/dev/null 2>&1; then
  "${k[@]}" -n helpdesk create secret generic helpdesk-config --from-env-file=.env
fi
