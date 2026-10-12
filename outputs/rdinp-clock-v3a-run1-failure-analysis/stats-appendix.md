# Statistical appendix

## Unit and completeness

- Unit of analysis: preregistered trial within one formal matrix run.
- Planned trials: 24.
- Client trial records observed: 10.
- Server-accepted trials: 9.
- Full independent runs: 0; the single run stopped early.

## Descriptive results

| Quantity | Value |
|---|---:|
| Client probe sends before stop | 265 |
| Relay request-ingress identities | 264 |
| Client-to-relay identities missing | 1 |
| Descriptive missing fraction | 0.003774 (0.377%) |
| Trial duration mean | 1280.695 ms |
| Trial duration sample SD | 967.432 ms |
| Trial duration median | 752.260 ms |
| Trial duration range | 240.974–2459.870 ms |

The missing-fraction denominator contains only traffic emitted before the
fail-fast stop and includes heterogeneous injected scenarios. It is not an
estimate of a stationary deployment loss rate.

## Inferential analysis

No inferential test, confidence interval, effect size or multiple-comparison
procedure was performed. There is one incomplete sequential run, no independent
replicate of the full matrix and no comparable control run. Any such statistic
would imply unsupported generalization.
