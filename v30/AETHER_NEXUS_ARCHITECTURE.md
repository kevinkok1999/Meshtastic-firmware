# AETHER NEXUS — V30 RF systems architecture (design candidate)
Status: design only, not a production or emergency-use claim. Base: QA1 and opt-in RF MAX. No website, release, or V1–V29 changes.

## Objective
Maximize authenticated end-to-end delivery within a fixed energy, latency and legally permitted airtime budget, not raw RF output. Keep the existing compatible LoRa waveform and baseline fallback. All new actions must be optional, bounded and measurable.

## Six coordinated subsystems
1. Radio health: passive RSSI/SNR, noise and packet-error observations; distinguish consumer congestion from RF problems; use existing RF MAX guarded recovery. Never retune in response to noise alone.
2. Context: maintain a small local, expiring table of observed links and outcomes, grouped by coarse location only with opt-in. Combine with offline maps for context, not claims about terrain attenuation; the existing map lacks elevation/obstruction data. Do not share precise locations by default.
3. Delivery fabric: select among mutually supported direct LoRa, existing mesh relay and existing Wi-Fi relay, with authenticated receipt and deduplication. No automatic new transport unless both ends support it. If no route, keep a bounded encrypted local queue with expiry, delivery status and user cancellation.
4. Message resilience: for larger payloads on capable peers, test optional application-level erasure recovery over authenticated encrypted fragments. Prefer native packets for short text. Cap extra airtime and memory; no coding of corrupted SX1262 frames; no unsupported raw IQ assumptions.
5. Energy and timing: existing regulatory scheduler and radio ownership remain authoritative. One radio owner, no simultaneous LoRa TX/RX. Use passive observations before active probing. Account for all retries, relays and control frames. Avoid starving receiver or ordinary messages. No unsynchronized modem changes.
6. Self-healing controller: choose from baseline, wait, permitted retry, known relay, store, or eligible alternate transport using confidence-aware delivery utility. Compare predicted and actual outcomes, age stale evidence, and fall back when evidence is weak. Only count authenticated recipient acknowledgment as delivered. Never report success based solely on queue acceptance.

## Differentiating experiment: shared uncertainty budget
Each message has a finite resource envelope (remaining permissible airtime, energy estimate, expiration, redundancy allowance) and each eligible path has estimated delivery probability, uncertainty, time and energy cost. Use conservative estimates, accounting for shared bottlenecks/correlated routes. The controller jointly selects the next action rather than allowing six independent optimizers to compete. A failed action updates its estimate and reduces the envelope; a confirmed receipt cancels redundant pending work. When evidence is sparse, favor the baseline. This is a proposed combination of existing technical principles, not a claim of patent novelty or proven range gain.

## Delivery states
Queued locally -> attempted -> relay accepted (if applicable) -> recipient confirmed. Expired and cancelled are distinct. Crash/reboot must not fabricate acknowledgment or silently resurrect expired traffic.

## Implementation gates
A. Host-only deterministic replay of link history, bounded scoring and counter discontinuities; compare against baseline on identical traces. No hardware writes.
B. Shadow-mode observation on the actual build; no changes to RF scheduling. Bound RAM/flash and log only privacy-safe counters. Confirm compatibility with P1 Pro.
C. Bench test of guarded RF recovery and relay selection with actual firmware. Confirm final dispatch hook and airtime accounting, radio ownership and restoration; measure on paired nodes.
D. Separate capability negotiation, encrypted queue and optional erasure recovery; preserve legacy path. Use existing authenticated transport, reviewed cryptography, replay rejection and bounded storage.
E. Controlled lawful field tests and comparative report; no release before signed artifacts and hardware qualification.

## Acceptance criteria
Compare packet delivery ratio, median and p95 latency, energy per confirmed message, total on-air duration, receiver availability, peak RAM, duplication and false delivery acknowledgments against QA1 in quiet and congested conditions. Predefine scenarios and record failures. Never claim improvements without data. Regulatory and security tests are hard gates, even when a candidate improves other metrics.

## References
- Semtech SX1262: https://www.semtech.com/products/wireless-rf/lora-connect/sx1262
- Delay-tolerant networking: https://www.rfc-editor.org/info/rfc4838/
- On-the-fly network coding: https://www.rfc-editor.org/rfc/rfc9407.html
- MeshCore reference: https://github.com/meshcore-dev/MeshCore/blob/main/docs/faq.md
