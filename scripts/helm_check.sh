#!/usr/bin/env bash
# Checks the Helm chart (D-97) in containers: no Helm on the host, no cluster contacted.
# helm lint and helm template against the default values and the full example
# (deploy/helm/tps/ci/full-values.yaml), then kubeconform on the rendered manifests.
# Rendered manifests are written to $OUT (default: a temp directory) for reading through.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
chart_dir="$root/deploy/helm"
out="${OUT:-$(mktemp -d)}"
helm_image="alpine/helm:3"
kubeconform_image="ghcr.io/yannh/kubeconform:latest"

helm() { docker run --rm -v "$chart_dir:/apps" -w /apps "$helm_image" "$@"; }

echo "== helm lint (no database Secret: must fail with a clear message)"
if helm template tps tps >/dev/null 2>"$out/missing.err"; then
  echo "FAIL: rendered without database.existingSecret" >&2
  exit 1
fi
grep -o 'database.existingSecret is required.*' "$out/missing.err"

echo "== helm lint (default values + database Secret)"
helm lint tps --strict --set database.existingSecret=tps-database
echo "== helm lint (full example)"
helm lint tps --strict -f tps/ci/full-values.yaml

echo "== helm template"
helm template tps tps --set database.existingSecret=tps-database >"$out/default.yaml"
helm template tps tps -f tps/ci/full-values.yaml >"$out/full.yaml"

echo "== kubeconform"
docker run --rm -v "$out:/out" "$kubeconform_image" -strict -summary \
  -kubernetes-version 1.30.0 /out/default.yaml /out/full.yaml

echo "Rendered manifests: $out"
