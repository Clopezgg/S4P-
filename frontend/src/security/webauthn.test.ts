import { afterEach, describe, expect, it, vi } from 'vitest'
import { createPasskey, getPasskey } from './webauthn'

const b64 = (value: string) => btoa(value).replace(/=+$/, '')

describe('WebAuthn browser ceremonies', () => {
  afterEach(() => vi.restoreAllMocks())

  it('converts registration options and serializes the attestation', async () => {
    vi.stubGlobal('isSecureContext', true)
    const create = vi.fn().mockResolvedValue({
      id: 'credential',
      rawId: new TextEncoder().encode('credential').buffer,
      type: 'public-key',
      authenticatorAttachment: 'platform',
      getClientExtensionResults: () => ({}),
      response: {
        clientDataJSON: new Uint8Array([1]).buffer,
        attestationObject: new Uint8Array([2]).buffer,
        getTransports: () => ['internal'],
      },
    })
    vi.stubGlobal('navigator', { ...navigator, onLine: true, credentials: { create } })
    const credential = await createPasskey({
      challenge: b64('challenge'),
      rp: { id: 'localhost', name: 'S4P' },
      user: { id: b64('user'), name: 'root@example.com', displayName: 'Root' },
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }],
    })
    expect(create.mock.calls[0][0].publicKey.challenge).toBeInstanceOf(ArrayBuffer)
    expect(credential.rawId).toBe('Y3JlZGVudGlhbA')
    expect(credential.response.transports).toEqual(['internal'])
  })

  it('converts authentication options and serializes the assertion', async () => {
    vi.stubGlobal('isSecureContext', true)
    const get = vi.fn().mockResolvedValue({
      id: 'credential',
      rawId: new TextEncoder().encode('credential').buffer,
      type: 'public-key',
      authenticatorAttachment: 'platform',
      getClientExtensionResults: () => ({}),
      response: {
        clientDataJSON: new Uint8Array([1]).buffer,
        authenticatorData: new Uint8Array([2]).buffer,
        signature: new Uint8Array([3]).buffer,
        userHandle: null,
      },
    })
    vi.stubGlobal('navigator', { ...navigator, onLine: true, credentials: { get } })
    const credential = await getPasskey({
      challenge: b64('challenge'),
      rpId: 'localhost',
      allowCredentials: [{ id: b64('credential'), type: 'public-key' }],
    })
    expect(get.mock.calls[0][0].publicKey.allowCredentials[0].id).toBeInstanceOf(ArrayBuffer)
    expect(credential.response.userHandle).toBeNull()
  })
})
