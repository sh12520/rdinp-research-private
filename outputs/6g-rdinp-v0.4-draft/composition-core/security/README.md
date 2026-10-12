# Composition security and wire-size gate

This gate applies the existing Day25 RFC 8785/JWS/COSE implementation to the
four RDINP composition messages and three terminal-record examples. It generates
a fresh P-256 test key, signs every object with both detached JWS ES256 and
detached COSE_Sign1 ES256, and
validates:

- correct signatures and property-order independence;
- payload tampering, wrong scope, wrong nonce and wrong key rejection;
- fixed 64-byte raw ES256 signatures;
- constrained-UDP COSE messages at or below the 1400-byte Profile limit;
- JWS sizes retained as HTTP-binding evidence, including any UDP violations.

Generated private keys are never written. The vector contains only the public
test key and must not be used as a production identity.

Run:

```powershell
pwsh -NoProfile -File .\Test-CompositionSecurity.ps1
```
