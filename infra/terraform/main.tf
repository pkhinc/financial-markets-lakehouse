resource "azurerm_resource_group" "financial_markets" {
  name     = "rg-financial-markets-dev"
  location = "germanywestcentral"
  tags     = { project = "financial_platform" }
}
