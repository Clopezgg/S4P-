import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { contextService } from '../../services/contextService'
import type { ActiveUIContext } from '../../types/context'

const CONTEXT_QUERY_KEY = ['ui-context'] as const

export function useActiveContext() {
  const queryClient = useQueryClient()

  const query = useQuery<ActiveUIContext>({
    queryKey: CONTEXT_QUERY_KEY,
    queryFn: ({ signal }) => contextService.get(signal),
  })

  const mutation = useMutation({
    mutationFn: (activeProjectId: string | null) => contextService.set(activeProjectId),
    onSuccess: (data) => {
      queryClient.setQueryData(CONTEXT_QUERY_KEY, data)
    },
  })

  return {
    context: query.data ?? { activeProjectId: null, activeProjectName: null },
    isLoading: query.isLoading,
    // Keep the command stable while a mutation rerenders the shell.
    // Topbar effects must not repeatedly submit the same context reset.
    setActiveProject: mutation.mutate,
  }
}
