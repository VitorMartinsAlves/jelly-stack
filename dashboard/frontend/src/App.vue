<script setup lang="ts">
import { onMounted, onUnmounted, watchEffect } from 'vue'
import { useDashboard } from './store'
import OverviewMetrics from './components/OverviewMetrics.vue'
import ServicesPanel from './components/ServicesPanel.vue'
import StoragePanel from './components/StoragePanel.vue'
import DownloadsPanel from './components/DownloadsPanel.vue'
import AlertsPanel from './components/AlertsPanel.vue'
const store = useDashboard()
const sections = ['overview','services','storage','downloads','alerts'] as const
let timer: number | undefined
watchEffect(() => { document.documentElement.lang = store.locale; document.title = 'Jelly Stack · Control Center' })
onMounted(() => { void store.refresh(); timer = window.setInterval(() => { if (!store.loading) void store.refresh() },15000) })
onUnmounted(() => { window.clearInterval(timer); store.stop() })
</script>
<template>
  <a class="skip-link" href="#overview">{{ store.t('overview') }}</a>
  <div class="shell">
    <aside class="sidebar">
      <a class="brand" href="#overview"><span class="mark">J</span><span>Jelly<span class="accent">Stack</span><small>CONTROL CENTER</small></span></a>
      <nav aria-label="Sections"><a v-for="section in sections" :key="section" :href="'#' + section">{{ store.t(section) }}</a></nav>
      <div class="sidebar-foot"><span class="dot"></span> {{ store.t('local') }}</div>
    </aside>
    <main>
      <header class="top"><div><div class="eyebrow">JELLY STACK / CONTROL CENTER</div><h1 id="overview">{{ store.t('overview') }}</h1><p>{{ store.t('intro') }}</p></div>
        <div class="controls"><select id="locale" v-model="store.locale" aria-label="Idioma / Language"><option value="pt-BR">Português</option><option value="en">English</option></select><button id="refresh" class="font-semibold transition-colors" type="button" :disabled="store.loading" @click="store.refresh()">{{ store.t('refresh') }}</button></div>
      </header>
      <OverviewMetrics/><ServicesPanel/><StoragePanel/><DownloadsPanel/><AlertsPanel/>
      <footer>{{ store.t('footer') }}</footer>
    </main>
  </div>
</template>
