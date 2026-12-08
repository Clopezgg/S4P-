import { describe, expect, it } from 'vitest'
import { executiveWorkspaces } from './executiveWorkspaces'

describe('executiveWorkspaces', () => {
  it('does not expose protected financial or project routes without grants', () => {
    expect(executiveWorkspaces([])).toEqual([])
    const paths = executiveWorkspaces([], '', true).flatMap(group => group.links.map(link => link.path))
    expect(paths).toEqual(['/inicio'])
  })
  it('uses existing permissions and never exposes a different module by search', () => {
    const grants = ['asset.fixed_asset:read']
    expect(executiveWorkspaces(grants, 'patrimonio').flatMap(group => group.links.map(link => link.path))).toEqual(['/finanzas/activos'])
    expect(executiveWorkspaces(grants, 'tesorería')).toEqual([])
  })
  it('supports accent-insensitive search and advanced navigation', () => {
    const grants = ['treasury.account:read']
    expect(executiveWorkspaces(grants, 'tesoreria').flatMap(group => group.links.map(link => link.path))).toContain('/finanzas/tesoreria')
    expect(executiveWorkspaces(grants, 'conciliación', true)).toEqual([])
  })
  it('removes hidden modules from every directory mode', () => {
    const grants = ['treasury.account:read', 'project:read']
    const hidden = new Set(['finanzas'])
    expect(executiveWorkspaces(grants, '', false, hidden).flatMap(group => group.links.map(link => link.path))).not.toContain('/finanzas/tesoreria')
    expect(executiveWorkspaces(grants, '', true, hidden).flatMap(group => group.links.map(link => link.path))).not.toContain('/finanzas/tesoreria')
  })
})
