# Figure catalog — V3-B0 attempt 3 PCAP fragmentation diagnosis

## Figure 1 — legacy payload size versus V3-B2 cap

- File: figures/figure-01-legacy-payload-vs-v3b2-cap.pdf
- Purpose: show whether the legacy finalization request and response fit within the new 1,000-byte application-payload limit.
- Data source: six exact message payload lengths in data/relay/relay-ledger.jsonl from archive SHA-256 1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c.
- Plotted variables: x is UDP application payload bytes; y identifies the three V3-B0 trials; circles are client B0_FINALIZE_REQUEST messages; squares are server B0_FINALIZE_ACK messages; dashed vertical line is 1,000 bytes.
- Caption requirements: state n=3 scenario-specific messages per type; values are exact bytes, not repeated-run estimates; the dashed line is the V3-B2 candidate limit.
- Observation: all six messages exceed the limit; requests are about 14.4 KB and ACKs about 2.9 KB.
- Interpretation: the legacy single-datagram transfer objects necessarily violated the candidate's bounded application-payload rule and were large enough to fragment on the observed 1,500-byte IP packets.
- Decision implication: keep V3-B2's per-sample messages and indexed certificate chunks, with a pre-send size gate.
- Uncertainty: no error bars are shown because these are exact observations from one run, not a sampled estimate; the figure does not show whether the target PMTU can carry a 1,000-byte payload.

## Figure 2 — captured fragment-record coverage

- File: figures/figure-02-fragment-record-coverage.pdf
- Purpose: show why a nonzero tcpdump packet count did not satisfy the strict PCAP gate.
- Data source: all 204 PCAP records in data/capture/qualification.pcap, parsed in memory from the same archived evidence.
- Plotted variables: observed PCAP record count by class: unfragmented IPv4/UDP, initial fragment with MF=1 and offset 0, and non-initial fragment with offset greater than zero.
- Caption requirements: total n=204 records; counts are exact; bars are captured records, not inferred packets transmitted on the wire.
- Observation: 198 records are unfragmented, six are first fragments, and zero non-initial fragments appear.
- Interpretation: the absence of non-initial fragments is consistent with the runner's udp port filter; the strict parser rejects a fragment rather than treating a partial UDP datagram as complete evidence.
- Decision implication: retain both the no-fragment message-size gate and exact capture validation; captured=received with zero kernel drops is not sufficient evidence of complete IP datagrams.
- Uncertainty: the PCAP cannot recover fragments excluded before delivery to tcpdump, so the figure does not assert the exact total number of IP fragments emitted on the path.
