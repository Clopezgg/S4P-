import { CompanySettingsPage } from './CompanySettingsPage'
import { AccessManagementSettings } from './AccessManagementSettings'
import { ModuleConfigurationSettings } from './ModuleConfigurationSettings'
import { RootOwnerSecuritySettings } from './RootOwnerSecuritySettings'
import './CompanySettingsWorkspace.css'

export function CompanySettingsWorkspace() {
  return (
    <div className="nx-page nx-company-settings-workspace">
      <CompanySettingsPage />
      <AccessManagementSettings />
      <RootOwnerSecuritySettings />
      <ModuleConfigurationSettings />
    </div>
  )
}
