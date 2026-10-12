# Server runbook

This is a design-only package. On Ubuntu, run only:

```bash
cd /home/apple/rdinp-v3b0-composable-clock-preregistration-v1
bash ./linux/preflight.sh
```

Do not use `sudo`; do not create namespaces; do not attempt a formal network
run. A successful preflight must still end with both formal runs blocked.
