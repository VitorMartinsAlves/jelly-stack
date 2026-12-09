import type { Service, Overview, Snapshot } from './types'

const record = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
const numeric = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)

export function parseServices(value: unknown): Service[] {
  if (!Array.isArray(value) || !value.every(item => record(item) && typeof item.name === 'string'
    && typeof item.available === 'boolean' && (item.port === null || (Number.isInteger(item.port) && numeric(item.port) && item.port >= 1 && item.port <= 65535)))) {
    throw new Error('Invalid service status')
  }
  return value.map(item => ({ name: item.name, port: item.port, available: item.available }))
}
export function parseOverview(value: unknown): Overview {
  if (!record(value) || typeof value.available !== 'boolean' || typeof value.stale !== 'boolean') throw new Error('Invalid overview')
  if (!value.available) return { available: false, stale: true, snapshot: null }
  const s = value.snapshot
  if (!record(s) || s.schema !== 1 || !numeric(s.generated_at) || !record(s.host)
      || !record(s.storage) || !record(s.applications) || !record(s.alerts)) throw new Error('Invalid snapshot')
  const storage = s.storage
  if (!Array.isArray(storage.filesystems) || !storage.filesystems.every(row => record(row) &&
      ['id','total','free','mounts','used_percent'].every(key => numeric(row[key])))
      || typeof storage.same_device_candidate !== 'boolean' || !numeric(storage.unavailable_mounts)) throw new Error('Invalid storage')
  return { available: true, stale: value.stale, snapshot: s as unknown as Snapshot }
}

async function get(path: '/api/status' | '/api/overview', signal: AbortSignal) {
  const response = await fetch(path, { cache: 'no-store', credentials: 'same-origin', signal })
  if (!response.ok && !(path === '/api/overview' && response.status === 503)) throw new Error('HTTP status unavailable')
  return response.json() as Promise<unknown>
}
export async function fetchServices(signal: AbortSignal) { return parseServices(await get('/api/status', signal)) }
export async function fetchOverview(signal: AbortSignal) { return parseOverview(await get('/api/overview', signal)) }
