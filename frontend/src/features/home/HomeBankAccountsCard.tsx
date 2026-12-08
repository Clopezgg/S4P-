import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Card, EmptyState, Icon, LoadingState } from '../../design-system'
import { treasuryService } from '../../services/treasuryService'
import { formatMoney } from '../../utils/currency'
import { sumAccountBalances } from './consolidatedAmounts'

function mask(reference: string | null): string {
  if (!reference) return 'sin número'
  const trimmed = reference.trim()
  return trimmed.length <= 4 ? `••••${trimmed}` : `••••${trimmed.slice(-4)}`
}

/** Cuentas bancarias — saldos en libros (§16). Usa `TreasuryAccount` real;
 * nunca imprime el número completo ni datos falsos. */
export function HomeBankAccountsCard({ companyId }: { companyId: string }) {
  const query = useQuery({
    queryKey: ['treasury', 'accounts', companyId],
    queryFn: ({ signal }) => treasuryService.listAccounts(companyId, signal),
    enabled: Boolean(companyId),
  })

  const accounts = (Array.isArray(query.data) ? query.data : []).filter(
    (account) => account.kind === 'BANK',
  )

  const totals = sumAccountBalances(accounts)
  return (
    <Card title="Cuentas bancarias · saldos en libros">
      {query.isLoading ? (
        <LoadingState label="Cargando cuentas…" />
      ) : query.isError ? (
        <p role="alert">No se pudieron consultar las cuentas. <button type="button" onClick={() => query.refetch()}>Reintentar</button></p>
      ) : accounts.length === 0 ? (
        <EmptyState icon="bank" title="Sin cuentas bancarias registradas" />
      ) : (
        <>
        <div className="nx-home__bank-totals" aria-label="Total bancario por moneda">
          {totals.map(({ currency, amount }) => <div key={currency}><span>Total en bancos · {currency}</span><strong className={amount.startsWith('-') ? 'nx-home-amount--out' : 'nx-home-amount--in'}>{formatMoney(amount, currency)}</strong></div>)}
        </div>
        <ul className="nx-home__banks">
          {accounts.map((account) => (
            <li key={account.id}>
              <Link to="/finanzas/tesoreria" className="nx-home__bank">
                <span className="nx-home__bank-icon" aria-hidden="true">
                  <Icon name="bank" />
                </span>
                <span className="nx-home__bank-id">
                  <span className="nx-home__bank-name">{account.institution ?? account.name}</span>
                  <span className="nx-home__bank-ref">
                    {mask(account.accountReference)} · {account.currencyCode}
                  </span>
                </span>
                <span className="nx-home__bank-balance">
                  {formatMoney(account.balance, account.currencyCode)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
        <p>Saldo contable registrado; no es una consulta en línea al banco.</p>
        </>
      )}
    </Card>
  )
}
