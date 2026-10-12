# V3-B2 host candidate trust-boundary review — note v1

Status: code-reading result for a disposable local candidate. This is not a penetration test, a security qualification, or approval to expose the protocol to an untrusted network.

## Confirmed from the current candidate source

1. `BoundedUdpPhaseClient` checks that a response arrives from the configured `(IP, UDP port)` peer. This is endpoint consistency, not cryptographic server authentication.
2. The candidate server's `B0_CERT_START` state stores run/trial/probe identifiers, a random challenge nonce, client IDs/boot ID, and probe records, but does not persist the source UDP peer address from the challenge request.
3. The v3b2 router passes the datagram peer to the bridge only so that responses can be sent back to that peer. `_BoundTransferLedger.begin` binds the transfer to run/trial/probe, challenge nonce, and client boot ID, but does not compare the sender's peer address to a stored challenge peer.
4. SHA-256 digests bind request, transcript, and certificate bytes. The candidate has no per-message signature or MAC and therefore does not prove who created those bytes.
5. The challenge nonce is random and helps bind later messages to current server state, but in this unauthenticated UDP design it is not proof of client identity if an attacker can observe or inject traffic.

## Claim boundary

The candidate can test bounded framing, duplicate semantics, evidence consistency, and fail-closed terminal outcomes in a controlled host experiment. It cannot support claims of peer authentication, anti-spoofing, confidentiality, authorization, or resistance to an on-path attacker. Source-IP/port matching alone would still not replace a cryptographic identity binding, and address pinning would complicate mobility/handover.

## Requirements for a future authenticated intent-negotiation profile

Before claiming secure 6G agent negotiation, a separately specified profile should define:

- a stable agent/key identifier and an authenticated key-discovery/trust policy;
- the exact signed canonical bytes, domain separation, protocol/version, audience, sender, receiver, negotiation ID, resource-offer digest, policy version, and expiry/lease binding;
- replay protection and idempotency interaction (a signature must not make a physical retry a new logical intent);
- key rotation/revocation and behavior when trust metadata is unavailable;
- whether UDP source endpoint changes are allowed, and how a signed/mobility-authorized endpoint update is distinguished from spoofing;
- the terminal agreement token that both sides can verify and the rule for an unknown COMMIT outcome;
- the wire-size and deadline cost of signatures/MACs, including the current 997-byte maximum chunk response. Adding authentication fields may invalidate the 1,000-byte profile and requires regenerating the vectors, PMTU requirement, capture formulas, and deadline model.

This note intentionally does not choose a signature algorithm or key-discovery standard. That choice belongs to the main research protocol and needs threat-model, deployment, and standards review; it must not be smuggled into this clock-transfer experiment.

## Size/deadline consequence of per-message authentication

The current maximum chunk response is already 997/1,000 bytes, leaving only 3 bytes. A parameterized example that adds a nested `auth` object to every request/response demonstrates the tradeoff (the current closed schema rejects this field; the numbers are only canonical-size arithmetic):

| Placeholder envelope | Raw chunk | Chunks | GET model | Margin at 1,200 ms | Client collectors (current 2,575) | Server digest inventory (current 4,000) |
|---|---:|---:|---:|---:|---:|---:|
| 16-char key ID + 16-byte proof | 300 B | 219 | 1,072.14 ms | 127.86 ms | 2,959 (+384) | 3,705 (fits) |
| 32-char key ID + 32-byte proof | 273 B | 241 | 1,147.99 ms | 52.01 ms | 3,223 (+648) | 4,035 (+35) |
| 32-char key ID + 64-byte proof | 240 B | 274 | 1,261.98 ms | −61.98 ms | 3,619 (+1,044) | 4,530 (+530) |

The GET calculations preserve the original assumed endpoint work and therefore **omit authentication CPU cost**. They are optimistic network/serialization sensitivities, not algorithm measurements. The table shows why authentication placement must be designed before freezing chunk size, deadlines, and memory caps: all three examples exceed the present client collector cap, while the latter two also exceed the server digest cap. A per-message signature may exceed the 1.2 s candidate even before cryptographic work is counted. An authenticated session, signed agreement root, or selective message authentication are alternatives to analyze, not decisions made here.

