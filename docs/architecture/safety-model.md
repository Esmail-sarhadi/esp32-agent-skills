# Safety Model

Status: finalized (Phase 7). Enforcement: `hil/safety/policy.py`,
`hil/controllers/mock.py`, `hil/api/server.py`, `hil/controllers/remote.py`.
This page lists every rule and the test that proves it. Physical adapters
exist (`docs/architecture/physical-adapters.md`) but are **unverified**:
no rule below has been exercised against real hardware.

## Mandatory rules and their tests

| # | rule | enforced by | proven by |
|---|---|---|---|
| 1 | Power defaults to OFF; enabling needs a bounded duration | `SafetyPolicy.check_power_duration`, mock deadline auto-off | `test_power_defaults_to_off`, `test_power_enable_requires_and_enforces_a_bound`, `test_power_bounds_are_enforced_before_any_request` |
| 2 | Software emergency stop overrides every command; it is not physical protection | sticky estop in mock; API `/estop` | `test_emergency_stop_overrides_everything`, `test_estop_trips_over_http_and_is_sticky`, `test_tripped_estop_blocks_a_whole_job` |
| 3 | Every hardware action is bounded and timed out | power duration bounds, stimulus bounds, API body cap, remote request timeout | `test_stimulus_is_bounded`, `test_stimulus_duration_is_bounded`, `test_silent_agent_times_out` |
| 4 | Communication loss leads to a defined safe state | mock deadline auto-off; remote client raises instead of retrying | `test_power_enable_requires_and_enforces_a_bound` (deadline), `test_unreachable_agent_is_a_controller_fault` |
| 5 | Conflicting operations are refused; shared equipment is locked | `SafetyPolicy.acquire/release`, orchestrator bench lock | `test_resource_locks`, `test_bench_lock_conflict_blocks_and_names_the_holder`, `test_resume_conflict_while_the_bench_is_held` |
| 6 | Flash and power require explicit human authorization | job approval gates; engine `requires_approval` gate | `test_default_request_parks_at_build_gate`, `test_approvals_resume_through_both_gates`, `test_engine_level_approval_flags_do_not_open_the_job_gate`, `test_approval_required_definition_is_blocked_without_approval` |
| 7 | No arbitrary shell, path or URL can be expressed | closed action vocabulary; closed API request models; closed remote op set | `test_engine_action_vocabulary_is_exactly_these_actions`, `test_observation_sources_are_a_closed_set`, `test_api_request_models_cannot_express_shell_paths_or_urls`, `test_remote_adapter_covers_the_whole_controller_interface` |
| 8 | Every GPIO operation is validated against the board profile | `SafetyPolicy.check_gpio_pin/write`, SoC constraints | `test_reserved_pin_is_blocked`, `test_undeclared_pin_is_blocked`, `test_input_pin_cannot_be_driven`, `test_gpio_is_validated_against_the_profile_before_any_request` |
| 9 | A GPIO is never assumed to drive a relay or load directly | profiles declare directions; write refuses input/power/ground | `test_input_pin_cannot_be_driven`, board-profile schema `direction` enum |
| 10 | Unsafe conditions block (`SAFETY_BLOCKED`), not "retry harder" | engine maps refusals to BLOCKED; no automatic retry of refusals | `test_policy_refusal_ends_blocked_not_failed`, `test_inconclusive_evidence_never_becomes_passed` |
| 11 | Credentials stay outside the repo; logs redact secrets; local-only default | bearer token file/param, `AuditLog` redaction, loopback bind guard | `create_server` guard tests, `test_secrets_are_redacted_in_the_log`, `test_token_required_on_every_route_including_post` |
| 12 | Safety events reach the audit log | JSONL audit per request with error code | `test_secrets_are_redacted_in_the_log` (audit content), audit tests |
| 13 | Unsafe operations are never automatically retried | orchestrator retry table: only FAILED retries; BLOCKED/TIMED_OUT/INCONCLUSIVE do not | `test_policy_refusal_ends_blocked_not_failed`, `test_timeout_ends_timed_out_without_retry`, `test_inconclusive_evidence_never_becomes_passed` |
| 14 | Watchdogs and security features are never disabled to hide failures | no code path disables them (no such capability exists); documented rule | reviewed by absence; this table |
| 15 | Irreversible operations (eFuse, secure boot, encryption) need human approval | none implemented - cannot be triggered at all today | absence of the capability is the current mitigation |
| 16 | Simulated and real evidence never mix | evidence writer records `evidence_level`; hardware `not_performed` for mocks | `test_record_labels_simulation_and_never_claims_hardware`, `test_simulated_agent_claim_is_refused` |

## Threat model

Assets: the DUT, the bench equipment (relays, instruments), credentials,
evidence integrity, the host machine.

Adversaries and failure sources:

| source | vector | mitigation |
|---|---|---|
| misbehaving agent | prompt injection through serial logs or project files drives a harmful action | closed action vocabulary; approval gates; profile-validated pins; duration bounds; no shell passthrough |
| compromised local process | calls the API or bench-agent port directly | bearer token, loopback-only bind, audit trail; the bench agent validates independently |
| operator mistake | drives a reserved/input pin, leaves power on | profile validation, mandatory duration bound, deadline auto-off, estop |
| falsified evidence | edited records or logs | raw files referenced by sha256; records validated against the schema on write; simulated vs bench separation |
| hardware fault | instrument returns garbage | measurements carry validity; inconclusive evidence can never become PASSED |

Residual risks, stated plainly:

- The software estop is only as good as the path to the agent; physical
  interlocks remain mandatory. The docs and the estop tests say so.
- The bench-agent side is specified here but implemented outside this
  repository; its own audit is part of the chain only when produced.
- Nothing in this repository has been validated against real hardware;
  every physical claim requires the Phase 8 validation procedure.
