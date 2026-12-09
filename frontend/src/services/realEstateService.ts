import { apiFetch } from './httpClient'
import type { RealEstateProperty } from '../types/realEstate'

export const realEstateService = {
  list: (companyId: string) => apiFetch<RealEstateProperty[]>(`/real-estate?companyId=${companyId}`),
  create: (payload: Omit<RealEstateProperty, 'id'>) =>
    apiFetch<RealEstateProperty>('/real-estate', { method: 'POST', body: JSON.stringify(payload) }),
  update: (id: string, payload: Omit<RealEstateProperty, 'id' | 'companyId'>) =>
    apiFetch<RealEstateProperty>(`/real-estate/${encodeURIComponent(id)}`, {
      method: 'PUT', body: JSON.stringify(payload),
    }),
}
