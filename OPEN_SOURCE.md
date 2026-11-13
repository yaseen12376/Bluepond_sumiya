# Open source and data sources

This file lists what the project is built from, where each part came from, and which data is real.
- **Packages:** versions and licenses were read on 13 Nov 2026 from the installed package metadata (pip and `node_modules`).
- **Models:** read with `ollama show <tag> --license`.

This repository has no license file of its own. Each part below belongs to its authors and keeps its own license.

## In short

- **Software:** open-source packages from PyPI and npm, almost all under permissive licenses (MIT, BSD, Apache-2.0, ISC, PSF, and OFL for the fonts). The exception is **PyMuPDF**, which is AGPL-3.0 or commercial. See [License notes](#license-notes).
- **AI models:** open-weight models pulled through Ollama (Apache-2.0 and MIT), plus PaddleOCR's OCR models (Apache-2.0).
  - Every model runs on this machine.
  - No claim content goes to an outside AI service.
- **Real data in the repository:** only eight openly licensed damage photos from Wikimedia Commons.
- **Made-up data:** the demo claim, its documents, the people and companies in it, the unit prices and the demo users.
- **Confidential client material:**
  - The PRD and the UI reference images are in the repository but private.
  - Real claim files are never committed.

## Python packages (backend)

Installed from [PyPI](https://pypi.org) with `pip install -r backend/requirements.txt`.

| Package | Version | License | Used for | Source |
|---|---|---|---|---|
| FastAPI | 0.136.0 | MIT | The web API | https://github.com/fastapi/fastapi |
| Uvicorn | 0.44.0 | BSD-3-Clause | The web server | https://github.com/Kludex/uvicorn |
| SQLAlchemy | 2.1.8 | MIT | The SQLite database | https://github.com/sqlalchemy/sqlalchemy |
| Pydantic | 2.12.5 | MIT | Request and response models | https://github.com/pydantic/pydantic |
| python-multipart | 0.0.26 | Apache-2.0 | File uploads | https://github.com/Kludex/python-multipart |
| PyJWT | 2.15.1 | MIT | Sign-in tokens | https://github.com/jpadilla/pyjwt |
| HTTPX | 0.28.1 | BSD-3-Clause | Calls to Ollama | https://github.com/encode/httpx |
| ReportLab | 5.1.0 | BSD (ReportLab Inc.) | The final report PDF and the synthetic demo documents | https://www.reportlab.com |
| PyMuPDF | 1.27.2.3 | AGPL-3.0 or Artifex commercial | Reading PDF pages and their text | https://github.com/pymupdf/pymupdf |
| opencv-python | 4.13.0.92 | Apache-2.0 | Photo quality checks | https://github.com/opencv/opencv-python |
| Pillow | 12.1.1 | MIT-CMU | Images and photo metadata | https://github.com/python-pillow/Pillow |
| NumPy | 2.4.3 | BSD-3-Clause (bundled parts: 0BSD, MIT, Zlib, CC0-1.0) | Arrays | https://github.com/numpy/numpy |
| RapidOCR | 3.10.0 | Apache-2.0 | OCR of scanned pages | https://github.com/RapidAI/RapidOCR |
| ONNX Runtime | 1.31.1 | MIT | Runs the OCR models | https://github.com/microsoft/onnxruntime |
| ImageHash | 4.3.2 | BSD-2-Clause | Near-duplicate photo checks | https://github.com/JohannesBuchner/imagehash |
| filetype | 1.2.0 | MIT | Detecting the type of an uploaded file | https://github.com/h2non/filetype.py |
| defusedxml | 0.7.1 | PSF | Parsing Office XML safely | https://github.com/tiran/defusedxml |
| openpyxl | 3.1.5 | MIT | Reading .xlsx spreadsheets | https://foss.heptapod.net/openpyxl/openpyxl |
| psutil | 7.1.3 | BSD-3-Clause | The GPU lock's check that its owner process is still running | https://github.com/giampaolo/psutil |
| pywin32 (Windows only) | 312 | PSF | Driving Microsoft Word to make PDF reading copies of .docx files | https://github.com/mhammond/pywin32 |
| pytest | 9.1.1 | MIT | Tests | https://github.com/pytest-dev/pytest |

Their own dependencies, such as Starlette and pydantic-core, come with them and keep their own licenses. `pip show <package>` lists them.

## JavaScript packages (frontend)

Installed from [npm](https://www.npmjs.com) with `npm install` in `frontend/`. The build bundles the runtime packages into `backend/static`.

| Package | Version | License | Used for | Source |
|---|---|---|---|---|
| react, react-dom | 19.3.1 | MIT | The UI | https://github.com/react/react |
| react-router | 7.18.5 | MIT | Page routing | https://github.com/remix-run/react-router |
| @tanstack/react-query | 5.106.1 | MIT | Fetching and caching data | https://github.com/TanStack/query |
| lucide-react | 1.70.0 | ISC | Icons | https://github.com/lucide-icons/lucide |
| @fontsource-variable/geist, @fontsource-variable/geist-mono | 5.3.0 | OFL-1.1 | Geist and Geist Mono fonts, © 2024 The Geist Project Authors | https://github.com/vercel/geist-font |
| @fontsource/instrument-serif | 5.3.0 | OFL-1.1 | Instrument Serif font, © 2022 The Instrument Serif Project Authors | https://github.com/Instrument/instrument-serif |

[Fontsource](https://fontsource.org) packages the fonts from Google Fonts.

These build tools are not shipped:
- Vite 7.3.7 (MIT)
- @vitejs/plugin-react 5.2.0 (MIT)
- Tailwind CSS and @tailwindcss/vite 4.3.4 (MIT). The CSS they generate is shipped.
- TypeScript 5.9.3 (Apache-2.0)
- @types/react and @types/react-dom 19.3.0 (MIT, from DefinitelyTyped)

## AI models (run on this machine)

**Language and vision models** were pulled from the [Ollama library](https://ollama.com/library) with `ollama pull <tag>`. The weights stay on this machine.

| Tag | Role | Size | License | Publisher | Where from |
|---|---|---|---|---|---|
| `qwen3.5:4b` | Classification by default (`MODEL_FAST`). On 13 Nov, :8000 used it for all reading (`/api/health`). | 4.7B, Q4_K_M | Apache-2.0 | Qwen team, Alibaba Cloud | https://ollama.com/library/qwen3.5 |
| `qwen3.5:9b` | The default extraction and photo model in `config.py` (`MODEL_EXTRACT`) | 9.7B, Q4_K_M | Apache-2.0 | Qwen team, Alibaba Cloud | https://ollama.com/library/qwen3.5 |
| `gemma4:12b` | Optional second opinion (`MODEL_SECOND`; `SECOND_OPINION` is off by default) | 11.9B, Q4_K_M | Apache-2.0 | Google DeepMind | https://ollama.com/library/gemma4 |
| `bge-m3` | Text embeddings (`MODEL_EMBED`) | 567M, F16 | MIT | BAAI | https://ollama.com/library/bge-m3 |
| `qwen3:4b-instruct-2507-q4_K_M` | Tried in the 7 Nov speed work; not a default | 4.0B, Q4_K_M | Apache-2.0 | Qwen team, Alibaba Cloud | https://ollama.com/library/qwen3 |

`qwen3.5-9b-tuned` and `gemma4-12b-tuned` are local variants made on this machine with `ollama create`. They use the same weights, and so the same licenses, as `qwen3.5:9b` and `gemma4:12b`, with different run settings. Neither is a default.

**OCR models.** RapidOCR downloads these into its package folder on first use. They are [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)'s PP-OCR models, converted to ONNX by RapidAI.

| File | Job | License | Where from |
|---|---|---|---|
| `PP-OCRv6_det_small.onnx` | Finding text | Apache-2.0 | https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/det/PP-OCRv6_det_small.onnx |
| `PP-OCRv6_rec_small.onnx` | Reading text | Apache-2.0 | https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/rec/PP-OCRv6_rec_small.onnx |
| `ch_ppocr_mobile_v2.0_cls_mobile.onnx` | Text direction | Apache-2.0 | https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx |

## Tools on this machine (not in the repository)

| Tool | License | Role |
|---|---|---|
| [Ollama](https://github.com/ollama/ollama) | MIT | Serves the models on `localhost:11434` |
| Microsoft Word | Proprietary; needs a licensed Office install | Makes PDF reading copies of .docx files through pywin32 (`DOCX_RENDERER=word`, the default). Word is skipped when a file has macros. When Word is skipped or fails, the app writes a plain PDF itself. |
| NVIDIA driver (`nvidia-smi`) | Proprietary | Reports free GPU memory |
| [cloudflared](https://github.com/cloudflare/cloudflared) | Apache-2.0 | Optional tunnel for sharing a demo (see `README.md`) |
| [graphify](https://github.com/Graphify-Labs/graphify) (`graphifyy` 0.9.49) | Apache-2.0 | A developer tool that builds the code graph in `graphify-out/`. The app does not use it. |

## Data: what is real and what is made up

### Real: photos from Wikimedia Commons

These are eight openly licensed photos, fetched by `python -m seed.fetch_photos`. They show real water and flood damage in other buildings, not the fictional claim property.
- `backend/seed/photos_src/` holds the eight originals, used in the photo bake-off.
- `backend/seed/photos/` holds resized copies of six of them, which the demo claim uses.
- Each folder's `ATTRIBUTION.md` repeats these credits.

| File | Title | License | Author | In the demo | Source |
|---|---|---|---|---|---|
| ceiling_water_damage.jpg | Ceiling water damage | CC BY 3.0 | Atomicdragon136 | yes | https://commons.wikimedia.org/wiki/File:Ceiling_water_damage.jpg |
| ceiling_sheetrock_peeling.jpg | Ceiling sheetrock damaged by water so paint was peeling | CC0 | Tomwsulcer | yes | https://commons.wikimedia.org/wiki/File:Ceiling_sheetrock_damaged_by_water_so_paint_was_peeling.jpg |
| water_damage_ed.jpg | Water Damage | CC BY-SA 3.0 | Ed! (Photography Gallery) | yes | https://commons.wikimedia.org/wiki/File:Water_Damage.JPG |
| mold_on_ceiling_katrina.jpg | Mold on Ceiling on House on Dublin Street New Orleans after Katrina | CC BY 3.0 | Infrogmation | no | https://commons.wikimedia.org/wiki/File:Mold_on_Ceiling_on_House_on_Dublin_Street_New_Orleans_after_Katrina.jpg |
| mammoth_cave_hotel_water_damage.jpg | 7 Mammoth Cave Hotel Water Damage | Public domain | NPS Photo | yes | https://commons.wikimedia.org/wiki/File:7_Mammoth_Cave_Hotel_Water_Damage_%2807718eef-10d9-4b15-b3d0-573126bcbb8b%29.JPG |
| living_room_after_katrina.jpg | New Orleans Living Room After Katrina | CC BY 2.0 | King Prince | no | https://commons.wikimedia.org/wiki/File:New_Orleans_Living_Room_After_Katrina.jpg |
| navy_flooded_storage_room.jpg | US Navy 100506-N-5862D-003 computer storage room damaged by floodwaters | Public domain | U.S. Navy photo by Chris Desmond | yes | https://commons.wikimedia.org/wiki/File:US_Navy_100506-N-5862D-003_Interior_Communications_Electrician_1st_Class_Matthew_Ford_surveys_a_computer_storage_room_that_was_damaged_by_floodwaters_at_the_Navy_Recruiting_Command_storage_annex.jpg |
| fema_cutting_damaged_sheetrock.jpg | FEMA - 30611 - Woman cutting damaged Sheetrock | Public domain | Marvin Nauman / FEMA | yes | https://commons.wikimedia.org/wiki/File:FEMA_-_30611_-_Woman_cutting_damaged_Sheetrock.jpg |

### Made up: the demo claim and everything in it

- **The demo claim, CLM-78452.** Its single source is `backend/seed/claim_data.py`.
  - It follows the worked example in the PRD's Appendix A, reconciled so every amount adds up.
  - `seed/generate_docs.py` renders its documents as PDFs with ReportLab.
  - `seed/generate_long.py` builds the long multi-document files for the splitting eval.
  - Both write to the git-ignored `backend/seed/out/`.
- **The people and businesses in it.** The insured, adjusters, contractor, addresses and policy numbers are invented, and the phone numbers use the 555 range. Any match with a real person or business is a coincidence.
- **The demo users** listed in `README.md` are invented.
- **The unit prices** in `backend/app/services/pricing.py` are a "Demo unit-price reference" (Chicago, IL, effective 1 Jan 2026), not a licensed price list. Which benchmark the carrier will license is still open (PRD 14.3).
- **The settlement rule set `RS-DEMO-1`** is a demo methodology, pending the carrier's approval.
- **The extraction eval** scores the models on these synthetic documents. Its ground truth also comes from `claim_data.py`.

### Real but confidential: client material

- **The PRD** (`docs/source/PRD_v1.0.pdf`, with its text in `docs/prd/prd.md`) is the client's product requirements document. It is confidential and not open source.
- **The UI reference images** (`docs/reference/*.jpeg`) are the design target, added in the first commit. This repository does not record where they came from, so keep them as private as the PRD.
- **Real claim files** supplied by the client for testing are never committed.
  - They stay on this machine in git-ignored folders: `backend/data/`, `backend/storage/` and `samples/real/`.
  - Passwords are in the git-ignored `.env`.
  - All models run locally, so the content of these files never goes to an outside AI service.
  - The hosted Vercel demo is on the `vercl_demo` branch, which is not merged into `main`. Its bundle holds only the seven seeded demo claims (CLM-78399 to CLM-78488), with placeholder password hashes.

## License notes

- **PyMuPDF (AGPL-3.0 or commercial).** Under the AGPL, an app that uses PyMuPDF and is offered to other people, including over a network, must make its complete source available under the AGPL. The alternative is a commercial license from [Artifex](https://artifex.com). Settle this before a client deployment.
- **Photos.** CC BY and CC BY-SA require the credit above wherever the photos are shown. Changed versions of the CC BY-SA 3.0 photo (`water_damage_ed.jpg`) must stay under CC BY-SA.
- **Fonts (OFL-1.1).** They may be bundled and shipped with the app, but not sold on their own.
- **Models.** Apache-2.0 and MIT allow commercial use. Keep their license notices, which `ollama show <tag> --license` prints.
- **Microsoft Word** must be licensed on any machine that renders .docx files with it.
