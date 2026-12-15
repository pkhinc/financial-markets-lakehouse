resource "azurerm_role_assignment" "financial_role" {
  scope                = azurerm_storage_account.financial1992.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
}

data "azurerm_client_config" "current" {}
