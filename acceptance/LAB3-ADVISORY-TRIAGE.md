# Lab 3 preliminary advisory triage

Run 49653932145 completed 2/2. Both manifests identify 18 upstream identities; setuptools 70.3.0 has 5 OSV records (GHSA-5rjg-fvgr-3xxf / PYSEC-2025-49, GHSA-h35f-9h28-mq5c / PYSEC-2026-3447, GHSA-xmj3-9gf7-h52w). Artifacts Offline 16932602851 and Portable 16931783576. 

Independent inspection of exact Portable inner ZIP SHA256 61b7ad2b3140166859cd0feb2346c43f4256204dcff77c51bda012b1392adac7 confirmed pip/_vendor/pkg_resources/__init__.py SHA256 bdb4c9d3faee5201b1423944aacaee16688d3d5ca1dadf6afb3c930d3d39df12, no full setuptools vendor directory; neither installed pip nor auxiliary pip 26.3 wheel includes setuptools/package_index.py, setuptools/command/egg_info.py or setuptools/wheel.py. The auxiliary wheel declares the same manifest versions. Separate setuptools 84.2.1 test fixture is not the vendored version. Proposed disposition only: candidate not affected because named vulnerable code absent, pending independent review; no blanket suppression.

References:
- https://github.com/pypa/setuptools/security/advisories/GHSA-5rjg-fvgr-3xxf
- https://github.com/pypa/setuptools/security/advisories/GHSA-h35f-9h28-mq5c
- https://github.com/pypa/setuptools/security/advisories/GHSA-xmj3-9gf7-h52w
- https://github.com/pypa/setuptools/blob/main/setuptools/command/egg_info.py
- https://github.com/pypa/setuptools/blob/main/setuptools/wheel.py

New exact-package workflow independently checks installed and auxiliary pip module scope and records actual cryptography OpenSSL, lxml libxml2/libxslt, Pillow feature versions, CPython SSL/SQLite/Expat/zlib/Tcl. Native advisories not yet evaluated; no complete SBOM or signed VEX. Frozen artifacts and main unchanged.
