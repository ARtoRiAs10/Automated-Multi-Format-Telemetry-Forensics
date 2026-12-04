{{- define "uav-fleet.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "uav-fleet.fullname" -}}
{{- printf "%s-%s" .Release.Name (include "uav-fleet.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "uav-fleet.labels" -}}
app.kubernetes.io/name: {{ include "uav-fleet.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{- define "uav-fleet.selectorLabels" -}}
app.kubernetes.io/name: {{ include "uav-fleet.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}