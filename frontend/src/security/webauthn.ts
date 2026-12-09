function decode(value: string): ArrayBuffer {
  const normalized = value.replace(/-/g, '+').replace(/_/g, '/')
  const bytes = Uint8Array.from(atob(normalized), character => character.charCodeAt(0))
  return bytes.buffer
}

function encode(value: ArrayBuffer | null): string | null {
  if (!value) return null
  const bytes = new Uint8Array(value)
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

export async function createPasskey(publicKey: Record<string, unknown>) {
  if (!window.isSecureContext || !navigator.credentials?.create) {
    throw new Error('Este navegador no permite crear passkeys en el contexto actual.')
  }
  const source = publicKey as unknown as PublicKeyCredentialCreationOptionsJSON
  const options = {
    ...source,
    challenge: decode(source.challenge),
    user: { ...source.user, id: decode(source.user.id) },
    excludeCredentials: source.excludeCredentials?.map(item => ({
      ...item,
      type: 'public-key' as const,
      id: decode(item.id),
      transports: item.transports as AuthenticatorTransport[] | undefined,
    })),
  } as unknown as PublicKeyCredentialCreationOptions
  const credential = await navigator.credentials.create({ publicKey: options }) as PublicKeyCredential | null
  if (!credential) throw new Error('El registro de la passkey fue cancelado.')
  const response = credential.response as AuthenticatorAttestationResponse
  return {
    id: credential.id,
    rawId: encode(credential.rawId),
    type: credential.type,
    authenticatorAttachment: credential.authenticatorAttachment,
    clientExtensionResults: credential.getClientExtensionResults(),
    response: {
      clientDataJSON: encode(response.clientDataJSON),
      attestationObject: encode(response.attestationObject),
      transports: response.getTransports?.() ?? [],
    },
  }
}

export async function getPasskey(publicKey: Record<string, unknown>) {
  if (!window.isSecureContext || !navigator.credentials?.get) {
    throw new Error('Este navegador no permite usar passkeys en el contexto actual.')
  }
  const source = publicKey as unknown as PublicKeyCredentialRequestOptionsJSON
  const options = {
    ...source,
    challenge: decode(source.challenge),
    allowCredentials: source.allowCredentials?.map(item => ({
      ...item,
      type: 'public-key' as const,
      id: decode(item.id),
      transports: item.transports as AuthenticatorTransport[] | undefined,
    })),
  } as unknown as PublicKeyCredentialRequestOptions
  const credential = await navigator.credentials.get({ publicKey: options }) as PublicKeyCredential | null
  if (!credential) throw new Error('La autenticación con passkey fue cancelada.')
  const response = credential.response as AuthenticatorAssertionResponse
  return {
    id: credential.id,
    rawId: encode(credential.rawId),
    type: credential.type,
    authenticatorAttachment: credential.authenticatorAttachment,
    clientExtensionResults: credential.getClientExtensionResults(),
    response: {
      clientDataJSON: encode(response.clientDataJSON),
      authenticatorData: encode(response.authenticatorData),
      signature: encode(response.signature),
      userHandle: encode(response.userHandle),
    },
  }
}
