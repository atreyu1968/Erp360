# Consolidated Lab 5 evidence

The reconciler checks the exact original outer ZIP digests (five artifacts), internal package identity and checksums, portable CRC and lock, 29 versions across the runtime, native and OSV inventories, Offline wheel hashes, counts, upgrade, rejection cases, and scope findings. It never executes a binary or authorizes release. Use original ZIPs as downloaded, not extracted/repacked artifacts. CI retrieves the original ZIPs by immutable artifact ID; retention still applies.

Remaining gates: full locked source regression, physical 33-check pilot, native/vendored security disposition, licensing/legal review and authenticated signature. Source XML regression is 650/650 on each OS (run 49655434628), but not a substitute for Lab 5 full locked regression. No new package build.
