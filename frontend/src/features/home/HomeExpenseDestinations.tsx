import { Link } from 'react-router-dom'
import { Card } from '../../design-system'
import { formatMoney } from '../../utils/currency'
import type { DashboardSummary } from '../../types/dashboard'
import { expenseDisplay } from './consolidatedAmounts'

export function HomeExpenseDestinations({ summary }: { summary: DashboardSummary }) {
  const rows = summary.expensesByDestination
  if (!rows) return null
  const total = expenseDisplay(String(summary.periodExpense), summary.currency, formatMoney)
  return (
    <Card title="Egresos por destino · contabilidad">
      <p>Gastos devengados del período, netos de reversos. Cada línea se imputa una sola vez. No equivalen necesariamente a pagos de caja.</p>
      {rows.length ? <ul className="nx-home__destination-list">
        {rows.map(row => {
          const amount = expenseDisplay(row.amount, summary.currency, formatMoney)
          return <li className="nx-home__destination-row" key={row.projectId ?? row.label}>
            {row.projectId ? <Link to={`/proyectos/${row.projectId}`}>{row.label}</Link> : <span>{row.label}</span>}
            <strong className={amount.reversed ? 'nx-home-amount--in' : 'nx-home-amount--out'}>{amount.text}</strong>
          </li>
        })}
      </ul> : <p>No hay gastos netos registrados en este período o ámbito autorizado.</p>}
      <div className="nx-home__destination-total"><strong>Total de gastos contabilizados</strong><strong className={total.reversed ? 'nx-home-amount--in' : 'nx-home-amount--out'}>{total.text}</strong></div>
    </Card>
  )
}
