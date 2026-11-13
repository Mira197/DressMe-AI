# DressMe-AI

DressMe-AI brings wardrobe management, personal styling, color analysis, smart shopping, fashion discovery and outfit planning together in one application.

## Architecture / Integration

DressMe-AI integrates six specialized business objectives (BO1–BO6) into a single application experience. Each BO provides a dedicated capability while remaining accessible through the same frontend and project architecture. The BOs are integrated at the application level through the common frontend, routing and shared repository; each retains its own specialized backend or service logic and data flows.

The solution follows a modular service architecture: each BO can maintain its own runtime dependencies while being exposed as part of the same integrated DressMe-AI platform. Some services use isolated Python environments to accommodate dependency compatibility. Shared access through the frontend does not imply automatic data synchronization or direct business communication between BOs.

| Objective | Capability | Frontend route |
| --- | --- | --- |
| BO1 | Wardrobe management | `/wardrobe` |
| BO2 | Personal stylist | `/stylist` |
| BO3 | Personal color analysis | `/colors` |
| BO4 | Smart shopping | `/shopping` |
| BO5 | Visual fashion discovery | `/discover` |
| BO6 | Outfit planning | `/planner` |

## Setup and documentation

The documented local setup uses Windows, Python 3.12 and a Node version compatible with Vite 8. Individual services may require additional dependencies, models, data or configuration. Use the service-specific environments and preserve existing `.env` files and data stores.

- [BO1, BO4 and BO6 integration and service setup](BO1_BO4_BO6_INTEGRATION.md)
- [Detailed setup and testing guide](docs/GUIDE-LECTURE-ET-TESTS.md)
- [BO5 discovery documentation](BO5.md) and [training documentation](BO5_REAL_PHOTO_TRAINING.md)
- [BO1/BO2 planner import contract](docs/BO1-BO2-CONTRAT.md)

BO3 and BO5 have separate dependency files, `requirements-bo3.txt` and `requirements-bo5.txt`; BO2 uses `requirements-bo2-runtime.txt`. Start the required services for the features being used, then run the shared frontend from the project root:

```powershell
npm.cmd --prefix frontend ci
.\scripts\start-frontend.ps1 -Port 8443
```

Open `http://localhost:8443` and navigate to the desired feature. The development frontend routes requests to the relevant services; other deployments need equivalent routing.
