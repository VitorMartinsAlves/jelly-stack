import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { detectLocale, messages } from './i18n'
import type { Locale, Message } from './i18n'
import type { Service, Overview } from './types'
import { fetchOverview, fetchServices } from './api'

export const useDashboard = defineStore('dashboard', () => {
  const locale = ref<Locale>(detectLocale())
  const services = ref<Service[] | null>(null)
  const overview = ref<Overview | null>(null)
  const servicesFailed = ref(false)
  const loading = ref(false)
  const snapshot = computed(() => overview.value?.available ? overview.value.snapshot : null)
  let generation = 0
  let active: AbortController | null = null
  function t(key: Message) { return messages[locale.value][key] }
  function value(v: unknown) { return typeof v === 'number' && Number.isFinite(v) ? v.toLocaleString(locale.value) : '—' }
  function gib(v: unknown) { return typeof v === 'number' && Number.isFinite(v) ? (v / 1073741824).toLocaleString(locale.value, { maximumFractionDigits: 1 }) + ' GiB' : '—' }
  function percent(v: unknown) { return typeof v === 'number' && Number.isFinite(v) ? value(v) + '%' : '—' }
  async function refresh() {
    const id = ++generation
    active?.abort()
    const controller = new AbortController()
    active = controller
    loading.value = true
    const timeout = window.setTimeout(() => controller.abort(), 10000)
    try {
      const [status, data] = await Promise.allSettled([fetchServices(controller.signal), fetchOverview(controller.signal)])
      if (id !== generation) return
      servicesFailed.value = status.status !== 'fulfilled'
      if (status.status === 'fulfilled') services.value = status.value
      if (data.status === 'fulfilled') overview.value = data.value
      else if (overview.value) overview.value = { ...overview.value, stale: true }
    } finally {
      window.clearTimeout(timeout)
      if (id === generation) { loading.value = false; active = null }
    }
  }
  function stop() { generation++; active?.abort(); active = null; loading.value = false }
  function reset() { stop(); services.value = null; overview.value = null; servicesFailed.value = false }
  return { locale, services, overview, servicesFailed, loading, snapshot, t, value, gib, percent, refresh, stop, reset }
})
