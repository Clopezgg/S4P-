import type { TreasuryAccount } from '../../types/treasury'

// The API serializes Decimal as text. Sum cents exactly; never add currencies.
export type ExactAccount = Omit<TreasuryAccount, 'balance'> & { balance: string | number }

export function sumAccountBalances(accounts: Pick<ExactAccount, 'balance' | 'currencyCode'>[]) {
  const totals = new Map<string, bigint>()
  for (const account of accounts) {
    const raw = String(account.balance)
    const match = /^([+-]?)(\d+)(?:\.(\d{1,2}))?$/.exec(raw)
    if (!match) continue
    const cents = (BigInt(match[2]) * 100n + BigInt((match[3] ?? '').padEnd(2, '0'))) * (match[1] === '-' ? -1n : 1n)
    totals.set(account.currencyCode, (totals.get(account.currencyCode) ?? 0n) + cents)
  }
  return [...totals].sort(([a], [b]) => a.localeCompare(b)).map(([currency, cents]) => {
    const abs = cents < 0n ? -cents : cents
    return { currency, amount: (cents < 0n ? '-' : '') + String(abs / 100n) + '.' + String(abs % 100n).padStart(2, '0') }
  })
}

export function expenseDisplay(amount: string, currency: string, format: (value: string, currency: string) => string) {
  const reversed = amount.startsWith('-')
  const absolute = reversed ? amount.slice(1) : amount
  return { text: (reversed ? '+' : '−') + format(absolute, currency), reversed }
}

// Group only by a recorded institution. Unidentified accounts stay separate.
export function groupBankAccounts(accounts: ExactAccount[]) {
  const groups = new Map<string, { key: string; institution: string; accounts: ExactAccount[] }>()
  for (const account of accounts) {
    const institution = account.institution?.trim().replace(/\s+/g, ' ')
    const key = institution ? 'bank:' + institution.toLocaleLowerCase('es-HN') : 'account:' + account.id
    const group = groups.get(key) ?? { key, institution: institution || account.name, accounts: [] }
    group.accounts.push(account)
    groups.set(key, group)
  }
  return [...groups.values()].sort((a, b) => a.institution.localeCompare(b.institution, 'es-HN')).map(group => ({
    ...group, totals: sumAccountBalances(group.accounts),
  }))
}
