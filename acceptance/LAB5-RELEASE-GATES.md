# Lab 5 release decision gates — status 2026-12-15

Frozen source 03f2aa893759026753eca6dae8c528bdf7ecd38e, build 49657272975. Offline and Portable only; Online excluded. Schema 112. No new build requested.

| Gate | Evidence | Status |
|---|---|---|
| Locked source regression | 49657748964 Windows 661/661, dedicated 11/11 Windows/Linux | passed in CI |
| Install/upgrade/reject | 49657272975 both jobs, 3/3 rejection tests | passed in CI |
| Exact package workload/OSV/RECORD | 49658583168 both jobs | passed in stated scope |
| Reconciled original artifacts | 49659989993 | passed |
| Notice collection | 49661624971 Offline, independent exact Portable; common 64 texts | collected, no legal decision |
| Security disposition | Native and vendored components, advisory scope still provisional | open |
| Redistribution obligations | Review matrix, source/notice and asset rights | open |
| Physical pilot | 33 controls template format 2, all not_run | open |
| Signed release identity | Authenticode and exact signed hashes; reconcile affected evidence | open |
| Commercial/legal approval | Competent sign-off, scope, fiscal/labour/privacy, support policy | open |

Lab 5 stays frozen as preferred unsigned test candidate. Do not mark RC or commercial authorization solely because automated gates passed. No production data. Enterprise remains deferred until Local closure. If a necessary correction is identified, create distinct version and repeat impacted acceptance. Avoid repetitive rebuilds without concrete defects.
