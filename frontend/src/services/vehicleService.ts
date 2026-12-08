import { apiFetch } from './httpClient'
import type { VehicleProfile } from '../types/vehicle'
export const vehicleService = { list: (companyId: string) => apiFetch<VehicleProfile[]>(`/vehicles?companyId=${companyId}`), create: (payload: Omit<VehicleProfile, 'id'>) => apiFetch<VehicleProfile>('/vehicles', { method: 'POST', body: JSON.stringify(payload) }) }
