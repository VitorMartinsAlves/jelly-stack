<script setup lang="ts">
import { useDashboard } from '../store'
import type { QueueField } from '../types'
import type { Message } from '../i18n'
const store = useDashboard()
const apps = ['radarr','sonarr'] as const
const columns: {key: QueueField; label: Message}[] = [
  {key:'total',label:'queue'}, {key:'warning_or_error',label:'warnings'}, {key:'reported_stalled',label:'stalled'},
  {key:'waiting_or_paused',label:'waiting'}, {key:'import_blocked',label:'importBlocked'}, {key:'no_progress_30m',label:'noProgress'}
]
function cell(app: typeof apps[number], field: QueueField) {
  const q = store.snapshot?.applications[app]?.queue
  const v = store.value(q?.[field])
  return field === 'total' && typeof q?.sampled === 'number' ? v + ' (' + store.value(q.sampled) + ' ' + store.t('sample') + ')' : v
}
</script>
<template>
  <section id="downloads">
    <div class="section-head"><div><div class="eyebrow">03 / QUEUE</div><h2>{{ store.t('downloads') }}</h2></div></div>
    <div class="table-wrap" tabindex="0" :aria-label="store.t('downloads')"><table><thead><tr><th scope="col">{{ store.t('application') }}</th><th v-for="column in columns" :key="column.key" scope="col">{{ store.t(column.label) }}</th></tr></thead>
      <tbody id="queue-body"><tr v-for="app in apps" :key="app"><td>{{ app === 'radarr' ? 'Radarr' : 'Sonarr' }}</td><td v-for="column in columns" :key="column.key">{{ cell(app,column.key) }}</td></tr></tbody></table></div>
    <p class="muted">{{ store.t('queueNote') }}</p>
    <div class="disk-grid"><article v-for="(row,name) in store.snapshot?.clients" :key="name" class="disk"><strong>{{ name }}</strong><p v-if="row.unavailable">{{ store.t('unavailable') }}</p><p v-else>{{ store.t('queue') }}: {{ store.value(row.total) }} · {{ store.t('stalled') }}: {{ store.value(row.stalled) }} · {{ store.t('waiting') }}: {{ store.value(row.paused) }} · Errors: {{ store.value(row.errors) }}</p></article></div>
    <h3>Log diagnostics / Diagnóstico de logs (10 min)</h3>
    <div class="disk-grid"><article v-for="(row,name) in store.snapshot?.logs" :key="name" class="disk"><strong>{{ name }}</strong><p v-if="row.unavailable">{{ store.t('unavailable') }}</p><p v-else>Lines: {{ store.value(row.sampled_lines) }} · Errors: {{ store.value(row.errors) }} · {{ store.t('warnings') }}: {{ store.value(row.warnings) }}</p></article></div>
  </section>
</template>
