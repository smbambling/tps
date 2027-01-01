# Deploying TPS to Kubernetes (D-97)

TPS runs from one Helm chart, `deploy/helm/tps/`: a backend Deployment (FastAPI, uvicorn), a frontend Deployment (the built site on unprivileged nginx), a migration Job, and an optional Ingress and NetworkPolicy. PostgreSQL 17 runs outside the chart. Development is unchanged (`docker compose up`).

## 1. Build and push both images
The chart runs the production images from `backend/Dockerfile` and `frontend/Dockerfile` (the same ones compose's `prod` profile runs). Tag both with the chart's `appVersion` (`deploy/helm/tps/Chart.yaml`) or pin tags in values.
```
REG=registry.example.internal/tps
docker build -t $REG/backend:0.1.0 backend
docker build -t $REG/frontend:0.1.0 frontend
docker push $REG/backend:0.1.0
docker push $REG/frontend:0.1.0
```
The frontend is built against the backend's API: one chart version pins a pair known to work together. A private registry needs `imagePullSecrets` in values.

## 2. The database
PostgreSQL 17 only. CloudNativePG is recommended (backups, failover, minor upgrades); a managed Postgres works the same way. With the CloudNativePG operator installed:
```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: tps-db
  namespace: tps
spec:
  instances: 3
  imageName: ghcr.io/cloudnative-pg/postgresql:17
  bootstrap:
    initdb:
      database: tps
      owner: tps
  storage:
    size: 10Gi
  # backup: configure barmanObjectStore or the Barman Cloud plugin for your object store
```
The operator creates the Service `tps-db-rw` (the primary) and the Secret `tps-db-app` (keys `username`, `password`, `host`, `port`, `dbname`, `uri`, ...).

## 3. The `DATABASE_URL` Secret
The chart reads one key, `DATABASE_URL`, from an existing Secret, and fails with a message if `database.existingSecret` is not set. The URL must use the psycopg driver: `postgresql+psycopg://`, not the `postgresql://` of CloudNativePG's `uri` key. Build it from the operator's Secret:
```
NS=tps
PW=$(kubectl -n $NS get secret tps-db-app -o jsonpath='{.data.password}' | base64 -d)
kubectl -n $NS create secret generic tps-database \
  --from-literal=DATABASE_URL="postgresql+psycopg://tps:${PW}@tps-db-rw:5432/tps"
```
A password with URL-special characters (`@ : / ? #`) must be percent-encoded. When the password rotates, recreate this Secret and restart the backend (`kubectl rollout restart deploy/tps-backend`).

Optional evidence tokens (raise GitHub's and GitLab's rate limits), either key may be left out:
```
kubectl -n $NS create secret generic tps-evidence \
  --from-literal=GITHUB_TOKEN=... --from-literal=GITLAB_TOKEN=...
```

## 4. Install
A minimal values file:
```yaml
database:
  existingSecret: tps-database
evidence:
  existingSecret: tps-evidence     # optional
backend:
  image:
    repository: registry.example.internal/tps/backend
frontend:
  image:
    repository: registry.example.internal/tps/frontend
ingress:
  enabled: true
  className: nginx
  host: tps.example.internal
  tls:
    enabled: true
    secretName: tps-tls
# config:                          # the backend's other Settings; unset keys keep the app default
#   gitlabUrl: https://gitlab.example.internal
```
```
helm install tps deploy/helm/tps -n tps -f my-values.yaml
```
`deploy/helm/tps/ci/full-values.yaml` shows every option in use. Before the Deployments are created or changed, the Job `tps-migrate` runs `alembic upgrade head` with the backend image. A failed migration fails the release and leaves the running pods as they were; a failed Job is kept for its logs:
```
kubectl -n tps logs job/tps-migrate
```

## 5. Upgrade, and rolling back one image
```
helm upgrade tps deploy/helm/tps -n tps -f my-values.yaml
```
Each Deployment has its own `image.tag` (default: the chart's `appVersion`), so setting only `backend.image.tag` rolls only the backend. To go back:
```
helm upgrade tps deploy/helm/tps -n tps -f my-values.yaml --set backend.image.tag=0.1.0   # one image
helm rollback tps <revision> -n tps                                                       # the whole release
```
Migrations only go forward. Rolling the backend back past a migration leaves the newer schema in place: check `backend/alembic/versions/` between the two tags first, and restore from a database backup if the older code cannot run on it.

A change to `config` rolls the backend pods (a checksum on the pod). A change to a Secret does not: restart the backend after one.

## 6. Long requests and uploads
Refresh evidence and Refresh vulnerabilities answer in one request after minutes (NVD allows 5 requests in 30 seconds), and uploads reach 50 MB. The default values set ingress-nginx's `proxy-read-timeout` / `proxy-send-timeout` to 900 seconds and `proxy-body-size` to 50m. For another controller, replace those annotations with its own (values.yaml lists Traefik, HAProxy and AWS ALB equivalents), and raise any load balancer's idle timeout in front of it.

## 7. Keep TPS internal until sign-in exists
TPS has no sign-in yet: everyone who reaches it edits as the same fixed local user (`auth.py`). Keep it on an internal network, or put an authenticating proxy in front of it (oauth2-proxy, or the Ingress controller's own auth, e.g. ingress-nginx's `auth-url` / `auth-signin` annotations). The chart enables none of this.

## 8. Outbound reads and the NetworkPolicy
The backend reads endoflife.date, GitHub, GitLab, Docker Hub and other registries, release-monitoring.org, Artifact Hub, NVD, CISA KEV and EPSS over HTTPS. TPS never calls the Kubernetes API (no ServiceAccount token is mounted).

`networkPolicy.enabled: true` (off by default) allows:
- backend and frontend: ingress only from `networkPolicy.ingressFrom` (default: the `ingress-nginx` namespace);
- backend: egress to DNS, the database (`databaseTo`, default the `tps-db` CloudNativePG pods, port 5432) and HTTPS outside the private ranges (`evidenceTo`, `evidencePorts`);
- the migration Job: DNS and the database only;
- the frontend: no egress.

A self-hosted GitLab on a private address needs its CIDR added to `evidenceTo`; an egress proxy, its address instead of `0.0.0.0/0`.

## 9. Checking the chart
```
scripts/helm_check.sh
```
Runs `helm lint --strict` and `helm template` on the default values and the full example, checks that a missing database Secret fails with its message, and validates the rendered manifests with kubeconform, all in containers (no Helm on the host, no cluster contacted). `OUT=<dir>` keeps the rendered manifests.

## Pod security
Both Deployments and the Job run as non-root (backend uid 10001, nginx uid 101), with a read-only root filesystem (an emptyDir on `/tmp`), no privilege escalation, all capabilities dropped and the RuntimeDefault seccomp profile. All of it is in values.
