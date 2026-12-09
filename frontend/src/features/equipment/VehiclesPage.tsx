import { useQuery } from '@tanstack/react-query'
import { Badge, Card, EmptyState, ErrorState, LoadingState, Table, type TableColumn } from '../../design-system'
import { useActiveCompany } from '../../hooks/useActiveCompany'
import { vehicleService } from '../../services/vehicleService'
import type { VehicleProfile } from '../../types/vehicle'
import { formatMoney } from '../../utils/currency'

export function VehiclesPage() {
  const { activeCompanyId, isLoading } = useActiveCompany()
  const query = useQuery({ queryKey: ['vehicles', activeCompanyId], queryFn: () => vehicleService.list(activeCompanyId!), enabled: Boolean(activeCompanyId) })
  if (isLoading) return <LoadingState label="Cargando compañías…" />
  if (!activeCompanyId) return <EmptyState icon="equipment" title="Configura una compañía primero" description="No hay compañía activa." />
  const columns: TableColumn<VehicleProfile>[] = [{ key: 'make', header: 'Vehículo', render: row => `${row.make} ${row.model} · ${row.modelYear}` }, { key: 'vin', header: 'VIN', render: row => row.vin ?? '—' }, { key: 'ownerName', header: 'Propietario', render: row => row.ownerName ?? '—' }, { key: 'commercialValue', header: 'Valor', render: row => row.commercialValue ? formatMoney(row.commercialValue, row.currencyCode) : '—' }, { key: 'insuranceNotes', header: 'Seguro', render: row => <Badge tone={row.insuranceNotes ? 'success' : 'warning'}>{row.insuranceNotes ? 'Registrado' : 'Pendiente'}</Badge> }]
  return <div><header className="nx-page__header"><div><h1 className="nx-dashboard__title">Vehículos</h1><p className="nx-field__label">Expedientes conectados con combustible y mantenimiento; no duplican las órdenes existentes.</p></div></header><Card>{query.isLoading ? <LoadingState label="Cargando vehículos…" /> : query.isError ? <ErrorState onRetry={() => query.refetch()} /> : <Table columns={columns} rows={query.data ?? []} getRowKey={row => row.id} emptyMessage="Registra un equipo y crea su expediente vehicular autorizado." />}</Card></div>
}
