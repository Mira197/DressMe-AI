# BO2 isolated integration

BO2 runs separately from the existing services. From the repository root in
PowerShell, create its environment and start the API:

```powershell
py -3.12 -m venv .venv-bo2
.\.venv-bo2\Scripts\python.exe -m pip install -r requirements-bo2-runtime.txt
.\.venv-bo2\Scripts\python.exe -m uvicorn backend.app.bo2_main:app --host 127.0.0.1 --port 8762
```

Start the existing frontend as usual. Its Vite proxy routes `/api/bo2` to
port 8762; `/stylist` and `/saved` use the isolated BO2 service. An optional
`VITE_BO2_API_URL` can target a different BO2 origin when the frontend is built
for deployment, in which case that service must also allow the frontend origin.

The service reads an optional local `.env.bo2`, then the existing `.env`, without
overriding process environment variables. Configure the existing Groq and Qdrant
Cloud credentials there as appropriate; do not commit these files. The BO2
catalogue selection uses the collections defined in BO2, including
`dressme_garments_pilot_v3_bo2`; integration does not run ingestion or alter them.
The embedding model may need to be downloaded on first use.

BO2's favorites and Style DNA use their own local JSON files. These runtime files
are ignored by Git and are not shared with the other BOs. For development VTO,
the BO2 service supports `DRESSME_VTO_MOCK_MODE=true` in `.env.bo2` or the
process environment. The original BO2 code also defaults to mock mode outside
production when that variable is unset.