### Lower-overhead session-tag placeholders (not selected)

The next table models a smaller hypothetical `auth.tag` on every request and response, with an optional already-established session label. It is still only canonical-size arithmetic: the session-establishment exchange, key ID/epoch policy, replay window, authentication CPU, and cryptographic strength are not specified or charged. “Tag only” assumes an authentication context already exists outside these messages and is not a deployable standalone profile.

| Placeholder shape | Added to full chunk at 351 raw B | Raw chunk / chunks | GET bound | Margin at 1,200 ms before crypto | Client collectors (cap 2,575) | Server digest inventory (cap 4,000) |
|---|---:|---:|---:|---:|---:|---:|
| 32-byte tag only | 62 B | 306 B / 215 | 1,057.49 ms | 142.51 ms | 2,911 (+336) | 3,645 (355 spare) |
| 16-char session label + 32-byte tag | 87 B | 288 B / 228 | 1,103.26 ms | 96.74 ms | 3,067 (+492) | 3,840 (160 spare) |
| 32-char session label + 32-byte tag | 103 B | 276 B / 238 | 1,137.76 ms | 62.24 ms | 3,187 (+612) | 3,990 (10 spare) |

All three models miss the 1,000 ms GET ceiling before crypto work. At 1,200 ms they leave 62–143 ms under the same unmeasured path/service assumptions, still with no endpoint authentication cost included; all exceed the present client collector cap, and the 32-character-label case nearly consumes the server digest cap. This does not establish that a session MAC is feasible: a real design must account for authenticated context setup, key epoch/rotation, peer binding, replay state, algorithm CPU, and exact tag coverage. In particular, the wire authenticator must bind the negotiation/session and logical-operation identity while defining how each physical copy ordinal is authenticated without changing retry idempotency. The machine-readable arithmetic is in `v3b2-size-deadline-calculation-candidate-v1.json`; its consistency test checks every listed size, deadline, and inventory value.

## Authentication-placement options for a future intent profile

This is a coverage review, not an algorithm or deployment decision. The security boundary matters to resource negotiation because an unauthenticated forged COMMIT/RELEASE can change resource state; a signed final document alone does not protect the live reservation transition.

| Option | What it can authenticate | Important residual gap | Deterministic/resource cost to measure |
|---|---|---|---|
| Signature or MAC on every message | The exact sender, receiver, profile, operation, and payload when those fields are covered and the verifier has a trusted key | Key discovery/revocation and replay semantics still need definition | Repeated proof bytes, generation/verification WCET, larger packets/chunk counts, per-message replay state |
| Authenticated session plus per-message tag | Each message within an established session/key epoch; can amortize identity material | Session establishment, key rotation, restart, and endpoint migration can invalidate or misbind the session | Handshake deadline, tag bytes on every copy, crypto WCET, session/replay table bounds |
| Signed agreement root plus authenticated control path | The final canonical agreement and all chunked bytes whose digest is committed by that root | By itself it does not authenticate PROPOSE/PREPARE/COMMIT/ABORT or prevent spoofed resource-state changes and denial of service | Root signature creation/verification, agreement-object size, chunk integrity, and a separately authenticated control channel |
| Digest only (current prototype) | Byte equality/content integrity against a digest already trusted by the verifier | No sender identity, authorization, anti-spoofing, or hostile-path replay protection | Low cryptographic overhead, but insufficient for production resource reservation |

For an intent-negotiation protocol, any eventual authenticated profile should at minimum cover every state-changing operation—proposal acceptance, provisional reservation, commit, abort/release, and status evidence—with a stable negotiation ID, sender/recipient, resource-offer digest, policy/version, expiry, and replay/idempotency identity. Bulk evidence may use a signed root only if the protocol also authenticates the control path and verifies the root before accepting evidence. Do not assume that authenticating only the final agreement makes the preceding reservation safe. The exact profile remains open pending a threat model, trust-discovery policy, and measured byte/WCET/resource budget.
