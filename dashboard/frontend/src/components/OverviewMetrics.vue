<script setup lang="ts">
import { computed } from 'vue'
import { useDashboard } from '../store'
import MetricCard from './MetricCard.vue'
const store = useDashboard()
const host = computed(() => store.snapshot?.host ?? {})
const disks = computed(() => store.snapshot?.storage.filesystems ?? [])
const memory = computed(() => typeof host.value.memory_total === 'number' && typeof host.value.memory_available === 'number' ? host.value.memory_total - host.value.memory_available : null)
</script>
<template>
  <div class="notice" :class="{warn: !store.snapshot || store.overview?.stale}" role="status" id="notice">
    <template v-if="store.snapshot">{{ store.overview?.stale ? store.t('stale') + ' · ' : '' }}{{ store.t('updated') }} {{ new Date(store.snapshot.generated_at * 1000).toLocaleString(store.locale) }}</template>
    <template v-else>{{ store.loading ? store.t('loading') : store.t('missing') }}</template>
  </div>
  <div class="metrics" id="metrics">
    <MetricCard :label="store.t('cpu')" :number="store.percent(host.cpu_percent)" :detail="store.value(host.logical_cpus) + ' ' + store.t('cores') + ' · ' + store.t('load') + ' ' + store.value(host.load_1m)" />
    <MetricCard :label="store.t('memory')" :number="store.gib(memory)" :detail="store.gib(host.memory_total)" />
    <MetricCard :label="store.t('disk')" :number="store.snapshot ? store.value(disks.length) : '—'" :detail="store.snapshot ? store.gib(disks.reduce((sum, row) => sum + row.free, 0)) + ' ' + store.t('free') : '—'" />
    <MetricCard :label="store.t('online')" :number="store.services && !store.servicesFailed ? store.services.filter(s => s.available).length + ' / ' + store.services.length : '—'" detail="HTTP" />
  </div>
</template>
