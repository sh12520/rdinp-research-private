# Server runbook

Expected server: Ubuntu 18.04, `/usr/bin/python3` 3.6.9, account `apple`, sudo
available interactively, and the previously verified `ip`, `tc`, `iptables`,
`conntrack`, and `tcpdump` tools.

The deployment archive name and SHA-256 printed in the delivery note are part
of the run authorization. Substitute them exactly below.

## 1. Deploy and run the unprivileged gate

Run as `apple`, without sudo:

```bash
cd /home/apple
sha256sum rdinp-day60-kernel-composition-20260920-v2.tar.gz
test ! -e /home/apple/rdinp-day60-kernel-v2
tar -xzf rdinp-day60-kernel-composition-20260920-v2.tar.gz
cd /home/apple/rdinp-day60-kernel-v2
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./verify_manifest.py .
bash ./linux/preflight.sh
```

Stop unless the final line includes:

```text
DAY60 KERNEL COMPOSITION V2 UNPRIVILEGED PREFLIGHT: PASS
```

The preflight does not create namespaces or run a trial.

## 2. Run the privileged matrix exactly once

First check that no study namespace exists:

```bash
sudo ip netns list
```

If any of `rdinp60-c`, `rdinp60-r`, or `rdinp60-s` exists, stop and inspect it.
When the list is clean, run exactly once:

```bash
cd /home/apple/rdinp-day60-kernel-v2
sudo bash ./linux/run-study-once.sh
```

Do not pipe, background, interrupt, or automatically retry this command. A
successful run ends with:

```text
DAY60 COMPOSITION PRIVILEGED MATRIX: COMPLETE
```

If it fails, do not edit evidence or rerun. Preserve the directory and report
the first error, file counts, failed trial ID and namespace state.

## 3. Validate and package once as `apple`

Only after the COMPLETE marker, run without sudo:

```bash
cd /home/apple/rdinp-day60-kernel-v2
bash ./linux/validate-and-package.sh
```

Success requires `valid=true`, `errors=[]`, 72/72 valid trials and 648/648 PCAP
records, followed by:

```text
DAY60 KERNEL COMPOSITION VALIDATION AND PACKAGING: PASS
```

The result is created inside the writable project directory:

```text
/home/apple/rdinp-day60-kernel-v2/rdinp-day60-kernel-composition-result.tar.gz
```

Download it before any later experiment.

## Hard constraints for a server-side Codex session

- Never use `run-study-once.sh`, `run-matrix.sh`, or `run-one-trial.sh` during
  deployment/preflight.
- Never run the privileged matrix more than once.
- Never rerun validation after it has created `data/kernel-validation.json`.
- Never delete, move, repair or overwrite raw evidence in place.
- Never modify scripts or plan files on the server.
- A failed matrix is evidence; archive it rather than converting it into a
  successful run.
