# Lab 5 release decision gates — status 2026-12-15

Frozen source 03f2aa893759026753eca6dae8c528bdf7ecd38e, build 49657272975. Offline and Portable only; Online excluded. Schema 112. No new build requested.

| Gate | Evidence | Status |
|---|---|---|
| Locked source regression | 49657748964 Windows 661/661, dedicated 11/11 Windows/Linux | passed in CI |
| Install/upgrade/reject | 49657272975 both jobs, 3/3 rejection tests | passed in CI |
| Exact package workload/OSV/RECORD | 49658583168 both jobs | passed in stated scope |
| Reconciled original artifacts | 49659989993 | passed |
| Notice collection | 49661624971 Offline, independent exact Portable; common 64 texts | collected, no legal decision |
| CycloneDX 1.6 formal validation | 49663834285; official schema revision 55343ba19dee1785acf1ce9191540d5fd7b590db, 158 Offline and 156 Portable component entries; artifact 16937871026 | passed for schema only; inventory remains partial |
| Exact package XML acceptance | 49668412555, 12 tests per edition plus comparison against pinned publisher lxml wheel | running; no pass claimed |
| Security disposition | Native and vendored components, advisory scope still provisional | open |
| Redistribution obligations | Review matrix, source/notice and asset rights | open |
| Physical pilot | 33 controls template format 2, all not_run | open |
| Signed release identity | Authenticode and exact signed hashes; reconcile affected evidence | open |
| Commercial/legal approval | Competent sign-off, scope, fiscal/labour/privacy, support policy | open |

Lab 5 stays frozen as preferred unsigned test candidate. Do not mark RC or commercial authorization solely because automated gates passed. No production data. Enterprise remains deferred until Local closure. If a necessary correction is identified, create distinct version and repeat impacted acceptance. Avoid repetitive rebuilds without concrete defects.

## Preservation of frozen evidence

Original unsigned test artifacts expire 2026-12-22 UTC: Offline 16935635345 (21:59:08; SHA256 9b327978c06af223ab116a4f9cef418b16f433dd5d23efad63a4a6eb8aa0604f), Portable 16933159521 (21:58:03; SHA256 40570d66970828320e0837e93c1e58cccf46db283e155d60509257d30ea82a20). Preserve exact outer ZIP bytes and verify the inner packages using the pinned hashes in acceptance/exact_lab5_load.py; preserve associated CI evidence without repacking. This is a preservation requirement, not proof that a durable copy has been created. Do not substitute newly rebuilt packages for frozen originals. Validated SBOM artifact 16937871026 expires 2027-03-15 22:30:33 UTC. No release authorization.
