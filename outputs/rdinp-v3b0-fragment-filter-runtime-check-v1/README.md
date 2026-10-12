# RDINP V3-B0 fragment-filter runtime check (candidate, offline only)

This small package checks whether the target Linux `tcpdump` can compile and apply the current candidate capture BPF against a synthetic classic PCAP using Linux cooked SLL (DLT 113). The fixture contains two unfragmented UDP packets on the test ports, a three-record fragmented UDP datagram (first, middle, last fragment), an unrelated UDP packet, and an unrelated non-UDP fragment.

Expected filter expression:

```text
ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))
```

On the Linux server, unpack the archive into a new, empty directory, then run:

```bash
bash ./linux/run-filter-check.sh
```

The script requires only Python 3.6+ standard library and `tcpdump`. It uses `tcpdump --version`, compiles the expression against the fixture link type with `tcpdump -d -r`, then reads the same fixture with the filter and requires exactly IDs `24577, 24578, 24579, 24579, 24579` (the two UDP ports plus every fragment of the test-port datagram). It must exclude IDs `24582` and `24583` (unrelated UDP and non-UDP fragment).

The check is offline and does not open sockets, create namespaces, use sudo, launch a live capture, or run the formal matrix. The PCAP lives in an automatically cleaned temporary directory. A pass verifies only candidate BPF compilation/matching on the installed `tcpdump` and SLL input format; it does not prove that the formal runner actually used this filter, that live capture delivered every fragment, or that a production PCAP is complete. Before any qualification run, the runner must record actual argv from `/proc/<tcpdump-pid>/cmdline`, and a real capture must still fail closed if a fragment appears.

For local PCAP-builder validation on non-Linux systems (does not invoke tcpdump):

```powershell
python .\check_fragment_filter.py --self-test-build
```

Status: candidate only; D9 remains OPEN and V3-B0 remains `BLOCKED_NOT_QUALIFIED`.
