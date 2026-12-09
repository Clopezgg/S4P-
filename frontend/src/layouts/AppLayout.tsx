import { useMemo, useState } from 'react'
import { Outlet } from 'react-router-dom'
import { Sidebar } from './Sidebar'
import { Topbar } from './Topbar'
import { NavList } from './NavList'
import { BottomNav } from './BottomNav'
import { QuickCreate } from './QuickCreate'
import { MobileCompanyPicker } from './MobileCompanyPicker'
import { SapWorkstation } from './sap'
import { filterNavGroups } from '../app/navigation'
import { Button, CommandPalette, Drawer, type CommandItem } from '../design-system'
import { useAuth } from '../features/auth/auth-context'
import { useActiveCompany } from '../hooks/useActiveCompany'
import { useTheme } from '../theme/theme-context'
import { useModuleVisibility } from '../hooks/useModuleVisibility'
import { useOnlineStatus } from '../hooks/useOnlineStatus'
import { globalSearch } from '../services/searchService'
import { displayUserName } from '../utils/identityLabels'
import './AppLayout.css'

/**
 * AppLayout: shell moderno por defecto; en la familia SAP GUI delega toda la
 * composición visual a SapWorkstation (presentación), sin duplicar Router,
 * Outlet, auth, permisos ni datos.
 */
export function AppLayout() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [quickCreateOpen, setQuickCreateOpen] = useState(false)
  const { activeCompanyId } = useActiveCompany()
  const { activeFamily } = useTheme()
  const { user, logout } = useAuth()
  const isSapGui = activeFamily === 'sap-gui'
  const hiddenGroups = useModuleVisibility()
  const online = useOnlineStatus()
  const visibleGroups = useMemo(() => filterNavGroups(user?.permissions, hiddenGroups), [user?.permissions, hiddenGroups])

  const commandItems = useMemo<CommandItem[]>(
    () =>
      visibleGroups.flatMap((group) =>
        group.items.map((item) => ({
          id: item.path,
          label: item.label,
          group: group.label,
          path: item.path,
        })),
      ),
    [visibleGroups],
  )

  const searchRemote = useMemo(() => {
    if (!activeCompanyId) return undefined
    const companyId = activeCompanyId
    return async (query: string): Promise<CommandItem[]> => {
      const results = await globalSearch(companyId, query)
      return results.map((result) => ({
        id: result.id,
        label: result.label,
        group: result.group,
        path: result.path,
      }))
    }
  }, [activeCompanyId])

  if (isSapGui) {
    return <SapWorkstation />
  }

  return (
    <div className="nx-app-shell">
      <Sidebar />
      <div className="nx-app-shell__main">
        <Topbar onOpenNav={() => setMobileNavOpen(true)} />
        {!online ? (
          <div className="nx-connectivity-banner" role="alert" aria-live="assertive">
            Sin conexión · Puedes consultar la pantalla cargada, pero S4P no enviará pagos,
            gastos ni otros cambios hasta recuperar una conexión segura.
          </div>
        ) : null}
        <main className="nx-app-shell__content">
          <Outlet />
        </main>
      </div>
      <BottomNav
        onOpenMore={() => setMobileNavOpen(true)}
        onQuickCreate={() => setQuickCreateOpen(true)}
      />
      <QuickCreate open={quickCreateOpen} onClose={() => setQuickCreateOpen(false)} />
      <Drawer
        open={mobileNavOpen}
        title="Navegación"
        side="left"
        onClose={() => setMobileNavOpen(false)}
      >
        <MobileCompanyPicker onSelected={() => setMobileNavOpen(false)} />
        <NavList variant="drawer" onNavigate={() => setMobileNavOpen(false)} />
        <div className="nx-drawer__footer">
          <div className="nx-drawer__user">
            <span className="nx-drawer__user-name">{displayUserName(user?.fullName, user?.email)}</span>
            {user?.roles?.[0] ? (
              <span className="nx-drawer__user-role">{user.roles[0]}</span>
            ) : null}
          </div>
          <Button
            variant="secondary"
            onClick={() => {
              setMobileNavOpen(false)
              logout()
            }}
          >
            Cerrar sesión
          </Button>
        </div>
      </Drawer>
      <CommandPalette items={commandItems} searchRemote={searchRemote} />
    </div>
  )
}
