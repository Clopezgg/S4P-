import { describe, expect, it } from 'vitest'
import type { TreasuryAccount } from '../../types/treasury'
import { groupBankAccounts, sumAccountBalances } from './consolidatedAmounts'

describe('consolidated bank totals', () => {
  it('sums cents exactly and never combines currencies', () => {
    const make = (currencyCode: string, balance: string) => ({ currencyCode, balance } as unknown as TreasuryAccount)
    expect(sumAccountBalances([make('HNL', '20000.01'), make('HNL', '50000.02'), make('USD', '2.00'), make('HNL', '-0.03')])).toEqual([
      { currency: 'HNL', amount: '70000.00' }, { currency: 'USD', amount: '2.00' },
    ])
  })
})

it('groups recorded banks without rounding high-precision balances or mixing currencies', () => {
  const make = (id: string, institution: string | null, currencyCode: string, balance: string) =>
    ({ id, institution, name: 'Cuenta ' + id, currencyCode, balance, kind: 'BANK' as const, companyId: 'qa', glAccountId: id, status: 'ACTIVE', accountReference: null })
  const rows = groupBankAccounts([
    make('1', 'Banco QA', 'HNL', '900719925474099.91'),
    make('2', ' banco  qa ', 'HNL', '0.02'),
    make('3', 'Banco QA', 'USD', '50.00'),
    make('4', null, 'HNL', '1.00'),
    make('5', null, 'HNL', '2.00'),
  ])
  expect(rows).toHaveLength(3)
  expect(rows.find(row => row.key === 'bank:banco qa')?.totals).toEqual([
    { currency: 'HNL', amount: '900719925474099.93' }, { currency: 'USD', amount: '50.00' },
  ])
})
