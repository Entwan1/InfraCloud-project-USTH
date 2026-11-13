# keys

Public SSH keys added to the VMs (`<name>.pub`).

```
ssh-keygen -t ed25519 -f ~/.ssh/usth_ed25519
cp ~/.ssh/usth_ed25519.pub infra/keys/<name>.pub
```
