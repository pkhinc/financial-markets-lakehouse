resource "azurerm_storage_container" "raw_data_finance" {
  name                  = "raw-data"
  storage_account_id    = azurerm_storage_account.financial1992.id
  container_access_type = "private"
  depends_on            = [azurerm_role_assignment.financial_role]
}
