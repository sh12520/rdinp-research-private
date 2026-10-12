# Server runbook — design/preflight only

This version contains no formal runner.

```bash
cd /home/apple/rdinp-v3b-composition-preregistration-v1
bash ./linux/preflight.sh
```

Required outcome:

```text
RDINP V3-B COMPOSITION DESIGN PREFLIGHT: PASS
FORMAL RUN: BLOCKED
```

Do not create namespaces, modify qdiscs/firewall rules or copy a previous clock
certificate into an input directory. The next implementation package will have a
new name and hash after V3-B0 and topology review.

