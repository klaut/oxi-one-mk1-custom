# Historical build evidence

These gzip files preserve exact historical audit/capture bytes. The original
builders use their hashes, release identity and acceptance fields to guard the
dependency chain. The clean build expands them into its own `work/analysis`
directory. They are historical inputs, not evidence that a fresh run has passed.

`SOURCE_SHA256SUMS` pins every compressed input. All historical source files
referenced by the current release’s protected source checks are supplied without
modification. The Custom16 MIDI capture is a small regression fixture showing
that an earlier clock model passed while its device result failed; it is not a
Custom21 capture. No personal saved project or pattern backup is included.

Fresh evidence is produced by `build.py --test`; see [BUILD.md](../BUILD.md).
