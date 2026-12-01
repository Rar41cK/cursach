#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${KUBECONFIG:?Point KUBECONFIG at the dedicated classroom cluster}"
: "${KUBE_CONTEXT:?Set KUBE_CONTEXT, e.g. kind-helpdesk-course}"
web_image=${1:-helpdesk-web:local}
backend_image=${2:-helpdesk-backend:local}
for image in "$web_image" "$backend_image"; do
  [[ $image =~ ^[a-zA-Z0-9._:/-]+$ && ${image##*/} == *:* ]] || exit 2
done
k=(kubectl --context "$KUBE_CONTEXT")
"${k[@]}" create namespace helpdesk --dry-run=client -o yaml | "${k[@]}" apply -f -
"${k[@]}" -n helpdesk get secret helpdesk-config >/dev/null
staging=$(mktemp -d)
trap 'rm -rf "$staging"' EXIT
cp deploy/k8s/*.yaml "$staging/"
cat > "$staging/kustomization.yaml" <<YAML
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: helpdesk
resources: [storage.yaml, workloads.yaml, services.yaml]
images:
  - name: helpdesk-backend
    newName: ${backend_image%:*}
    newTag: "${backend_image##*:}"
  - name: helpdesk-web
    newName: ${web_image%:*}
    newTag: "${web_image##*:}"
YAML
"${k[@]}" apply -k "$staging"
"${k[@]}" -n helpdesk rollout status statefulset/db --timeout=180s
for name in api worker web redis; do
  "${k[@]}" -n helpdesk rollout status "deployment/$name" --timeout=180s
done
