import { Link } from 'react-router-dom'
import { Card } from '../../design-system'
import type { TreasuryPeriod } from '../../types/dashboard'
import { formatMoney } from '../../utils/currency'
import { expenseDisplay } from './consolidatedAmounts'

export function HomeCashDestinations({ period }: { period?: TreasuryPeriod | null }) {
  if (!period) return null
  const incoming = formatMoney(period.inflows, period.currency)
  const outgoing = expenseDisplay(period.outflows, period.currency, formatMoney)
  return (
    <Card title="Dinero realmente recibido y pagado">
      <p>{period.dateFrom} — {period.dateTo} · {period.currency}. Movimientos efectivos en cuentas de tesorería, netos de reversos. No incluye transferencias internas ni facturas pendientes.</p>
      <div className="nx-home__destination-total">
        <span>Entradas netas <strong className={period.inflows.startsWith('-') ? 'nx-home-amount--out' : 'nx-home-amount--in'}>{incoming}</strong></span>
        <span>Salidas netas <strong className={outgoing.reversed ? 'nx-home-amount--in' : 'nx-home-amount--out'}>{outgoing.text}</strong></span>
      </div>
      <h3>Pagos por destino</h3>
      {period.destinations.length ? <ul className="nx-home__destination-list">{period.destinations.map(row => {
        const amount = expenseDisplay(row.outflow, period.currency, formatMoney)
        return <li key={row.projectId ?? row.label} className="nx-home__destination-row">
          {row.projectId ? <Link to={`/proyectos/${row.projectId}`}>{row.label}</Link> : <span>{row.label}</span>}
          <strong className={amount.reversed ? 'nx-home-amount--in' : 'nx-home-amount--out'}>{amount.text}</strong>
        </li>
      })}</ul> : <p>Sin salidas netas registradas en el período.</p>}
      <p>Las entradas de caja no equivalen necesariamente a ingresos propios. Los pagos de activos y anticipos sí forman parte de las salidas.</p>
    </Card>
  )
}
