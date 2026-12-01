# V30.0 PRO release qualification

Status: NOT production-approved. This checklist must be completed against one immutable candidate commit and its actual binary hashes.

## Verified baseline
- QA1 workflow 44316467709 succeeded (firmware, national map and five-image archive).
- QA1 was built with experimental RF disabled.
- Existing website routes support QA installation, not production release.

## Candidate gates
- [ ] RF MAX host checks, lint and security checks pass.
- [ ] Both opt-in and default firmware configurations compile for the T-Deck Plus.
- [ ] AETHER features that are advertised as shipped are implemented and tested; design-only features are explicitly excluded from release notes.
- [ ] Physical flash, boot, UI, offline map, restart and rollback/recovery on spare hardware.
- [ ] Two-node LoRa direct and relay testing; P1 Pro compatibility; Wi-Fi/browser and online relay testing.
- [ ] RF measurements: delivery ratio, airtime, receiver availability, energy per delivered message, and latency compared with QA1. No unsupported range claims.
- [ ] Applicable national radio compliance and device conformity reviewed; no automatic override of transmission limits.
- [ ] Security and privacy review, including authenticated delivery status and negative tests.
- [ ] All five immutable production artifacts independently verified and signed by authorized release owner; public-key fingerprint independently trusted.
- [ ] Production installer checks signature, artifact hashes, hardware identity and recovery compatibility; previous versions unchanged.
- [ ] Authorized owner approves exact commit and evidence, then publishes release.

Record actual evidence for each gate (commit, run or test report, device version, observed outcome). Missing evidence is a failure to qualify, not a pass. QA1 is not an emergency-use or production release.
