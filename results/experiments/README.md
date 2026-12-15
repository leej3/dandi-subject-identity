# What the CLI actually did

The [CLI trials](cli.csv) compare 37 synthetic cases per control.
Each passed its expected exit and placement checks.
No trial changed an earlier NWB file or added one after a refusal.
These deliberately selected cases test behavior and cannot estimate prevalence.

| Control | Accepted | Subject refusal | Session refusal | File already exists |
| --- | ---: | ---: | ---: | ---: |
| 0.85.0 | 36 | 0 | 0 | 1 |
| PR at `7ef60307` | 22 | 12 | 2 | 1 |
| Local proposal | 10 | 24 | 2 | 1 |

In both synthetic Dandiset patterns, the released CLI grouped distinct IDs in either arrival order.
The proposal stopped all four additions before writing.
It also blocked a genuine repeat under a hyphenated label until we supplied the earlier file.
An ordinary alphanumeric label hid a conflicting ID from all three controls.

The [default naming trials](defaults.csv) explain why these counts depend on the command.
When we added two sessions for the same ordinary ID one at a time, every control omitted the session label and refused the second copy because the path existed.
Together the same inputs produced two files with session labels.
The main trials explicitly require the session field.

## Does normal organization populate a useful cache?

The [cache trials](cache.csv) used a new process for the second invocation.
- A separate probe found cached metadata for the proposal in 1/4 explicit modes after ordinary organization (symlink).
- Automatic mode selected symlink here and found the cached record.
- After deliberate priming at the organized path, 4/4 modes gave hits, yet the CLI still refused all four repeats.
- After changing the content, 0/4 modes gave hits.

A primed conflicting ID was detectable, so a hit alone cannot authorize reuse.

A separate version-change test recovered 0/4 primed release entries with the staged proposal.
These builds have different cache tokens.
On readable misses the ordinary metadata getter made 4 NWB open attempts per file.
The cache-only probe made none.
A visible unavailable annex link blocked reuse, while omitting the folder entirely left nothing for the proposal to check.

See the [methods](../../experiments/README.md) and [run record](provenance.json).
