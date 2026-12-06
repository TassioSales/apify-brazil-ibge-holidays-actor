"""Brazil IBGE States, Municipalities & National Holidays Scraper Actor."""

from __future__ import annotations

import logging
import sys
from datetime import UTC, datetime
from typing import Any

import httpx

try:
    from apify import Actor
except ImportError:  # pragma: no cover
    Actor = None

IBGE_STATES_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados"
IBGE_ALL_MUNICIPALITIES_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
IBGE_UF_MUNICIPALITIES_URL = (
    "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
)
BRASILAPI_HOLIDAYS_URL = "https://brasilapi.com.br/api/feriados/v1/{year}"


def normalize_state(raw: dict[str, Any], source_url: str, fetched_at: str) -> dict[str, Any]:
    """Normalize an IBGE state record."""
    regiao = raw.get("regiao") if isinstance(raw.get("regiao"), dict) else {}
    return {
        "record_type": "ibge_state",
        "code_or_date": str(raw.get("id") or ""),
        "ibge_id": raw.get("id"),
        "name": str(raw.get("nome") or "").strip(),
        "uf": str(raw.get("sigla") or "").strip().upper(),
        "region_or_type": str(regiao.get("nome") or "").strip(),
        "region_code": str(regiao.get("sigla") or "").strip().upper(),
        "source_url": source_url,
        "fetched_at_utc": fetched_at,
    }


def normalize_municipality(
    raw: dict[str, Any], uf_fallback: str, source_url: str, fetched_at: str
) -> dict[str, Any]:
    """Normalize an IBGE municipality record."""
    micro = raw.get("microrregiao") if isinstance(raw.get("microrregiao"), dict) else {}
    meso = micro.get("mesorregiao") if isinstance(micro.get("mesorregiao"), dict) else {}
    uf_obj = meso.get("UF") if isinstance(meso.get("UF"), dict) else {}
    reg_obj = uf_obj.get("regiao") if isinstance(uf_obj.get("regiao"), dict) else {}
    uf_code = str(uf_obj.get("sigla") or uf_fallback or "").strip().upper()
    return {
        "record_type": "ibge_municipality",
        "code_or_date": str(raw.get("id") or ""),
        "ibge_id": raw.get("id"),
        "name": str(raw.get("nome") or "").strip(),
        "uf": uf_code,
        "region_or_type": str(reg_obj.get("nome") or micro.get("nome") or "").strip(),
        "microregion": str(micro.get("nome") or "").strip(),
        "mesoregion": str(meso.get("nome") or "").strip(),
        "source_url": source_url,
        "fetched_at_utc": fetched_at,
    }


def normalize_holiday(
    raw: dict[str, Any], year: str, source_url: str, fetched_at: str
) -> dict[str, Any]:
    """Normalize a BrasilAPI national holiday record."""
    date_str = str(raw.get("date") or "").strip()
    return {
        "record_type": "national_holiday",
        "code_or_date": date_str,
        "date": date_str,
        "name": str(raw.get("name") or "").strip(),
        "uf": str(year),
        "region_or_type": str(raw.get("type") or "national").strip(),
        "weekday": str(raw.get("weekday") or "").strip(),
        "source_url": source_url,
        "fetched_at_utc": fetched_at,
    }


