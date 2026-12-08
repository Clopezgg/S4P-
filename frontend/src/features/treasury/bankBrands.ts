export type BankBrand = {
  key: 'bac' | 'atlantida' | 'banpais'
  name: string
  logo: string
  source: string
}

const BANK_BRANDS: BankBrand[] = [
  {
    key: 'bac',
    name: 'BAC',
    logo: '/brands/banks/bac.svg',
    source: 'https://www.baccredomatic.com/',
  },
  {
    key: 'atlantida',
    name: 'Banco Atlántida',
    logo: '/brands/banks/atlantida.svg',
    source: 'https://bancatlan.hn/',
  },
  {
    key: 'banpais',
    name: 'Banpaís',
    logo: '/brands/banks/banpais.webp',
    source: 'https://www.corporacionbi.com/hn/banpais/',
  },
]

function normalized(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('es-HN')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

export function bankBrandFor(institution?: string | null): BankBrand | null {
  const value = normalized(institution ?? '')
  if (!value) return null
  if (/\b(bac|bac credomatic|banco de america central)\b/.test(value)) return BANK_BRANDS[0]
  if (/\b(atlantida|banco atlantida)\b/.test(value)) return BANK_BRANDS[1]
  if (/\b(banpais|banco del pais|banco de el pais)\b/.test(value)) return BANK_BRANDS[2]
  return null
}
