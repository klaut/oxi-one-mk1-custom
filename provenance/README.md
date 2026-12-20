# Historical build evidence

The gzip files preserve the exact bytes from earlier audits and recordings.
The builders check their hashes, firmware identities and results before
rebuilding the dependent patches. The clean build expands these inputs into
its own `work/analysis` directory.

[SOURCE_SHA256SUMS](../SOURCE_SHA256SUMS) pins every compressed input. The
Custom16 MIDI capture records an older clock model that passed its offline
checks but failed on the device. It is a regression fixture. Personal saved
projects and pattern backups are excluded.

Run the [full build and tests](../BUILD.md#run-the-full-tests) to generate
fresh evidence for Custom22.
