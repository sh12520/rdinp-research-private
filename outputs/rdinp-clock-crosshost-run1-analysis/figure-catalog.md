# Figure catalog

## Figure 1 — `figures/figure-01-probe-outcomes-rtt.svg`

- **Purpose:** show where the failed probes occurred and whether successful
  RTT variation approached the 2 s timeout.
- **Data:** 25 planned sequences; 21 timestamps from
  `sources/client-certificate.json`.
- **Encoding:** the outcome strip marks responses in blue and timeouts in
  orange; the lower panel plots RTT only for successful probes.  Timeout marks
  are censored and are not plotted as 2000 ms RTT observations.
- **Observation:** four failures occur at 3, 11, 22 and 23, while all successful
  RTTs remain below 8 ms.
- **Implication:** increasing a 2 s timer cannot explain or repair the failure;
  bounded retransmission is the relevant mechanism.
- **Caveat:** a single temporal run cannot estimate a stable loss rate.

## Figure 2 — `figures/figure-02-offset-intervals.svg`

- **Purpose:** inspect consistency of the successful clock-offset intervals.
- **Data:** 21 successful four-timestamp samples.
- **Encoding:** each blue segment is one sample interval; black points are
  midpoints; the shaded region is their common intersection; red crosses mark
  sequences without an interval.
- **Observation:** all available intervals share `[39.714, 46.558] ms`.
- **Implication:** the received timestamps are internally compatible, but the
  missing samples keep the certificate invalid and motivate reliable evidence
  acquisition before profile-bound selection.
- **Caveat:** the figure is diagnostic, not a formal clock qualification.
