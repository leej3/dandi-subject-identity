# How many lookups does a dropped folder need?

With `--archive-lookup`, the revised CLI reused a five-recording folder with two verified cache hits, two local metadata reads and one simulated archive response.
It refused the addition when we omitted the flag or supplied a conflicting response.
All earlier files and link targets stayed unchanged.

| Folder | Archive test | Cache hits | Local reads | Simulated GETs | Exit | Added |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| mixed | off | 2 | 1 | 0 | 1 | 0 |
| mixed | match | 2 | 2 | 1 | 0 | 1 |
| mixed | first-conflict | 2 | 1 | 1 | 1 | 0 |
| dropped-5 | off | 0 | 0 | 0 | 1 | 0 |
| dropped-5 | match | 0 | 0 | 5 | 0 | 1 |
| dropped-5 | first-conflict | 0 | 0 | 1 | 1 | 0 |
| dropped-5 | last-conflict | 0 | 0 | 5 | 1 | 0 |
| dropped-43 | off | 0 | 0 | 0 | 1 | 0 |
| dropped-43 | match | 0 | 0 | 43 | 0 | 1 |
| dropped-43 | first-conflict | 0 | 0 | 1 | 1 | 0 |
| dropped-43 | last-conflict | 0 | 0 | 43 | 1 | 0 |
| dropped-100 | off | 0 | 0 | 0 | 1 | 0 |
| dropped-100 | match | 0 | 0 | 100 | 0 | 1 |
| dropped-100 | first-conflict | 0 | 0 | 1 | 1 | 0 |
| dropped-100 | last-conflict | 0 | 0 | 100 | 1 | 0 |

With every recording dropped, the command issued one GET per file until it reached a mismatch or checked every recording.
The conflict controls change the participant on the first or last request, independent of path order.
The mixed folder has only one dropped file.
On refusal, the number of local reads can vary with the order in which the CLI checks paths.

Each row represents one invocation using an ambiguous subject label, a fresh session, copy mode and one worker.
We cleared the isolated cache before each invocation, then primed two organized paths for the mixed case only.
We counted a metadata call as a hit only when it did not open the earlier NWB file.
The [raw counts](trials.csv) distinguish metadata reads from repeated file opens.
We compared the digest and placement of each successful copy and checked all earlier file digests and link targets after every call.

We used temporary private git-annex repositories and generated dropped links from SHA-256 digests of synthetic NWB files.
The CLI exercised its real metadata cache and local reader while the test supplied synthetic HTTP responses.
A socket guard prevented network access.
These counts describe the selected cases and cannot estimate network latency or the frequency of dropped files.

## Reproduce from the audit root

The [runner](../../mixed.py) uses the local pinned CLI checkout.
The offline verification command checks the saved outcomes, hashes and report without importing that checkout.

```sh
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.mixed --cli "$CLI" --out scratch/mixed
pixi run --locked python -m followup.mixed --verify --out followup/results/mixed
```
