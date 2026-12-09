import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, Input } from '../../design-system'
import { useAuth } from '../auth/auth-context'
import { rootOwnerService, type RootMfaSetup } from '../../services/rootOwnerService'

export function RootOwnerSecuritySettings() {
  const { user } = useAuth()
  const mayManage = (user?.permissions ?? []).includes('sys.root_owner:manage')
  const queryClient = useQueryClient()
  const [password, setPassword] = useState('')
  const [pin, setPin] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [mfaSetup, setMfaSetup] = useState<RootMfaSetup | null>(null)
  const query = useQuery({ queryKey: ['root-owner-status'], queryFn: rootOwnerService.status, enabled: mayManage })
  const refresh = (data: unknown) => { queryClient.setQueryData(['root-owner-status'], data); setPassword(''); setPin(''); setTotpCode('') }
  const configure = useMutation({ mutationFn: () => rootOwnerService.configurePin(password, pin), onSuccess: refresh })
  const authorize = useMutation({ mutationFn: () => rootOwnerService.authorize(pin, totpCode), onSuccess: refresh })
  const revoke = useMutation({ mutationFn: rootOwnerService.revoke, onSuccess: refresh })
  const beginMfa = useMutation({ mutationFn: () => rootOwnerService.beginMfa(password), onSuccess: (setup) => { setMfaSetup(setup); setPassword(''); setTotpCode('') } })
  const confirmMfa = useMutation({ mutationFn: () => rootOwnerService.confirmMfa(totpCode), onSuccess: (data) => { setMfaSetup(null); refresh(data) } })
  const disableMfa = useMutation({ mutationFn: () => rootOwnerService.disableMfa(password, totpCode), onSuccess: refresh })
  if (!mayManage) return null
  const active = query.data?.authorized ?? false
  const mfaConfigured = query.data?.mfaConfigured ?? false
  const codeInput = <Input label="Código de autenticación" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={totpCode} onChange={event => setTotpCode(event.target.value.replace(/\D/g, '').slice(0, 6))} />
  return <Card title="ROOT OWNER · Autorización sensible">
    <p>El PIN se almacena con Argon2. El segundo factor TOTP se cifra y cada código solo puede utilizarse una vez.</p>
    {query.data?.pinConfigured ? <>
      <p role="status">{active ? `Autorizado hasta ${new Date(query.data.authorizedUntil!).toLocaleTimeString()}` : 'Reautenticación requerida'} · MFA {mfaConfigured ? 'activo' : 'pendiente'}</p>
      <Input label="PIN maestro" type="password" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={pin} onChange={event => setPin(event.target.value.replace(/\D/g, '').slice(0, 6))} />
      {mfaConfigured ? codeInput : null}
      <Button loading={authorize.isPending} disabled={pin.length !== 6 || (mfaConfigured && totpCode.length !== 6)} onClick={() => authorize.mutate()}>Autorizar 10 minutos</Button>
      {active ? <Button variant="secondary" loading={revoke.isPending} onClick={() => revoke.mutate()}>Revocar ahora</Button> : null}
    </> : <>
      <Input label="Contraseña actual" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} />
      <Input label="Nuevo PIN maestro" type="password" inputMode="numeric" maxLength={6} value={pin} onChange={event => setPin(event.target.value.replace(/\D/g, '').slice(0, 6))} />
      <Button loading={configure.isPending} disabled={!password || pin.length !== 6} onClick={() => configure.mutate()}>Configurar PIN seguro</Button>
    </>}
    {active && !mfaConfigured && !mfaSetup ? <section>
      <h3>Activar segundo factor</h3>
      <Input label="Confirma tu contraseña" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} />
      <Button variant="secondary" loading={beginMfa.isPending} disabled={!password} onClick={() => beginMfa.mutate()}>Generar clave TOTP</Button>
    </section> : null}
    {mfaSetup ? <section className="nx-root-mfa-setup">
      <h3>Vincular aplicación autenticadora</h3>
      <p>Agrega esta clave en tu autenticador y confirma el primer código. La clave no volverá a mostrarse.</p>
      <code>{mfaSetup.secret}</code>
      <a href={mfaSetup.provisioningUri}>Abrir en aplicación compatible</a>
      {codeInput}
      <Button loading={confirmMfa.isPending} disabled={totpCode.length !== 6} onClick={() => confirmMfa.mutate()}>Confirmar MFA</Button>
    </section> : null}
    {active && mfaConfigured ? <details><summary>Desactivar segundo factor</summary>
      <Input label="Contraseña actual" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} />
      {codeInput}
      <Button variant="secondary" loading={disableMfa.isPending} disabled={!password || totpCode.length !== 6} onClick={() => disableMfa.mutate()}>Desactivar MFA y revocar autorización</Button>
    </details> : null}
    {configure.isError || authorize.isError || beginMfa.isError || confirmMfa.isError || disableMfa.isError ? <p role="alert">No se pudo completar la autorización. Verifica las credenciales, el código o el bloqueo temporal.</p> : null}
  </Card>
}
