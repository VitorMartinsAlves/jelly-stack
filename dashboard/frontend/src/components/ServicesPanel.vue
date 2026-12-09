<script setup lang="ts">
import { useDashboard } from '../store'
const store = useDashboard()
function serviceUrl(port: number) {
  const url = new URL(location.href)
  url.protocol = 'http:'; url.port = String(port); url.pathname = '/'; url.search = ''; url.hash = ''
  return url.href
}
</script>
<template>
  <section id="services">
    <div class="section-head"><div><div class="eyebrow">01 / SERVICES</div><h2>{{ store.t('services') }}</h2></div><span role="status" id="service-status">{{ store.servicesFailed ? store.t('statusError') : store.services ? store.t('statusUpdated') : '' }}</span></div>
    <div class="service-grid" id="service-grid">
      <component v-for="item in store.services ?? []" :key="item.name" :is="item.port ? 'a' : 'div'" class="service" :href="item.port ? serviceUrl(item.port) : undefined" :target="item.port ? '_blank' : undefined" :rel="item.port ? 'noopener noreferrer' : undefined">
        <strong>{{ item.name }}</strong><small :class="store.servicesFailed ? '' : item.available ? 'up' : 'down'">{{ store.servicesFailed ? store.t('unavailable') : item.available ? store.t('up') : store.t('down') }} · {{ item.port ?? store.t('internal') }}</small>
      </component>
    </div>
    <p v-if="!store.services?.length" class="empty">{{ store.loading ? store.t('loading') : store.t('noData') }}</p>
  </section>
</template>
