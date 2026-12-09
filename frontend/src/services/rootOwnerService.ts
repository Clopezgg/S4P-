import { apiFetch } from './httpClient'
import { createPasskey, getPasskey } from '../security/webauthn'

export interface RootOwnerStatus {
  pinConfigured: boolean
  authorized: boolean
  authorizedUntil: string | null
  lockedUntil: string | null
  mfaConfigured: boolean
  passkeyCount: number
}

export interface RootMfaSetup {
  secret: string
  provisioningUri: string
}

export interface RootPasskey {
  id: string
  name: string
  createdAt: string
  lastUsedAt: string | null
}

interface PasskeyOptions {
  challengeId: string
  publicKey: Record<string, unknown>
}

export const rootOwnerService = {
  status: () => apiFetch<RootOwnerStatus>('/root-owner/status'),
  configurePin: (currentPassword: string, pin: string) => apiFetch<RootOwnerStatus>('/root-owner/pin', { method: 'PUT', body: JSON.stringify({ currentPassword, pin }) }),
  authorize: (pin: string, totpCode?: string) => apiFetch<RootOwnerStatus>('/root-owner/authorize', { method: 'POST', body: JSON.stringify({ pin, totpCode: totpCode || null }) }),
  beginMfa: (currentPassword: string) => apiFetch<RootMfaSetup>('/root-owner/mfa/begin', { method: 'POST', body: JSON.stringify({ currentPassword }) }),
  confirmMfa: (code: string) => apiFetch<RootOwnerStatus>('/root-owner/mfa/confirm', { method: 'POST', body: JSON.stringify({ code }) }),
  disableMfa: (currentPassword: string, code: string) => apiFetch<RootOwnerStatus>('/root-owner/mfa', { method: 'DELETE', body: JSON.stringify({ currentPassword, code }) }),
  listPasskeys: () => apiFetch<RootPasskey[]>('/root-owner/passkeys'),
  registerPasskey: async (currentPassword: string, name: string) => {
    const options = await apiFetch<PasskeyOptions>('/root-owner/passkeys/registration/begin', { method: 'POST', body: JSON.stringify({ currentPassword, name }) })
    const credential = await createPasskey(options.publicKey)
    return apiFetch<RootOwnerStatus>('/root-owner/passkeys/registration/finish', { method: 'POST', body: JSON.stringify({ challengeId: options.challengeId, credential, name }) })
  },
  authorizeWithPasskey: async (pin: string) => {
    const options = await apiFetch<PasskeyOptions>('/root-owner/passkeys/authentication/begin', { method: 'POST', body: JSON.stringify({ pin }) })
    const credential = await getPasskey(options.publicKey)
    return apiFetch<RootOwnerStatus>('/root-owner/passkeys/authentication/finish', { method: 'POST', body: JSON.stringify({ challengeId: options.challengeId, credential }) })
  },
  deletePasskey: (id: string) => apiFetch<RootOwnerStatus>(`/root-owner/passkeys/${id}`, { method: 'DELETE' }),
  revoke: () => apiFetch<RootOwnerStatus>('/root-owner/revoke', { method: 'POST' }),
}
