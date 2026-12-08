import { apiFetch } from './httpClient'
import type { RealEstateProperty } from '../types/realEstate'

export const realEstateService = {
  list: (companyId: string) => apiFetch<RealEstateProperty[]>(`/real-estate?companyId=${companyId}`),
  create: (payload: Omit<RealEstateProperty, 'id'>) =>
    apiFetch<RealEstateProperty>('/real-estate', { method: 'POST', body: JSON.stringify(payload) }),
}
