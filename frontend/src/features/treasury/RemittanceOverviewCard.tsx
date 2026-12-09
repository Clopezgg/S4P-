import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Card, LoadingState } from '../../design-system'
import { apiFetch } from '../../services/httpClient'
import { formatMoney } from '../../utils/currency'
import { useAuth } from '../auth/auth-context'
import { sumAccountBalances } from '../home/consolidatedAmounts'

interface StatusTotal {
  currencyCode: string
  accountingStatus: string
  count: number
  amount: string
}

interface UndatedReceipt {
  documentId: string
  title: string
  currencyCode: string
  amount: string
}

interface Overview {
  totals: StatusTotal[]
  undatedReceipts: UndatedReceipt[]
}

export function RemittanceOverviewCard({ companyId, showReceipts = false }: { companyId: string; showReceipts?: boolean }) {
  const { user } = useAuth()
  const allowed = (user?.permissions ?? []).includes('treasury.remittance:read')
  const query = useQuery({
    queryKey: ['treasury', 'remittances', companyId, 'overview'],
    queryFn: ({ signal }) => apiFetch<Overview>(`/treasury/remittances/overview?companyId=${encodeURIComponent(companyId)}`, { signal }),
    enabled: allowed && Boolean(companyId),
  })
  if (!allowed) return null
  const totals = Array.isArray(query.data?.totals) ? query.data.totals : []
  const undated = Array.isArray(query.data?.undatedReceipts) ? query.data.undatedReceipts : []
  const posted = totals.filter(row => row.accountingStatus === 'POSTED')
  const pending = totals.filter(row => row.accountingStatus === 'DRAFT')
  const documented = [...posted, ...pending, ...undated]
  const count = [...posted, ...pending].reduce((n, row) => n + row.count, 0) + undated.length
  const amounts = (rows: { amount: string; currencyCode: string }[]) =>
    sumAccountBalances(rows.map(row => ({ balance: row.amount, currencyCode: row.currencyCode })))
  return <Card title="Remesas y aportaciones · historial completo">
    {query.isLoading ? <LoadingState label="Consultando remesas…" /> : query.isError || !Array.isArray(query.data?.totals) ? (
      <p role="alert">No se pudo verificar el total documental. <button type="button" onClick={() => query.refetch()}>Reintentar</button></p>
    ) : <>
      <div className="nx-home__bank-totals">
        <div><span>Importe documentado · {count} comprobantes</span>
          {amounts(documented).map(row => <strong key={row.currency} className="nx-financial-amount nx-financial-amount--income">{formatMoney(row.amount, row.currency)}</strong>)}
          {count === 0 ? <strong>Sin movimientos</strong> : null}
        </div>
        <div><span>Recibidas y contabilizadas · {posted.reduce((n, row) => n + row.count, 0)}</span>
          {amounts(posted).map(row => <strong key={row.currency} className="nx-financial-amount nx-financial-amount--income">{formatMoney(row.amount, row.currency)}</strong>)}
          {posted.length === 0 ? <strong>Sin movimientos</strong> : null}
        </div>
        <div><span>Por confirmar cobro · {pending.reduce((n, row) => n + row.count, 0)}</span>
          {amounts(pending).map(row => <strong key={row.currency} className="nx-financial-amount nx-financial-amount--pending">{formatMoney(row.amount, row.currency)}</strong>)}
          {pending.length === 0 ? <strong>Sin pendientes</strong> : null}
        </div>
        {undated.length ? <div><span>Sin fecha confirmada · {undated.length}</span>
          {amounts(undated).map(row => <strong key={row.currency} className="nx-financial-amount nx-financial-amount--pending">{formatMoney(row.amount, row.currency)}</strong>)}
        </div> : null}
      </div>
      <p>Las remesas documentadas no equivalen a efectivo disponible ni a ingresos propios. Solo los movimientos contabilizados afectan el saldo.</p>
      {showReceipts && undated.length ? <details><summary>Comprobantes sin fecha ({undated.length})</summary><ul>
        {undated.map(row => <li key={row.documentId}>{row.title} · Pendiente de fechar y confirmar</li>)}
      </ul></details> : null}
      {!showReceipts ? <Link to="/finanzas/tesoreria">Consultar historial y editar remesas</Link> : null}
    </>}
  </Card>
}
