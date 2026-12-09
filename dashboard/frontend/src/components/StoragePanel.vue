<script setup lang="ts">
import { computed } from 'vue'
import { useDashboard } from '../store'
const store = useDashboard()
const storage = computed(() => store.snapshot?.storage)
</script>
<template>
  <section id="storage">
    <div class="section-head"><div><div class="eyebrow">02 / STORAGE</div><h2>{{ store.t('storage') }}</h2></div></div>
    <div class="disk-grid" id="disk-grid">
      <article v-for="row in storage?.filesystems ?? []" :key="row.id" class="disk">
        <small>{{ store.t('filesystem') }} {{ row.id }}</small><strong>{{ store.gib(row.free) }} / {{ store.gib(row.total) }}</strong>
        <div class="bar"><progress :value="Math.max(0, Math.min(100, row.used_percent))" max="100" :aria-label="store.t('storage')"></progress></div>
        <small>{{ store.percent(row.used_percent) }} · {{ store.value(row.mounts) }} {{ store.t('mounts') }}</small>
      </article>
      <div v-if="!storage?.filesystems.length" class="empty">{{ store.t('noData') }}</div>
    </div>
    <p v-if="storage" class="muted" id="storage-note">{{ storage.same_device_candidate ? store.t('same') : store.t('separate') }} {{ store.t('missingMounts') }}: {{ store.value(storage.unavailable_mounts) }}</p>
  </section>
</template>
