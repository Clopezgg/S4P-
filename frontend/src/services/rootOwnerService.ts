import { apiFetch } from './httpClient'

export interface RootOwnerStatus {
  pinConfigured: boolean
  authorized: boolean
  authorizedUntil: string | null
  lockedUntil: string | null
}

export const rootOwnerService = {
  status: () => apiFetch<RootOwnerStatus>('/root-owner/status'),
  configurePin: (currentPassword: string, pin: string) => apiFetch<RootOwnerStatus>('/root-owner/pin', { method: 'PUT', body: JSON.stringify({ currentPassword, pin }) }),
  authorize: (pin: string) => apiFetch<RootOwnerStatus>('/root-owner/authorize', { method: 'POST', body: JSON.stringify({ pin }) }),
  revoke: () => apiFetch<RootOwnerStatus>('/root-owner/revoke', { method: 'POST' }),
}
