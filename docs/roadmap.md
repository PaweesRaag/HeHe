# Roadmap

This is a prototype roadmap; unchecked items are planned, not implemented.

## Reliability
- [ ] Add explicit dry-run and inspect commands.
- [ ] Add queue/job inspection by ID.
- [ ] Add safe recovery tooling for failed and ambiguous jobs.
- [ ] Test corrupt payloads, interrupted uploads and worker restarts.
- [ ] Add structured logs and atomic response writes.

## CTF usability
- [ ] Add a Kali-side response viewer / wait command.
- [ ] Add completion notifications.
- [ ] Support multiple concurrent challenge sessions cleanly.
- [ ] Document supported file types and model limits.
- [ ] Provide token/cost summaries for every job.

## Engineering
- [ ] Expand CLI and worker test coverage.
- [ ] Add CI for both components.
- [ ] Add packaging and release instructions.
- [ ] Review data retention and remote file expiry behavior.
