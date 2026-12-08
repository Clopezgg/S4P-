import { CompanySettingsPage } from './CompanySettingsPage'
import { AccessManagementSettings } from './AccessManagementSettings'
import { ModuleConfigurationSettings } from './ModuleConfigurationSettings'
import './CompanySettingsWorkspace.css'

export function CompanySettingsWorkspace() {
  return (
    <div className="nx-page nx-company-settings-workspace">
      <CompanySettingsPage />
      <AccessManagementSettings />
      <ModuleConfigurationSettings />
    </div>
  )
}
