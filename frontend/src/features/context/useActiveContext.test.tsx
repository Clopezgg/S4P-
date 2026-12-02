import { useEffect, type ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import { contextService } from '../../services/contextService'
import { useActiveContext } from './useActiveContext'

vi.mock('../../services/contextService', () => ({
  contextService: { get: vi.fn(), set: vi.fn() },
}))

describe('active context reconciliation', () => {
  it('sends one reset while the shell rerenders with a pending request', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    client.setQueryData(['ui-context'], { activeProjectId: 'other-company-project', activeProjectName: 'QA' })
    vi.mocked(contextService.get).mockResolvedValue({ activeProjectId: 'other-company-project', activeProjectName: 'QA' })
    let finish!: () => void
    vi.mocked(contextService.set).mockImplementation(() => new Promise(resolve => {
      finish = () => resolve({ activeProjectId: null, activeProjectName: null })
    }))
    function wrapper({ children }: { children: ReactNode }) {
      return <QueryClientProvider client={client}>{children}</QueryClientProvider>
    }
    const { result, rerender, unmount } = renderHook(() => {
      const value = useActiveContext()
      const { context: { activeProjectId }, setActiveProject } = value
      useEffect(() => {
        if (activeProjectId) setActiveProject(null)
      }, [activeProjectId, setActiveProject])
      return value
    }, { wrapper })
    await waitFor(() => expect(contextService.set).toHaveBeenCalledTimes(1))
    const command = result.current.setActiveProject
    rerender()
    expect(result.current.setActiveProject).toBe(command)
    expect(contextService.set).toHaveBeenCalledTimes(1)
    await act(async () => finish())
    await waitFor(() => expect(result.current.context.activeProjectId).toBeNull())
    expect(contextService.set).toHaveBeenCalledTimes(1)
    unmount()
    client.clear()
  })
})