async def fetch_ibge_and_holidays(
    include_states: bool = True,
    municipality_states: list[str] | None = None,
    holiday_years: list[str] | None = None,
    logger: logging.Logger | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Fetch official IBGE states/municipalities and Brazilian national holidays."""
    log = logger or logging.getLogger("BrazilIbgeHolidaysActor")
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; BrazilIbgeHolidaysActor/1.0)",
        "Accept": "application/json",
    }
    owns_client = client is None
    http = client or httpx.AsyncClient(headers=headers, timeout=20.0)
    fetched_at = datetime.now(UTC).isoformat()
    records: list[dict[str, Any]] = []

    try:
        if include_states:
            try:
                resp = await http.get(IBGE_STATES_URL)
                if resp.status_code == 200 and isinstance(resp.json(), list):
                    for st in sorted(resp.json(), key=lambda x: str(x.get("sigla") or "")):
                        if isinstance(st, dict):
                            records.append(normalize_state(st, IBGE_STATES_URL, fetched_at))
                else:
                    log.warning("IBGE states HTTP %s", resp.status_code)
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("IBGE states fetch failed: %s", exc)

        ufs = [str(u).strip().upper() for u in (municipality_states or []) if str(u).strip()]
        if "ALL" in ufs:
            try:
                resp = await http.get(IBGE_ALL_MUNICIPALITIES_URL)
                if resp.status_code == 200 and isinstance(resp.json(), list):
                    for city in resp.json():
                        if isinstance(city, dict):
                            records.append(
                                normalize_municipality(
                                    city, "", IBGE_ALL_MUNICIPALITIES_URL, fetched_at
                                )
                            )
                else:
                    log.warning("IBGE all municipalities HTTP %s", resp.status_code)
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("IBGE all municipalities failed: %s", exc)
        else:
            for uf in dict.fromkeys(ufs):
                if len(uf) != 2 or not uf.isalpha():
                    continue
                url = IBGE_UF_MUNICIPALITIES_URL.format(uf=uf)
                try:
                    resp = await http.get(url)
                    if resp.status_code == 200 and isinstance(resp.json(), list):
                        for city in resp.json():
                            if isinstance(city, dict):
                                records.append(
                                    normalize_municipality(city, uf, url, fetched_at)
                                )
                    else:
                        log.warning("IBGE municipalities HTTP %s for %s", resp.status_code, uf)
                except (httpx.HTTPError, ValueError) as exc:
                    log.warning("IBGE municipalities failed for %s: %s", uf, exc)

        years = [str(y).strip() for y in (holiday_years or []) if str(y).strip().isdigit()]
        for yr in dict.fromkeys(years):
            url = BRASILAPI_HOLIDAYS_URL.format(year=yr)
            try:
                resp = await http.get(url)
                if resp.status_code == 200 and isinstance(resp.json(), list):
                    for hol in resp.json():
                        if isinstance(hol, dict):
                            records.append(normalize_holiday(hol, yr, url, fetched_at))
                else:
                    log.warning("Holidays HTTP %s for %s", resp.status_code, yr)
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("Holidays fetch failed for %s: %s", yr, exc)
    finally:
        if owns_client:
            await http.aclose()

    return records


async def main() -> None:
    """Actor entrypoint supporting Apify runtime and --dry-run local smoke testing."""
    if Actor is None or "--dry-run" in sys.argv:
        logging.basicConfig(level=logging.INFO)
        rows = await fetch_ibge_and_holidays(
            include_states=True, municipality_states=["DF"], holiday_years=["2026"]
        )
        print(f"Dry-run fetched {len(rows)} IBGE & holiday records.")
        for item in rows[:10]:
            print(f"  - [{item['record_type']}] {item['code_or_date']} | {item['name']} ({item['uf']})")
        return

    async with Actor:
        inp = await Actor.get_input() or {}
        Actor.log.info("Starting Brazil IBGE & Holidays Scraper with input: %s", inp)
        raw_ufs = inp.get("municipalityStates")
        ufs = [str(u) for u in raw_ufs] if isinstance(raw_ufs, list) else ["DF", "SP"]
        raw_years = inp.get("holidayYears")
        years = [str(y) for y in raw_years] if isinstance(raw_years, list) else ["2026", "2027"]

        records = await fetch_ibge_and_holidays(
            include_states=bool(inp.get("includeStates", True)),
            municipality_states=ufs,
            holiday_years=years,
            logger=Actor.log,
        )
        if records:
            await Actor.push_data(records)
        Actor.log.info("Done! Pushed %d total record(s).", len(records))
