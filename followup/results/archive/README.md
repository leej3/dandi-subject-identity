# Can the revised command verify dropped recordings?

## Live public draft metadata

Without `--archive-lookup`, the command refused all 8 additions without a request.
With the flag, it accepted 4 of 4 matching repeats and refused 4 of 4 conflicting additions.
All existing links retained their exact paths and targets.
Each successful copy matched its incoming file byte for byte in the expected folder.
No refusal wrote a new NWB file.

| Case | Earlier links | Default exit | Flag exit | Requests | Default ms | Flag ms | Request ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| repeat-001460 | 2 | 1 | 0 | 2 | 9.9 | 225.3 | 211.2 |
| repeat-001706 | 2 | 1 | 0 | 2 | 8.8 | 198.9 | 187.1 |
| repeat-001092 | 3 | 1 | 0 | 3 | 8.9 | 341.0 | 327.8 |
| different-000246 | 1 | 1 | 1 | 1 | 8.4 | 96.2 | 86.3 |
| different-001250 | 1 | 1 | 1 | 1 | 9.0 | 104.3 | 93.3 |
| mixed | 2 | 1 | 1 | 2 | 9.5 | 199.2 | 186.6 |
| session-match | 1 | 1 | 0 | 1 | 9.4 | 119.2 | 108.4 |
| session-conflict | 1 | 1 | 1 | 1 | 8.3 | 94.7 | 85.6 |

In the two different-subject cases, we kept one recording from a shared folder and supplied the other ID.
The mixed case uses two recordings with different IDs and stops at the first contradiction.
The session cases use one earlier recording and a different filename for the incoming file.
Every earlier recording in each fixture is a dropped link.

We derived these annex keys from the recorded manifests.
The keys do not independently establish the content of public NWB files.
These tests cannot establish when users uploaded the recordings or how often the archive can help them.

The archive agreed with the exact path, SHA-256 and participant in 13 of 13 responses.
Of 5 requests with a recorded session ID, 5 returned the same session ID.
Median GET time was 91.3 ms, ranging from 82.6 to 148.3 ms.
The requests transferred 18,508 response body bytes.
The flag times exclude deliberate rate limiting.
These are individual Click invocations within one running process, with a fresh input path for each invocation.
A successful addition includes copying the file while a refusal can stop earlier.

## Independent synthetic content check

We hashed a synthetic NWB file, verified its annex key and dropped its content.
The command accepted a matching simulated response.
It stopped on 13 of 13 negative controls, including offline, missing, conflicting and changed assets.
This test made no network requests.

See [trials](trials.csv), [requests](requests.csv), [methods](../../archive/README.md) and [provenance](provenance.json).
