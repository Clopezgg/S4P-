import { apiFetch } from './httpClient'

export interface RootOwnerStatus {
  pinConfigured: boolean
  authorized: boolean
  authorizedUntil: string | null
  lockedUntil: string | null
  mfaConfigured: boolean
}

export interface RootMfaSetup {
  secret: string
  provisioningUri: string
}

export const rootOwnerService = {
  status: () => apiFetch<RootOwnerStatus>('/root-owner/status'),
  configurePin: (currentPassword: string, pin: string) => apiFetch<RootOwnerStatus>('/root-owner/pin', { method: 'PUT', body: JSON.stringify({ currentPassword, pin }) }),
  authorize: (pin: string, totpCode?: string) => apiFetch<RootOwnerStatus>('/root-owner/authorize', { method: 'POST', body: JSON.stringify({ pin, totpCode: totpCode || null }) }),
  beginMfa: (currentPassword: string) => apiFetch<RootMfaSetup>('/root-owner/mfa/begin', { method: 'POST', body: JSON.stringify({ currentPassword }) }),
  confirmMfa: (code: string) => apiFetch<RootOwnerStatus>('/root-owner/mfa/confirm', { method: 'POST', body: JSON.stringify({ code }) }),
  disableMfa: (currentPassword: string, code: string) => apiFetch<RootOwnerStatus>('/root-owner/mfa', { method: 'DELETE', body: JSON.stringify({ currentPassword, code }) }),
  revoke: () => apiFetch<RootOwnerStatus>('/root-owner/revoke', { method: 'POST' }),
}
