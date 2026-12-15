variable "storage_account_name" {
  type        = string
  description = "Azure Storage account name. Use the existing name when working with existing state."

  validation {
    condition     = can(regex("^[a-z0-9]{3,24}$", var.storage_account_name))
    error_message = "Use 3 to 24 lowercase letters and digits."
  }
}

variable "allowed_public_ips" {
  type        = list(string)
  description = "Public IPv4 addresses or CIDR ranges allowed to reach the storage account."
}
