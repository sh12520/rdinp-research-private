# Bounded two-direction retry argument

Let `B` bound every consecutive run of lost request datagrams and every
consecutive run of lost response datagrams. A request/response logical sample
uses `A=(B+1)^2` request attempts.

Partition the `A` request attempts into `B+1` consecutive blocks of length
`B+1`. Every block contains a delivered request, otherwise it would contain
`B+1` consecutive request losses. Therefore at least `B+1` requests reach the
server and produce at least `B+1` responses. Those responses cannot all be
lost, because that would contain `B+1` consecutive response losses. Hence at
least one response reaches the client by attempt `A`.

For `B=2`, nine attempts are sufficient. Eight are not sufficient: the request
trace `LLDLLDLL` respects the request bound and delivers only two requests; both
resulting responses may be lost while respecting the response bound. The V3-A2
composed worst-case trace is `LLDLLDLLD` with the first two generated responses
lost, so the response from attempt 9 is the first delivered response.

`tests/test_v3a.py` exhaustively enumerates every Boolean request-loss sequence
for `B=0,1,2` and every legal response-loss sequence for the resulting delivered
requests. This tests the finite combinatorial model. The 24 cross-host trials
test that the implementation and its evidence ledger conform to selected
boundary, ordinary and assumption-exceeding traces; they are not a substitute
for the argument above. `tests/test_v3a2_diagnostics.py` separately proves that
duplicate identities, missing identities and payload substitutions fail the
instrument-fidelity gate instead of being hidden by set projection.

The result is conditional. For every attempt whose request and response are not
selected for loss, the complete request delivery, server processing and
response delivery must finish before that same attempt's 250 ms local deadline.
A request not delivered by that deadline is treated as a request loss; a
request delivered without its response arriving by that deadline is treated as
a response loss. The argument also excludes crash and Byzantine behavior. If
the condition is violated, the implementation's safety obligation is bounded
failure, not eventual success.
