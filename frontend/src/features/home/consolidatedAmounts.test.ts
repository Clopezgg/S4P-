import { describe, expect, it } from 'vitest'
import type { TreasuryAccount } from '../../types/treasury'
import { sumAccountBalances } from './consolidatedAmounts'

describe('consolidated bank totals', () => {
  it('sums cents exactly and never combines currencies', () => {
    const make = (currencyCode: string, balance: string) => ({ currencyCode, balance } as unknown as TreasuryAccount)
    expect(sumAccountBalances([make('HNL', '20000.01'), make('HNL', '50000.02'), make('USD', '2.00'), make('HNL', '-0.03')])).toEqual([
      { currency: 'HNL', amount: '70000.00' }, { currency: 'USD', amount: '2.00' },
    ])
  })
})
