export interface RealEstateProperty {
  id: string
  companyId: string
  projectId: string | null
  name: string
  propertyType: 'LAND' | 'RESIDENCE' | 'COMMERCIAL' | 'OTHER'
  ownerName: string
  sellerName: string | null
  location: string | null
  legalStatus: 'PENDING' | 'IN_REVIEW' | 'REGISTERED' | 'RESTRICTED'
  acquisitionDate: string | null
  acquisitionPrice: string | null
  marketValue: string | null
  currencyCode: string
  areaSquareMeters: string | null
  boundaries: string | null
  coordinates: string | null
  inaDocumentReference: string | null
  fullDomainStatus: string | null
  deedReference: string | null
  taxIdentifier: string | null
  notes: string | null
}
