# V3-A run 1 immutable disposition

## Source evidence identities

- Windows client partial-failure archive SHA-256:
  `608cd301d2018e4164b1ed636b4ba2e7fcf4e1584febdbe14478b06d2ea18911`
- Ubuntu host partial-failure archive SHA-256:
  `a175724f355b293289bb77c28a4cdd6eb77d5dd075bc142e05091341bc6015f5`
- Paired failure-analysis bundle SHA-256:
  `515f5e3ef317207d388bb973a96b22681bac03db6f97092eb092768a11586682`

All five hash-chained ledgers passed verification. Client, relay and server used
the same run ID, plan digest and package manifest digest.

## Frozen finding

Run ID `v3a-260d096c71454c0a85b51d9235bd1386` stopped at
`V3A-RESPONSE_DROP_1-R2`. The only missing five-part identity was sequence 13,
attempt 1 for that trial. It existed in the client send ledger after `sendto()`
returned and was absent from relay request ingress, server receive, server
response and relay response. All identities shared by adjacent layers had
matching payload SHA-256 values, and no extra or duplicate identity existed.

The scientifically bounded diagnosis is `CLIENT_TO_RELAY_INGRESS_GAP` at the
application-evidence boundary. No PCAP was captured, so the evidence cannot
attribute the physical cause to a Windows kernel/NIC, intervening network,
Linux receive path, queue or relay socket buffer.

## Permanent decision

- Formal qualification: **false**
- Run classification:
  `INVALID_CONFIRMATORY_RUN_UNCONTROLLED_INGRESS_GAP`
- Protocol qualification conclusion: **inconclusive**, not disproved
- Reuse, pooling, conversion to pass, or silent omission: **forbidden**

V3-A2 is a new preregistered package. Its result cannot alter this disposition.
