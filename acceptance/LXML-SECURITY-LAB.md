# XML security correction laboratory

Branch from frozen Lab 3 source 211a1236d54a70990dfd1296e60e23f5b1366bb9. The original signed-off regression evidence and unsigned artifacts are immutable. Only direct dependency lxml changes (6.1.0 to 6.2.1); other transitive dependencies are resolved by existing lab workflow, not claimed byte-identical. No packaging or publication here.

Official maintainer advisories: GHSA-23p9-v872-36p9 explicitly covers 6.0.0 onward with fix 6.2.0; GHSA-59qx-3jjv-x996 description reports prior versions too; GHSA-27mw-m39x-fm32 and GHSA-p8vp-2pg3-qf7w list 6.1.3, so do not assert identical applicability to 6.1.0 Windows binaries. 6.2.0 includes native security backports; 6.2.1 fixes subsequent pull-parser regression. Sources: https://github.com/lxml/lxml/security/advisories and https://github.com/lxml/lxml/releases, https://pypi.org/project/lxml/6.2.1/ . Earlier OSV zero is limited to returned records, not proof of absence. No exploitability claim for ERP360. Evaluate safe XML handling, full business regression and actual native versions using hash-pinned publisher wheels. Future package requires distinct version, exact hashes, renewed acceptance and inventory.

Remaining native/security review, licensing and physical pilot are not cleared.
