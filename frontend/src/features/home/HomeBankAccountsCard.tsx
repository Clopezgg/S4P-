import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Card, EmptyState, Icon, LoadingState } from '../../design-system'
import { apiFetch } from '../../services/httpClient'
import { formatMoney } from '../../utils/currency'
import { useAuth } from '../auth/auth-context'
import { bankBrandFor } from '../treasury/bankBrands'
import { groupBankAccounts, sumAccountBalances, type ExactAccount } from './consolidatedAmounts'

function mask(reference: string | null): string {
  if (!reference) return 'sin número'
  return '••••' + reference.trim().slice(-4)
}

type Availability = { treasuryAccountId: string; reservedAmount: string; thirdPartyAmount: string; availableAmount: string }

export function HomeBankAccountsCard({ companyId }: { companyId: string }) {
  const { user } = useAuth()
  const mayReadRestrictions = (user?.permissions ?? []).includes('treasury.fund_restriction:read')
  const query = useQuery({
    queryKey: ['treasury', 'accounts', companyId, 'exact-consolidated'],
    queryFn: ({ signal }) => apiFetch<ExactAccount[]>(`/treasury/accounts?companyId=${encodeURIComponent(companyId)}`, { signal }),
    enabled: Boolean(companyId),
  })
  const accounts = Array.isArray(query.data) ? query.data : []
  const active = accounts.filter(account => account.status === 'ACTIVE')
  const historical = accounts.filter(account => account.status !== 'ACTIVE')
  const accountIds = active.map(account => account.id).sort()
  const availability = useQuery({
    queryKey: ['treasury', 'availability', companyId, accountIds, 'consolidated'],
    queryFn: ({ signal }) => Promise.all(accountIds.map(id =>
      apiFetch<Availability>(`/treasury/accounts/${encodeURIComponent(id)}/availability`, { signal })
    )),
    enabled: mayReadRestrictions && accountIds.length > 0,
  })
  const amounts = new Map((availability.data ?? []).map(row => [row.treasuryAccountId, row]))
  const allAvailable = mayReadRestrictions && !availability.isError && active.length > 0 && active.every(account => {
    const amount = amounts.get(account.id)?.availableAmount
    const thirdParty = amounts.get(account.id)?.thirdPartyAmount
    return typeof amount === 'string' && /^[+-]?\d+(?:\.\d{1,2})?$/.test(amount)
      && typeof thirdParty === 'string' && /^[+-]?\d+(?:\.\d{1,2})?$/.test(thirdParty)
  })
  const availableTotals = allAvailable ? sumAccountBalances(active.map(account => ({
    currencyCode: account.currencyCode, balance: amounts.get(account.id)!.availableAmount,
  }))) : []
  const thirdPartyTotals = allAvailable ? sumAccountBalances(active.map(account => ({
    currencyCode: account.currencyCode, balance: amounts.get(account.id)!.thirdPartyAmount,
  }))) : []
  const totals = sumAccountBalances(active.filter(account => account.kind === 'BANK'))
  const operationalTotals = sumAccountBalances(active)
  const historicalTotals = sumAccountBalances(historical)
  const groups = groupBankAccounts(active).sort((a, b) => Number(b.accounts.some(row => row.name === 'Cuenta Debbie R')) - Number(a.accounts.some(row => row.name === 'Cuenta Debbie R')))
  return (
    <Card title="Cuentas operativas · saldos en libros">
      {query.isLoading ? <LoadingState label="Cargando cuentas…" /> : query.isError ? (
        <p role="alert">No se pudieron consultar las cuentas. <button type="button" onClick={() => query.refetch()}>Reintentar</button></p>
      ) : accounts.length === 0 ? <EmptyState icon="bank" title="Sin cuentas registradas" /> : (
        <>
          <div className="nx-home__bank-totals" aria-label="Saldos operativos por moneda">
            {operationalTotals.map(({ currency, amount }) => <div key={`operational-${currency}`}><span>Total cuentas activas · {currency}</span><strong className={amount.startsWith('-') ? 'nx-home-amount--out' : 'nx-home-amount--in'}>{formatMoney(amount, currency)}</strong></div>)}
            {totals.map(({ currency, amount }) => <div key={currency}><span>Total en bancos · {currency}</span><strong>{formatMoney(amount, currency)}</strong></div>)}
            {availableTotals.map(({ currency, amount }) => <div key={currency}><span>Libre de restricciones registradas · {currency}</span><strong className={amount.startsWith('-') ? 'nx-home-amount--out' : 'nx-home-amount--in'}>{formatMoney(amount, currency)}</strong></div>)}
            {thirdPartyTotals.map(({ currency, amount }) => <div key={`third-${currency}`}><span>Fondos de terceros protegidos · {currency}</span><strong>{formatMoney(amount, currency)}</strong></div>)}
          </div>
          {mayReadRestrictions && !allAvailable && active.length > 0 ? <p>{availability.isError ? 'Disponibilidad no verificada.' : 'Consultando fondos reservados…'}</p> : null}
          <ul className="nx-home__bank-groups">
            {groups.map(group => {
              const brand = bankBrandFor(group.institution)
              return <li key={group.key} className="nx-home__bank-group">
              <div className="nx-home__bank-group-heading">
                {brand ? <img className={`nx-home__bank-logo nx-home__bank-logo--${brand.key}`} src={brand.logo} alt={`${brand.name}, logotipo oficial`} /> : <Icon name="bank" />}
                <strong>{group.institution}</strong>
                <span>{group.totals.map(row => <span key={row.currency} className={row.amount.startsWith('-') ? 'nx-home-amount--out' : 'nx-home-amount--in'}>{formatMoney(row.amount, row.currency)} · {row.currency}</span>)}</span>
              </div>
              <ul className="nx-home__banks">
                {group.accounts.map(account => <li key={account.id}>
                  <Link to="/finanzas/tesoreria" className="nx-home__bank">
                    <span className="nx-home__bank-id"><span className="nx-home__bank-name">{account.name}</span><span className="nx-home__bank-ref">{mask(account.accountReference)} · {account.currencyCode}</span>{account.status !== 'ACTIVE' ? <small>Cuenta cerrada</small> : null}</span>
                    <span className="nx-home__bank-balance">{formatMoney(account.balance, account.currencyCode)}</span>
                  </Link>
                  {allAvailable && account.status === 'ACTIVE' ? <small>Disponible según reservas: {formatMoney(amounts.get(account.id)!.availableAmount, account.currencyCode)}</small> : null}
                </li>)}
              </ul>
            </li>})}
          </ul>
          {historical.length ? <details><summary>Conciliación histórica ({historical.length} cuentas archivadas)</summary>
            {historicalTotals.map(({ currency, amount }) => <p key={currency}>Saldo histórico · {currency}: <strong>{formatMoney(amount, currency)}</strong></p>)}
            <p>Estos saldos permanecen en el libro mayor, pero no son cuentas operativas.</p>
          </details> : null}
          <p>Saldo contable registrado; no es una consulta en línea al banco. Los fondos sin restricciones registradas no equivalen necesariamente a dinero propio.</p>
        </>
      )}
    </Card>
  )
}
