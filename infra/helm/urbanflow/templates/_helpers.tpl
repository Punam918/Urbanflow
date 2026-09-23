{{- define "urbanflow.name" -}}urbanflow{{- end }}
{{- define "urbanflow.labels" -}}
app.kubernetes.io/name: {{ include "urbanflow.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}
