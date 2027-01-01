#!/bin/sh
# Writes the /api proxy when API_UPSTREAM is set (e.g. http://backend-prod:8000); otherwise an
# /api that answers 404, so nginx starts without a backend hostname to resolve.
set -eu
out=/tmp/api-proxy.inc  # /tmp: the root filesystem may be read-only (the Helm chart)
if [ -n "${API_UPSTREAM:-}" ]; then
  cat > "$out" <<CONF
location /api/ {
  proxy_pass ${API_UPSTREAM};
  proxy_set_header Host \$host;
  proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
  proxy_set_header X-Forwarded-Proto \$scheme;
  # Refresh evidence and Refresh vulnerabilities answer after minutes (NVD: 5 requests / 30 s).
  proxy_read_timeout 900s;
  client_max_body_size 50m;
}
location = /health {
  proxy_pass ${API_UPSTREAM};
}
CONF
  echo "05-api-proxy.sh: /api goes to ${API_UPSTREAM}"
else
  # The Ingress routes /api; should it reach nginx anyway, answer 404 rather than the app.
  printf 'location /api/ {\n  return 404;\n}\n' > "$out"
fi
