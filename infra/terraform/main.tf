locals {
  image   = abspath("${path.module}/../../ubuntu-26.04-server-cloudimg-amd64.img")
  pubkeys = [for f in fileset("${path.module}/../keys", "*.pub") : trimspace(file("${path.module}/../keys/${f}"))]

  # VMware VMs (only the seed ISO is made here)
  vmware_nodes = ["worker2", "worker3"]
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

# --- Network ---

# Cluster network, routed through the X13.
# Internet: masquerade rule on the X13.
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
    ip = each.value.ip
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
    network_id = libvirt_network.route.id
  }

  console {
    type        = "pty"
    target_type = "serial"
    target_port = "0"
  }
}
