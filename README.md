# Circuit AI

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Frontend](https://img.shields.io/badge/Next.js-15%20%7C%20React%2019-000000)
![Backend](https://img.shields.io/badge/FastAPI-Python%203.13-009688)

AI-powered circuit schematic & PCB generator. Describe a circuit in **Bangla or English**, and Circuit AI runs a multi-agent pipeline to produce interactive **Schematic**, **2D/3D PCB**, **BOM**, and **Code/Export** views.

## Architecture

```text
User Prompt (Bangla/English)
        ↓
   Multi-Agent Pipeline (Intent → Architect → Components → Netlist → ERC)
        ↓
  CircuitJSON (components, connection_graph, netlist, erc_issues, schematic)
        ↓
  Frontend: Schematic / PCB 2D+3D / BOM / Code views (Next.js + SVG)
```

## Tech Stack

| Layer | Tool |
| :--- | :--- |
| Frontend | Next.js 15, React 19, TypeScript |
| Backend | FastAPI (Python 3.13), Celery + Redis (Docker) |
| AI Layer | OpenRouter / OpenAI-compatible LLM API |
| Circuit Engine | Custom CircuitJSON + ERC + KiCad/SVG/BOM exporters |
| Database | SQLite |

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
cp .env.example .env
# Add your OPENAI_API_KEY (OpenRouter key) in .env

docker compose up --build
# Frontend → http://localhost:3000
# Backend  → http://localhost:8000
```

### Option 2: Local Development

#### 1. Configure Environment Variables

```bash
cp backend/.env.example backend/.env
# Add your OPENAI_API_KEY (OpenRouter key) in backend/.env
```

#### 2. Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. python3 main.py
# → http://localhost:8000
```

#### 3. Frontend

```bash
cd frontend
npm install
npm run dev
# → http://localhost:3000
```

#### 4. Start Both Services Together

```bash
./start_all.sh
# Backend :8000, Frontend :3000
# Logs: /tmp/circuit_ai_backend.log, /tmp/circuit_ai_frontend.log
```

### Run Tests

```bash
cd backend && source venv/bin/activate && PYTHONPATH=. pytest -q
# 117 tests, all passing
```

## API Endpoints

| Endpoint | Method | Description |
| :--- | :---: | :--- |
| `/` | `GET` | Service info + version |
| `/api/health` | `GET` | Health check |
| `/api/v2/generate` | `POST` | Generate circuit from prompt |
| `/api/v2/refine` | `POST` | Refine existing design |
| `/api/v2/ask` | `POST` | Ask about a design |
| `/api/v2/components` | `GET` | List components (paginated) |
| `/api/v2/components/categories` | `GET` | List component categories |
| `/api/v2/components/{part_number}` | `GET` | Get single component |
| `/api/v2/components/{part_number}/fetch` | `GET` | Fetch/enrich component data |
| `/api/v2/components/fetch` | `POST` | Batch fetch (up to 20 parts) |
| `/api/v2/projects` | `GET` | List projects |
| `/api/v2/projects/{project_id}` | `GET` | Project detail + designs |
| `/api/v2/projects/{project_id}` | `PATCH` | Update project |
| `/api/v2/projects/{project_id}` | `DELETE` | Delete project |
| `/api/v2/export/kicad` | `GET` | Export as KiCad project |
| `/api/v2/export/schematic_svg` | `GET` | Export schematic as SVG |
| `/api/v2/export/bom_csv` | `GET` | Export BOM as CSV |
| `/api/v2/pipeline-info` | `GET` | Pipeline stage info |

## Component Fetcher

Enrich any part number with structured engineering data — specs, pinout, footprint, datasheet URL, alternatives, and estimated price.

Resolution order: **DB cache → AI (OpenRouter) → deterministic offline fallback**, so it never hard-fails. Successful AI fetches are cached into the component library so it grows as you explore new parts.

```bash
# Single part (use ?force=true to bypass cache and re-fetch)
curl "http://localhost:8000/api/v2/components/STM32F405RGT6/fetch"

# Batch (up to 20)
curl -X POST http://localhost:8000/api/v2/components/fetch \
  -H "Content-Type: application/json" \
  -d '{"part_numbers": ["STM32F405RGT6", "BMP280", "10k"]}'
```

## Project Status

- [x] Phase 1: Project setup
- [x] Phase 2: Backend API + circuit generation pipeline
- [x] Phase 3: Frontend UI (Next.js, 27 TS/TSX files)
- [x] Phase 4: AI prompt → circuit JSON (multi-agent pipeline)
- [x] Phase 5: Schematic rendering (SVG canvas, real symbols, pin labels)
- [x] Phase 6: BOM generation + CSV export
- [x] Phase 7: Export (KiCad, SVG)
- [x] PCB view (2D + 3D isometric, traces, ground pour, layer toggles)
- [x] Component fetcher with live symbol preview
- [x] Interactive editing (editable document model)
- [x] 117 backend tests, all passing
- [x] TypeScript strict, zero errors
- [x] Production build passing

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
