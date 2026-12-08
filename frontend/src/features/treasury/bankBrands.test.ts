import { describe, expect, it } from 'vitest'
import { bankBrandFor } from './bankBrands'

describe('bankBrandFor', () => {
  it.each([
    ['BAC Credomatic', 'bac'],
    ['Banco de América Central Honduras', 'bac'],
    ['Banco Atlántida', 'atlantida'],
    ['ATLANTIDA', 'atlantida'],
    ['Banpaís', 'banpais'],
    ['Banco del País', 'banpais'],
  ])('resolves %s to the official local asset', (institution, key) => {
    const brand = bankBrandFor(institution)
    expect(brand?.key).toBe(key)
    expect(brand?.logo).toMatch(/^\/brands\/banks\//)
    expect(brand?.source).toMatch(/^https:\/\//)
  })

  it('does not assign an invented logo to an unknown institution', () => {
    expect(bankBrandFor('Cooperativa no identificada')).toBeNull()
    expect(bankBrandFor(null)).toBeNull()
  })
})
