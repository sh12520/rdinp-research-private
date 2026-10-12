# Server runbook

Run each phase once as the ordinary user from the package root:

```bash
bash ./linux/preflight.sh
bash ./linux/run-once.sh
bash ./linux/validate-and-package.sh
```

Expected final markers:

```text
RDINP COMPOSITION SECURITY UNPRIVILEGED PREFLIGHT: PASS
RDINP COMPOSITION SECURITY SERVER RUN: COMPLETE
RDINP COMPOSITION SECURITY VALIDATION AND PACKAGING: PASS
```

Do not use sudo. Do not rerun after `data/security-run` exists. If a phase
fails, preserve the directory and report the exact error instead of deleting or
overwriting it.

