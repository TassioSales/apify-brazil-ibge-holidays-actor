# Brazil IBGE States, Municipalities & National Holidays Scraper

Official-source Apify Python Actor (`apify>=4.0.0`) delivering authoritative Brazilian geographic reference tables and national calendars — zero proxies, zero API keys:

- **All 27 Brazilian States (UFs):** Official IBGE IDs, state abbreviations (`uf`), full names, and macro-region metadata via `servicodados.ibge.gov.br`.
- **IBGE Municipalities:** Official 7-digit IBGE municipality codes, microregions, and mesoregions filtered by UF list (e.g., `["DF", "SP"]`) or `"ALL"` (~5,570 municipalities).
- **National Holidays Calendar (`feriados`):** Official Brazilian national holiday dates, names, and weekdays by year (`2026`, `2027`, etc.) via `BrasilAPI`.

## Great For
- Logistics, address validation, ERP master tables, and SLA/business-day calculators in **n8n**, **Make**, or Python.

## Local Quickstart & Tests
```bash
pip install -r requirements.txt
python -m src --dry-run
pytest -q
```
