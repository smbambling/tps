{{- define "tps.name" -}}
{{- .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "tps.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "tps.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
app.kubernetes.io/name: {{ include "tps.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{/* Selector labels for one component: (dict "ctx" $ "component" "backend") */}}
{{- define "tps.selectorLabels" -}}
app.kubernetes.io/name: {{ include "tps.name" .ctx }}
app.kubernetes.io/instance: {{ .ctx.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{/* An image reference: (dict "ctx" $ "image" .Values.backend.image) */}}
{{- define "tps.image" -}}
{{- printf "%s:%s" .image.repository (default .ctx.Chart.AppVersion .image.tag) -}}
{{- end -}}

{{/* The database Secret's name; the release fails without it. */}}
{{- define "tps.databaseSecret" -}}
{{- required "database.existingSecret is required: create a Secret with the key DATABASE_URL (postgresql+psycopg://user:password@host:5432/tps) and set database.existingSecret to its name. See docs/DEPLOY.md." .Values.database.existingSecret -}}
{{- end -}}

{{- define "tps.databaseEnv" -}}
- name: DATABASE_URL
  valueFrom:
    secretKeyRef:
      name: {{ include "tps.databaseSecret" . }}
      key: {{ .Values.database.key }}
{{- end -}}

{{/* The backend's Settings from values, as ConfigMap data. */}}
{{- define "tps.configData" -}}
{{- $keys := dict
  "gitlabUrl" "GITLAB_URL"
  "evidenceTimeoutSeconds" "EVIDENCE_TIMEOUT_SECONDS"
  "evidenceConcurrency" "EVIDENCE_CONCURRENCY"
  "evidencePerHostConcurrency" "EVIDENCE_PER_HOST_CONCURRENCY"
  "evidenceRetries" "EVIDENCE_RETRIES"
  "evidenceDockerhubReserve" "EVIDENCE_DOCKERHUB_RESERVE"
  "nvdTimeoutSeconds" "NVD_TIMEOUT_SECONDS" -}}
{{- range $name, $env := $keys }}
{{- $value := index $.Values.config $name }}
{{- if not (kindIs "invalid" $value) }}
{{ printf "%s: %s" $env ($value | toString | quote) }}
{{- end }}
{{- end }}
{{- end -}}
