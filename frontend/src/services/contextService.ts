import { apiFetch } from './httpClient'
import type { ActiveUIContext } from '../types/context'

export const contextService = {
  get: (signal?: AbortSignal) => apiFetch<ActiveUIContext>('/context', { signal }),
  set: (activeProjectId: string | null) =>
    apiFetch<ActiveUIContext>('/context', {
      method: 'PUT',
      body: JSON.stringify({ activeProjectId }),
    }),
}
