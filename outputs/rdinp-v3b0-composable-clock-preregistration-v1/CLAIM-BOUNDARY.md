# Claim boundary

Passing this package establishes only **design and model conformance** for the
V3-B0 certificate contract.

Even after a future cross-host V3-B0 run passes, the clock claim remains
conditional on the declared one-way-delay, timestamp-error and oscillator-drift
assumptions. It is not proof of global UTC correctness and not a generic network
clock guarantee.

This package does not establish:

- a live cross-host clock bound;
- generic network-loss or kernel-loss qualification;
- V3-B clock/loss/resource composition correctness;
- identity authentication or a digital signature;
- Byzantine resistance;
- discovery or mobility behavior.

The V3-A2 application-relay retry result, Day60 same-host kernel composition
result and Clock V2 calibration are supporting inputs with different evidence
classes. They must not be statistically pooled or relabeled as V3-B0 evidence.
