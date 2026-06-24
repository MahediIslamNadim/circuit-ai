# Circuit AI

AI-powered circuit schematic & PCB generator. User gives a prompt in Bangla/English,
AI generates circuit designs with multi-agent pipeline, rendered as interactive
schematic / PCB / BOM views.

## Architecture

```
User Prompt (Bangla/English)
        ↓
   Multi-Agent Pipeline (Intent → Architect → Components → Netlist → ERC)
        ↓
  CircuitJSON (components, connection_graph, netlist, erc_issues, schematic)
        ↓
  Frontend: Schematic / PCB 2D+3D / BOM / Code views (Next.js + SVG)
```

## Tech Stack

| Layer       | Tool                    |
|-------------|-------------------------|
| Frontend    | Next.js 15, React 19    |
| Backend     | FastAPI (Python 3.13)   |
| AI Layer    | OpenRouter / LLM API    |
| Circuit Eng | Custom CircuitJSON      |
| Database    | SQLite                  |

## Quick Start

### Backend
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. python3 main.py
# → http://localhost:8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
# → http://localhost:3000
```

### Everything at once
```bash
./start_all.sh
# Backend :8000, Frontend :3000
# Logs: /tmp/circuit_ai_backend.log, /tmp/circuit_ai_frontend.log
```

### Run tests
```bash
cd backend && source venv/bin/activate && PYTHONPATH=. pytest -q
# 117 tests, all passing
```

## API Endpoints

| Endpoint                              | Method | Description                    |
|---------------------------------------|--------|--------------------------------|
| `/`                                   | GET    | Service info + version         |
| `/api/health`                         | GET    | Health check                   |
| `/api/v2/generate`                    | POST   | Generate circuit from prompt   |
| `/api/v2/refine`                      | POST   | Refine existing design         |
| `/api/v2/ask`                         | POST   | Ask about a design             |
| `/api/v2/components`                  | GET    | List components (paginated)    |
| `/api/v2/components/categories`       | GET    | List component categories      |
| `/api/v2/components/{part_number}`    | GET    | Get single component           |
| `/api/v2/components/{part_number}/fetch` | GET | Fetch/enrich component data |
| `/api/v2/components/fetch`            | POST   | Batch fetch (up to 20 parts)   |
| `/api/v2/projects`                    | GET    | List projects                  |
| `/api/v2/projects/{project_id}`       | GET    | Project detail + designs       |
| `/api/v2/projects/{project_id}`       | PATCH  | Update project                 |
| `/api/v2/projects/{project_id}`       | DELETE | Delete project                 |
| `/api/v2/export/kicad`                | GET    | Export as KiCad project        |
| `/api/v2/export/schematic_svg`        | GET    | Export schematic as SVG        |
| `/api/v2/export/bom_csv`              | GET    | Export BOM as CSV              |
| `/api/v2/pipeline-info`               | GET    | Pipeline stage info            |

## Component Fetcher

Enrich any part number with structured engineering data — specs, pinout,
footprint, datasheet URL, alternatives, and estimated price.

Resolution order: **DB cache → AI (OpenRouter) → deterministic offline fallback**,
so it never hard-fails. Successful AI fetches are cached into the component
library, so it grows as you explore new parts.

```bash
# Single part (use ?force=true to bypass cache and re-fetch)
curl "http://localhost:8000/api/v2/components/STM32F405RGT6/fetch"

# Batch (up to 20)
curl -X POST http://localhost:8000/api/v2/components/fetch \
  -H "Content-Type: application/json" \
  -d '{"part_numbers": ["STM32F405RGT6", "BMP280", "10k"]}'
```

Configure the AI provider in `backend/.env`:

```
OPENAI_API_KEY=...            # OpenRouter key
OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=openrouter/auto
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
MIT
