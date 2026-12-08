import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Card, EmptyState, ErrorState, LoadingState, Table, type TableColumn } from '../../design-system'
import { useActiveCompany } from '../../hooks/useActiveCompany'
import { moduleConfigurationService, type ModuleConfiguration } from '../../services/moduleConfigurationService'
import { rootOwnerService } from '../../services/rootOwnerService'
import { useAuth } from '../auth/auth-context'

const defaults = [
  ['inicio', 'Inicio'], ['finanzas', 'Finanzas'], ['proyectos', 'Proyectos'], ['abastecimiento', 'Abastecimiento'],
  ['comercial', 'Comercial'], ['recursos', 'Recursos'], ['control', 'Control'],
] as const

export function ModuleConfigurationSettings() {
  const { user } = useAuth()
  const mayManage = (user?.permissions ?? []).includes('sys.module:manage')
  const { activeCompanyId } = useActiveCompany(); const qc = useQueryClient()
  const query = useQuery({ queryKey: ['system-modules', activeCompanyId], queryFn: () => moduleConfigurationService.list(activeCompanyId!), enabled: Boolean(activeCompanyId) })
  const save = useMutation({ mutationFn: (row: Omit<ModuleConfiguration, 'id' | 'companyId'>) => moduleConfigurationService.set(activeCompanyId!, row.moduleKey, row), onSuccess: () => qc.invalidateQueries({ queryKey: ['system-modules', activeCompanyId] }) })
  const rootStatus = useQuery({ queryKey: ['root-owner-status'], queryFn: rootOwnerService.status, enabled: mayManage })
  if (!mayManage) return null
  if (!activeCompanyId) return <EmptyState title="Selecciona una compañía" description="La navegación modular se configura por compañía." />
  if (query.isLoading) return <LoadingState label="Cargando configuración modular…" />
  if (query.isError) return <ErrorState onRetry={() => query.refetch()} />
  const configurations = Array.isArray(query.data) ? query.data : []
  const configured = new Map(configurations.map(row => [row.moduleKey, row]))
  const rows = defaults.map(([moduleKey, label], index) => configured.get(moduleKey) ?? { id: moduleKey, companyId: activeCompanyId, moduleKey, label, isVisible: true, displayOrder: index * 10 })
  const columns: TableColumn<ModuleConfiguration>[] = [
    { key: 'label', header: 'Módulo', render: row => row.label },
    { key: 'isVisible', header: 'Estado', render: row => row.isVisible ? 'Visible' : 'Oculto' },
    { key: 'actions', header: 'Acción', render: row => <Button variant="secondary" loading={save.isPending} disabled={!rootStatus.data?.authorized} onClick={() => save.mutate({ moduleKey: row.moduleKey, label: row.label, displayOrder: row.displayOrder, isVisible: !row.isVisible })}>{row.isVisible ? 'Ocultar' : 'Mostrar'}</Button> },
  ]
  return <Card title="ROOT OWNER · Configuración modular"><p>La visibilidad no sustituye los permisos del servidor.</p><Table columns={columns} rows={rows} getRowKey={row => row.moduleKey} /></Card>
}
