export interface Service {
  name: string
  port: number | null
  available: boolean
}
export type QueueField = 'total' | 'sampled' | 'warning_or_error' | 'reported_stalled' | 'waiting_or_paused' | 'missing_eta' | 'import_blocked' | 'no_progress_30m'
export type Queue = Partial<Record<QueueField, number | null>>
export interface Filesystem {
  id: number
  total: number
  free: number
  mounts: number
  used_percent: number
}
export interface Host {
  cpu_percent?: number | null
  logical_cpus?: number | null
  memory_total?: number | null
  memory_available?: number | null
  load_1m?: number | null
}
export type Alert = 'storage' | 'indexers' | 'downloads' | 'applications'
export interface Snapshot {
  schema: 1
  generated_at: number
  host: Host
  storage: { filesystems: Filesystem[]; same_device_candidate: boolean; unavailable_mounts: number }
  applications: Partial<Record<'radarr' | 'sonarr' | 'prowlarr', { queue?: Queue; unavailable?: boolean }>>
  alerts: Partial<Record<Alert, number>>
  clients?: Record<string, {total?: number|null; stalled?: number|null; errors?: number|null; paused?: number|null; unavailable?: boolean}>
  logs?: Record<string, {sampled_lines?: number|null; errors?: number|null; warnings?: number|null; unavailable?: boolean}>
}
export interface Overview {
  available: boolean
  stale: boolean
  snapshot: Snapshot | null
}
