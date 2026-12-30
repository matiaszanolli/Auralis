# Defensive control verification · 30 December 2026

## Executive summary

At `c3bc74239`, **95 existing tests and three repository consistency checks passed**. No failed checks require triage in this sample. This is a limited verification of documented behavior. OWASP vulnerability discovery, adversarial testing and assessments of cryptographic strength were outside scope. An OWASP finding count is unavailable.

## Coverage and evidence

| Area | What the checks establish | Tests |
|---|---|---:|
| File paths in audio errors | Module errors use the intended path redaction behavior. | 12 |
| Fingerprint sidecars | The existing signing and reading fixtures agree on locally produced metadata and how to handle other entries. | 7 |
| Log formatting | String and non-string values follow the central formatting and home-directory redaction rules in `auralis/utils/logging.py`. | 29 |
| Browser and socket configuration | CSP connect sources, CORS and WebSocket host declarations agree in the policy fixtures. | 18 |
| Folder and home paths | Removed-folder and path-error logging checks pass, including the symlink fixtures. | 10 |
| Similarity errors | Public response formatting and server correlation identifiers match the tested contract. | 8 |
| WebSocket and scan events | Registered broadcast names and scanner progress callbacks match the expected structures. | 11 |

The browser checks measure policy consistency. The event tests measure wire compatibility. Neither establishes access-control coverage. The sidecar checks are functional regressions and do not evaluate the underlying algorithms.

## Dependency and build records

- `.github/scripts/check_pyproject_deps.py` confirmed 15 runtime dependencies with four documented exceptions.
- `.github/scripts/check_lock_matches_manifest.py` matched 19 manifest pins to the requirements lock and 60 locked packages to uv.lock.
- `.github/scripts/check_build_tools_locked.py` confirmed hash-locked build tools and hash checking on the release workflow's pip installs.

These checks establish reproducible declarations only. No version-advisory review was performed.

## Verification record

The following selection ran in the project environment with the default test fixtures.

```sh
.venv/bin/pytest -q --timeout=25 -m 'not slow' tests/auralis/io/test_module_error_path_redaction_4806.py \
  tests/auralis/library/test_sidecar_signature_6522.py \
  tests/auralis/utils/test_log_sanitize*.py \
  tests/auralis/utils_module/test_log_home_redaction_6189.py \
  tests/backend/test_origin_policy_single_source.py \
  tests/backend/test_removed_folder_log_paths_5990.py \
  tests/backend/test_similarity_error_redaction.py \
  tests/backend/test_ws_broadcast_type_registry_contract.py \
  tests/backend/test_scan_progress_callback.py \
  tests/backend/test_log_home_symlink_and_path_errors_6537.py
```

## Disposition

No change is recommended solely from these results. Keep the existing checks in CI and report this coverage separately from ranked engineering findings.
