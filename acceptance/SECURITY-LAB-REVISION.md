# Security laboratory revision 3

This is not a commercial release or RC. The original beta.2 packages and main remain frozen.

- Prior Lab 2 build 49584086081 passed both package tests. A second build 49585839843 from 8d357c2 passed both package tests but reused the same version string. Keep artifact/run identity distinct.
- Regression 49585839858: Linux 650/650; Windows 649/650, with one WinError32 removing restored.sqlite3 in test_hr_capacity. The three dedicated connection tests passed. No assertion failures reported.
- Lab 3 uses a new version string and versioned distribution payload. Fix the remaining explicit connection lifetime in the HR restoration test; assert the connection is closed and remove the restored copy while still in the test. No production HR recovery implementation change: hr_recovery.verify already closes its read-only connection.
- Require fresh full Windows and Linux regression and both package jobs before moving to final acceptance. The package checks and regression are independent; package success alone does not authorize distribution.
- Further gates: exact package hashes, actual runtime concurrency/recovery, dependency and native security review, redistributable notices, physical Windows/LAN, signature, commercial/legal approval.
