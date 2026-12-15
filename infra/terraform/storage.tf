resource "azurerm_storage_account" "financial1992" {
  name                            = var.storage_account_name
  resource_group_name             = azurerm_resource_group.financial_markets.name
  location                        = azurerm_resource_group.financial_markets.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  is_hns_enabled                  = true
  access_tier                     = "Hot"
  allow_nested_items_to_be_public = false
  https_traffic_only_enabled      = true
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true
  network_rules {
    default_action = "Deny"
    ip_rules       = var.allowed_public_ips
    bypass         = ["None"]
  }
  tags = {
    project = "financial_platform"
  }
}
