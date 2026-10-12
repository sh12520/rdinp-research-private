# Day 25 figure catalog

## figure-01-signer-path.svg
- Purpose: compare end-to-end signer processing including JCS, protected structure construction and cryptographic signing.
- Error bars: 95% normal-approximation CI of the mean over 300 samples.
- Notice: algorithm and format costs must be interpreted per message size.
- Decision: select interoperable profiles without treating host means as deterministic bounds.

## figure-02-signature-artifact-bytes.svg
- Purpose: compare detached wire artifacts before insertion into the JSON envelope.
- Error bars collapse because size is fixed for a profile and message class.
- Notice: COSE protected structures avoid verbose base64url JSON headers.
- Decision: retain COSE for constrained bindings.

## figure-03-wire-expansion.svg
- Purpose: show total signed-JSON expansion relative to unsigned JCS bytes.
- Notice: fixed signature overhead is proportionally largest for smaller messages.
- Decision: negotiate format in the binding/profile, never infer it from value syntax.

## figure-04-deadline-budget-p99.svg
- Purpose: show empirical P99 two-endpoint processing as a fraction of the 320 ms study deadline.
- Notice: low observed fractions establish feasibility only.
- Decision: add a certified maximum crypto-processing component to deterministic Profiles.
