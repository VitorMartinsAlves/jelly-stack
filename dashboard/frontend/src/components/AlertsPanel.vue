<script setup lang="ts">
import { useDashboard } from '../store'
import type { Alert } from '../types'
const store = useDashboard()
const keys: Alert[] = ['storage','indexers','downloads','applications']
</script>
<template>
  <section id="alerts">
    <div class="section-head"><div><div class="eyebrow">04 / ALERTS</div><h2>{{ store.t('alerts') }}</h2></div></div>
    <div class="alert-grid" id="alert-grid">
      <div v-for="key in keys" :key="key" class="alert" :class="{warn: (store.snapshot?.alerts[key] ?? 0) > 0}"><small>{{ store.t(key) }}</small><strong>{{ store.value(store.snapshot?.alerts[key]) }}</strong></div>
    </div>
    <p class="muted">{{ store.t('note') }}</p>
  </section>
</template>
