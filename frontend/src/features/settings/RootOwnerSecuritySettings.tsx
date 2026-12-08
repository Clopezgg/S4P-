import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, Input } from '../../design-system'
import { useAuth } from '../auth/auth-context'
import { rootOwnerService } from '../../services/rootOwnerService'

export function RootOwnerSecuritySettings() {
  const { user } = useAuth()
  const mayManage = (user?.permissions ?? []).includes('sys.root_owner:manage')
  const queryClient = useQueryClient()
  const [password, setPassword] = useState('')
  const [pin, setPin] = useState('')
  const query = useQuery({ queryKey: ['root-owner-status'], queryFn: rootOwnerService.status, enabled: mayManage })
  const refresh = (data: unknown) => { queryClient.setQueryData(['root-owner-status'], data); setPassword(''); setPin('') }
  const configure = useMutation({ mutationFn: () => rootOwnerService.configurePin(password, pin), onSuccess: refresh })
  const authorize = useMutation({ mutationFn: () => rootOwnerService.authorize(pin), onSuccess: refresh })
  const revoke = useMutation({ mutationFn: rootOwnerService.revoke, onSuccess: refresh })
  if (!mayManage) return null
  const active = query.data?.authorized ?? false
  return <Card title="ROOT OWNER · Autorización sensible"><p>El PIN de seis dígitos se almacena con hash Argon2 y la autorización expira por sesión.</p>{query.data?.pinConfigured ? <><p role="status">{active ? `Autorizado hasta ${new Date(query.data.authorizedUntil!).toLocaleTimeString()}` : 'Reautenticación requerida'}</p><Input label="PIN maestro" type="password" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={pin} onChange={event => setPin(event.target.value.replace(/\D/g, '').slice(0, 6))} /><Button loading={authorize.isPending} disabled={pin.length !== 6} onClick={() => authorize.mutate()}>Autorizar 10 minutos</Button>{active ? <Button variant="secondary" loading={revoke.isPending} onClick={() => revoke.mutate()}>Revocar ahora</Button> : null}</> : <><Input label="Contraseña actual" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} /><Input label="Nuevo PIN maestro" type="password" inputMode="numeric" maxLength={6} value={pin} onChange={event => setPin(event.target.value.replace(/\D/g, '').slice(0, 6))} /><Button loading={configure.isPending} disabled={!password || pin.length !== 6} onClick={() => configure.mutate()}>Configurar PIN seguro</Button></>}{configure.isError || authorize.isError ? <p role="alert">No se pudo completar la autorización. Verifica las credenciales o el bloqueo temporal.</p> : null}</Card>
}
