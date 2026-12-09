import { apiFetch } from './httpClient'
export interface ModuleConfiguration { id: string; companyId: string; moduleKey: string; label: string; isVisible: boolean; displayOrder: number }
export const moduleConfigurationService = {
  list: (companyId: string) => apiFetch<ModuleConfiguration[]>(`/system/modules?companyId=${companyId}`),
  set: (companyId: string, moduleKey: string, payload: Pick<ModuleConfiguration, 'label' | 'isVisible' | 'displayOrder'>) => apiFetch<ModuleConfiguration>(`/system/modules/${moduleKey}?companyId=${companyId}`, { method: 'PUT', body: JSON.stringify(payload) }),
}
