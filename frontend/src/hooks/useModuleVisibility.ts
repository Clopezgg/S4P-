import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useActiveCompany } from './useActiveCompany'
import { moduleConfigurationService } from '../services/moduleConfigurationService'

export function useModuleVisibility() {
  const { activeCompanyId } = useActiveCompany()
  const query = useQuery({ queryKey: ['system-modules', activeCompanyId], queryFn: () => moduleConfigurationService.list(activeCompanyId!), enabled: Boolean(activeCompanyId) })
  return useMemo(() => {
    const rows = Array.isArray(query.data) ? query.data : []
    return new Set(rows.filter(row => !row.isVisible).map(row => row.moduleKey))
  }, [query.data])
}
