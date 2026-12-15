# 3GPP documents used by the testbed (not redistributed)

The files themselves are **not versioned**: `docs/3gpp/` is in `.gitignore` except this manifest. 3GPP owns the
redistribution rights. To reproduce a check, download the archive, verify its SHA-256 and unpack it into
`docs/3gpp/`.

Download URLs follow the pattern of the 3GPP specification archive
(`https://www.3gpp.org/ftp/Specs/archive/<series>_series/<spec>/<file>.zip`). The 2026-12-15 copies were added by the
owner, and the PDFs of TR 36.777 were provided by the owner. The source of each value is recorded in
`docs/3gpp-check.md`.

| File | Document | Version (date) | Release | Size (B) | SHA-256 | URL |
|---|---|---|---|---|---|---|
| `38331-j40.zip` | TS 38.331 NR; RRC protocol specification | V19.4.0 (2026-09) | 19 | 4561853 | `908f5db632f8a999e078a404791ed739a3a1004f619bf2fc20c1ffd9747718b3` | [38331-j40.zip](https://www.3gpp.org/ftp/Specs/archive/38_series/38.331/38331-j40.zip) |
| `38133-j60.zip` | TS 38.133 NR; requirements for support of radio resource management | V19.6.0 (2026-09) | 19 | 35334445 | `a4203e77fe0d44d7375f06a751da64915b36176d3562f22c8684e7fbec8e2e9c` | [38133-j60.zip](https://www.3gpp.org/ftp/Specs/archive/38_series/38.133/38133-j60.zip) |
| `38901-j50.zip` | TR 38.901 Study on channel model for frequencies from 0.5 to 100 GHz | V19.5.0 (2026-09) | 19 | 2798245 | `6c3d1e599fa4d9e64e3f29554270780f5f2c731caf3e53a209beead44b54da7b` | [38901-j50.zip](https://www.3gpp.org/ftp/Specs/archive/38_series/38.901/38901-j50.zip) |
| `36777-f00.zip` | TR 36.777 Enhanced LTE support for aerial vehicles | V15.0.0 (2017-12) | 15 | 12029710 | `c32c2f38aeda9ef0005407ebe15edfbb719cf6fdad0f45f3c81224c76fb11d4b` | [36777-f00.zip](https://www.3gpp.org/ftp/Specs/archive/36_series/36.777/36777-f00.zip) |
| `36777-f00_1.pdf` | TR 36.777, part 1 (PDF, the equations are readable) | V15.0.0 (2017-12) | 15 | 6410450 | `e232bad73f7fa82305eddb97abdbf5110fb4332047d8a9874aa5c4cbd2e0dd76` | provided by the owner |
| `36777-f00_2.pdf` | TR 36.777, part 2 (PDF) | V15.0.0 (2017-12) | 15 | 5749034 | `cd30de0977690e4ecc31e6752ce732dcf2e3014956da612f9f45cd52b73c92f3` | provided by the owner |

The `.docx`, `.doc` and `.xlsx` files in `docs/3gpp/` are the contents of these archives, unpacked.
