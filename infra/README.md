# infra

| VM | Host | IP | vCPU / RAM / disk |
| --- | --- | --- | --- |
| master | X13 (libvirt) | 10.42.1.10 | 2 / 3 GB / 20 GB |
| worker1 | X13 (libvirt) | 10.42.1.11 | 4 / 5 GB / 40 GB |
| worker2 | Windows PC (VMware) | Wi-Fi DHCP | 4 / 5 GB / 40 GB |
| worker3 | Windows PC (VMware) | Wi-Fi DHCP | 4 / 5 GB / 40 GB |

Login: `ubuntu` / `ubuntu`.

Network:
- X13 VMs: routed network `usth-route` (10.42.1.0/24) + NAT network `usth-nat` for Internet
- VMware VMs: bridged on the Wi-Fi
- static routes between both, set by Ansible

## 1. Master machine (example of Thinkpad X13 on CachyOS)

`ubuntu-26.04-server-cloudimg-amd64.img` at the repo root.

```fish
sudo pacman -S terraform

cd infra/terraform
terraform init

# mkisofs is needed by the provider but I already have xorriso which provides it, otherwise get mkisofs and skip it
mkdir -p ../.generated/bin && ln -sf /usr/bin/xorriso ../.generated/bin/mkisofs
PATH="$PWD/../.generated/bin:$PATH" terraform apply

# allow routing between the Wi-Fi and the VMs
sudo ufw route allow in on wlan0 out on virbr-usth
sudo ufw route allow in on virbr-usth out on wlan0

# Internet for the VMs: DHCP/DNS from the host (dnsmasq) + NAT to the Wi-Fi
sudo ufw allow in on virbr-usth-nat
sudo ufw route allow in on virbr-usth-nat out on wlan0

# seed ISOs for the Windows PC
virsh -c qemu:///system vol-download --pool default usth-worker2-seed.iso ../.generated/worker2-seed.iso
virsh -c qemu:///system vol-download --pool default usth-worker3-seed.iso ../.generated/worker3-seed.iso
```

## 2. Windows PC (worker2, worker3)

1. Download `ubuntu-26.04-server-cloudimg-amd64.ova` from
   https://cloud-images.ubuntu.com/releases/resolute/release/
2. VMware: File > Open > the `.ova`, name it `worker2`
3. Settings: 4 CPU, 5120 MB, disk expanded to 40 GB, network **Bridged**,
   CD/DVD = `worker2-seed.iso` (connect at power on)
4. Virtual Network Editor: VMnet0 bridged to the Wi-Fi adapter
5. Boot, log in, get the IP with `ip -br a`

Same for `worker3` (import the OVA again, don't clone).

## 3. Ansible

Fill in the IPs in `ansible/group_vars/all.yml`, then:

```fish
python3 -m venv infra/.venv
source infra/.venv/bin/activate.fish
pip install ansible-core

cd infra/ansible
ansible-playbook playbooks/site.yml
ansible-playbook playbooks/ping.yml
```

## Teardown

```fish
cd infra/terraform && terraform destroy
sudo ufw route delete allow in on wlan0 out on virbr-usth
sudo ufw route delete allow in on virbr-usth out on wlan0
sudo ufw delete allow in on virbr-usth-nat
sudo ufw route delete allow in on virbr-usth-nat out on wlan0
```

Windows: delete worker2 and worker3 in VMware.

## Notes

- The libvirt provider is pinned to 0.8.3 (0.9 has a different syntax).
- HDFS and Spark have no authentication: anyone on the Wi-Fi can access the cluster.
