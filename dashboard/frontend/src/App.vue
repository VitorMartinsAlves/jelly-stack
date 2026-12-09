<script setup lang="ts">
import { onMounted, onUnmounted, watchEffect, watch } from 'vue'
import { useDashboard } from './store'
import OverviewMetrics from './components/OverviewMetrics.vue'
import ServicesPanel from './components/ServicesPanel.vue'
import StoragePanel from './components/StoragePanel.vue'
import DownloadsPanel from './components/DownloadsPanel.vue'
import AlertsPanel from './components/AlertsPanel.vue'
import { useAuth } from './auth'
import AuthGate from './components/AuthGate.vue'
import AdminPanel from './components/AdminPanel.vue'
const store = useDashboard()
const auth = useAuth()
const sections = ['overview','services','storage','downloads','alerts'] as const
let timer: number | undefined
watchEffect(() => { document.documentElement.lang = store.locale; document.title = 'Jelly Stack · Control Center' })
watch(() => auth.allowed, allowed => { if (allowed) void store.refresh(); else store.reset() })
async function poll() { await auth.check(); if (auth.allowed && !store.loading) void store.refresh() }
onMounted(() => { void poll(); timer = window.setInterval(() => { if (!auth.busy) void poll() },15000) })
onUnmounted(() => { window.clearInterval(timer); store.stop() })
</script>
<template>
  <AuthGate v-if="!auth.allowed" />
  <template v-else>
  <a class="skip-link" href="#overview">{{ store.t('overview') }}</a>
  <div class="shell">
    <aside class="sidebar">
      <a class="brand" href="#overview"><span class="mark">J</span><span>Jelly<span class="accent">Stack</span><small>CONTROL CENTER</small></span></a>
      <nav aria-label="Sections"><a v-for="section in sections" :key="section" :href="'#' + section">{{ store.t(section) }}</a></nav>
      <div class="sidebar-foot"><span class="dot"></span> {{ store.t('local') }}</div>
    </aside>
    <main>
      <header class="top"><div><div class="eyebrow">JELLY STACK / CONTROL CENTER</div><h1 id="overview">{{ store.t('overview') }}</h1><p>{{ store.t('intro') }}</p></div>
        <div class="controls"><select id="locale" v-model="store.locale" aria-label="Idioma / Language"><option value="pt-BR">Português</option><option value="en">English</option></select><button id="refresh" class="font-semibold transition-colors" type="button" :disabled="store.loading" @click="store.refresh()">{{ store.t('refresh') }}</button><button v-if="auth.access?.authenticated" :disabled="auth.busy" @click="auth.logout()">{{ store.t('signOut') }}</button></div>
      </header>
      <OverviewMetrics/><ServicesPanel/><StoragePanel/><DownloadsPanel/><AlertsPanel/><AdminPanel v-if="auth.access?.admin_enabled && auth.access.authenticated"/>
      <footer>{{ store.t('footer') }}</footer>
    </main>
  </div>
  </template>
</template>
