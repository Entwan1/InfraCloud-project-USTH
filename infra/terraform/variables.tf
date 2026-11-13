variable "local_nodes" {
  description = "VMs on the X13"
  type = map(object({
    ip         = string
    vcpu       = number
    memory_mib = number
    disk_gib   = number
  }))
}
