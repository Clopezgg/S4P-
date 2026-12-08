import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { commitmentsService } from '../../services/commitmentsService'
import { formatMoney } from '../../utils/currency'

const dueLabel = (days: number) =>
  days < 0 ? `Atrasado ${Math.abs(days)} día(s)`
    : days === 0 ? 'Vence hoy'
      : `Faltan ${days} día(s)`

export function HomeCommitmentsCard({ companyId }: { companyId: string }) {
  const query = useQuery({
    queryKey: ['commitments', 'overview', companyId, 30],
    queryFn: ({ signal }) => commitmentsService.overview(companyId, 30, signal),
  })
  const lines = Array.isArray(query.data?.lines) ? query.data.lines : []
  const [scope, setScope] = useState<'ALL' | 'PERSONAL' | 'BUSINESS' | 'THIRD_PARTY'>('ALL')
  const visible = scope === 'ALL' ? lines : lines.filter(item => item.scope === scope)
  const upcoming = [...visible].sort((a, b) => a.daysUntilDue - b.daysUntilDue || a.id.localeCompare(b.id)).slice(0, 10)
  const overdue = visible.filter(item => item.daysUntilDue < 0).length

  return (
    <section className="nx-home-commitments" aria-label="Compromisos urgentes">
      <div className="nx-home-commitments__heading">
        <div>
          <h2>Compromisos y pendientes</h2>
          <p>Alertas de pagos reales y planes personales registrados</p>
        </div>
        <Link to="/inicio/compromisos">Ver todo</Link>
      </div>
      {query.isPending ? <p role="status">Buscando próximos vencimientos…</p>
        : query.isError ? (
          <p>No se pudieron consultar los vencimientos. <Link to="/inicio/compromisos">Abrir centro</Link></p>
        ) : (
          <>
            <label className="s4p-executive__search">Ámbito de compromisos
              <select value={scope} onChange={event => setScope(event.target.value as typeof scope)}>
                <option value="ALL">Todos los ámbitos (consulta)</option>
                <option value="PERSONAL">Personal</option>
                <option value="BUSINESS">Empresa</option>
                <option value="THIRD_PARTY">Terceros</option>
              </select>
            </label>
            <div className="nx-home-commitments__count">
              <strong>{overdue} vencido(s)</strong>
              <span>{visible.length} obligaciones registradas para los próximos 30 días y anteriores abiertas</span>
            </div>
            {upcoming.length ? upcoming.map(item => (
              <div className="nx-home-commitments__row" key={item.id}>
                <div>
                  <strong>{item.title}</strong>
                  <span className={item.daysUntilDue <= 0 ? 'nx-home-due--urgent' : item.daysUntilDue <= 7 ? 'nx-home-due--soon' : undefined}>{dueLabel(item.daysUntilDue)} · {item.scope === 'PERSONAL' ? 'Personal' : item.scope === 'THIRD_PARTY' ? 'Terceros' : 'Empresa'}</span>
                  {item.payee ? <span>{item.payee}</span> : null}
                  <span>{item.dueDate}</span>
                </div>
                <span className="nx-home-commitments__money">
                  {formatMoney(item.remaining, item.currencyCode)}
                </span>
              </div>
            )) : <p>Sin alertas de vencimiento ni obligaciones abiertas dentro de los próximos 30 días.</p>}
          </>
        )}
    </section>
  )
}
