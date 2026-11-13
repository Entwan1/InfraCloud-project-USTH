locals {
  image   = abspath("${path.module}/../../ubuntu-26.04-server-cloudimg-amd64.img")
  pubkeys = [for f in fileset("${path.module}/../keys", "*.pub") : trimspace(file("${path.module}/../keys/${f}"))]

  # VMware VMs (only the seed ISO is made here)
  vmware_nodes = ["worker2", "worker3"]

  # fixed MACs to match the NICs in cloud-init
  octet   = { for name, n in var.local_nodes : name => tonumber(split(".", n.ip)[3]) }
  mac_nat = { for name, o in local.octet : name => format("52:54:00:42:02:%02x", o) }
  mac_clu = { for name, o in local.octet : name => format("52:54:00:42:01:%02x", o) }
}

# --- Disks ---

resource "libvirt_volume" "base" {
  name   = "usth-ubuntu-26.04.qcow2"
  pool   = "default"
  source = local.image
}

resource "libvirt_volume" "disk" {
  for_each       = var.local_nodes
  name           = "usth-${each.key}.qcow2"
  pool           = "default"
  base_volume_id = libvirt_volume.base.id
  size           = each.value.disk_gib * 1024 * 1024 * 1024
}

# --- Networks ---

# Internet (default libvirt network not used: same subnet as our Wi-Fi)
resource "libvirt_network" "nat" {
  name      = "usth-nat"
  mode      = "nat"
  bridge    = "virbr-usth-nat" # fixed name, used by the ufw rules
  addresses = ["10.42.2.0/24"]
  autostart = true

  dhcp {
    enabled = true
  }
}

# Cluster network, routed through the X13
resource "libvirt_network" "route" {
  name      = "usth-route"
  mode      = "route"
  bridge    = "virbr-usth"
  addresses = ["10.42.1.0/24"]
  autostart = true
}

# --- cloud-init ---

resource "libvirt_cloudinit_disk" "local" {
  for_each  = var.local_nodes
  name      = "usth-${each.key}-seed.iso"
  pool      = "default"
  meta_data = "instance-id: ${each.key}\nlocal-hostname: ${each.key}\n"
  user_data = templatefile("${path.module}/cloud-init/user-data.yaml.tftpl", { pubkeys = local.pubkeys })
  network_config = templatefile("${path.module}/cloud-init/network-config.yaml.tftpl", {
    ip      = each.value.ip
    mac_nat = local.mac_nat[each.key]
    mac_clu = local.mac_clu[each.key]
  })
}

resource "libvirt_cloudinit_disk" "vmware" {
  for_each  = toset(local.vmware_nodes)
  name      = "usth-${each.key}-seed.iso"
  pool      = "default"
  meta_data = "instance-id: ${each.key}\nlocal-hostname: ${each.key}\n"
  user_data = templatefile("${path.module}/cloud-init/user-data.yaml.tftpl", { pubkeys = local.pubkeys })
}

# --- VMs ---

resource "libvirt_domain" "node" {
  for_each  = var.local_nodes
  name      = "usth-${each.key}"
  vcpu      = each.value.vcpu
  memory    = each.value.memory_mib
  cloudinit = libvirt_cloudinit_disk.local[each.key].id
  autostart = true

  cpu {
    mode = "host-passthrough"
  }

  disk {
    volume_id = libvirt_volume.disk[each.key].id
  }

  network_interface {
    network_id = libvirt_network.nat.id
    mac        = local.mac_nat[each.key]
  }

  network_interface {
    network_id = libvirt_network.route.id
    mac        = local.mac_clu[each.key]
  }

  console {
    type        = "pty"
    target_type = "serial"
    target_port = "0"
  }
}
