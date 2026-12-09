import { useQuery } from '@tanstack/react-query'
import { Badge, Card, EmptyState, ErrorState, LoadingState, StatCard } from '../../design-system'
import { useActiveCompany } from '../../hooks/useActiveCompany'
import { intelligenceService } from '../../services/intelligenceService'
import { formatMoney } from '../../utils/currency'

export function IntelligencePage() {
  const { activeCompanyId, isLoading } = useActiveCompany()
  const query = useQuery({ queryKey: ['intelligence', activeCompanyId], queryFn: () => intelligenceService.brief(activeCompanyId!), enabled: Boolean(activeCompanyId) })
  if (isLoading) return <LoadingState label="Cargando compañía…" />
  if (!activeCompanyId) return <EmptyState title="Sin compañía activa" description="Selecciona una compañía para consultar información autorizada." />
  if (query.isLoading) return <LoadingState label="Analizando registros autorizados…" />
  if (query.isError || !query.data) return <ErrorState onRetry={() => query.refetch()} />
  const data = query.data
  return <div><header className="nx-page__header"><div><p className="nx-home__eyebrow">Solo lectura</p><h1 className="nx-dashboard__title">S4P Intelligence</h1><p className="nx-field__label">Explica información contabilizada sin crear ni modificar movimientos.</p></div></header><section className="nx-home__grid nx-home__grid--kpi"><StatCard label="Tesorería" value={formatMoney(data.treasuryBalance, data.currency)} /><StatCard label="Ingresos" value={formatMoney(data.periodIncome, data.currency)} /><StatCard label="Gastos" value={formatMoney(data.periodExpense, data.currency)} /><StatCard label="Proyectos activos" value={data.activeProjects} /></section><Card title="Hallazgos verificables">{data.findings.map(item => <div key={item.code} className="nx-work-phase"><Badge tone={item.severity === 'critical' ? 'danger' : item.severity === 'warning' ? 'warning' : 'info'}>{item.severity}</Badge><p>{item.message}</p></div>)}</Card></div>
}
