"""Unit and live smoke tests for Brazil IBGE & Holidays Actor."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from src.main import (
    fetch_ibge_and_holidays,
    normalize_holiday,
    normalize_municipality,
    normalize_state,
)

ROOT = Path(__file__).resolve().parents[1]


def test_actor_schemas_are_valid_json() -> None:
    actor_cfg = json.loads((ROOT / ".actor" / "actor.json").read_text(encoding="utf-8"))
    out_cfg = json.loads((ROOT / ".actor" / "output_schema.json").read_text(encoding="utf-8"))
    inp_cfg = json.loads((ROOT / ".actor" / "input_schema.json").read_text(encoding="utf-8"))
    ds_cfg = json.loads((ROOT / ".actor" / "dataset_schema.json").read_text(encoding="utf-8"))

    assert actor_cfg["actorSpecification"] == 1
    assert out_cfg["actorOutputSchemaVersion"] == 1
    assert inp_cfg["schemaVersion"] == 1
    assert "overview" in ds_cfg["views"]


def test_normalizers() -> None:
    st = normalize_state(
        {"id": 53, "sigla": "DF", "nome": "Distrito Federal", "regiao": {"sigla": "CO", "nome": "Centro-Oeste"}},
        "https://ibge",
        "2026-12-06T00:00:00Z",
    )
    assert st["record_type"] == "ibge_state"
    assert st["uf"] == "DF"

    mun = normalize_municipality(
        {"id": 5300108, "nome": "Brasília", "microrregiao": {"nome": "Brasília", "mesorregiao": {"nome": "Distrito Federal", "UF": {"sigla": "DF", "regiao": {"nome": "Centro-Oeste"}}}}},
        "DF",
        "https://ibge",
        "2026-12-06T00:00:00Z",
    )
    assert mun["record_type"] == "ibge_municipality"
    assert mun["code_or_date"] == "5300108"

    hol = normalize_holiday(
        {"date": "2026-01-01", "name": "Confraternização mundial", "type": "national", "weekday": "quinta-feira"},
        "2026",
        "https://brasilapi",
        "2026-12-06T00:00:00Z",
    )
    assert hol["record_type"] == "national_holiday"
    assert hol["date"] == "2026-01-01"


@pytest.mark.asyncio
async def test_fetch_ibge_and_holidays_mocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/estados"):
            return httpx.Response(200, json=[{"id": 53, "sigla": "DF", "nome": "Distrito Federal", "regiao": {"sigla": "CO", "nome": "Centro-Oeste"}}])
        if "/estados/DF/municipios" in url:
            return httpx.Response(200, json=[{"id": 5300108, "nome": "Brasília"}])
        if "/feriados/v1/2026" in url:
            return httpx.Response(200, json=[{"date": "2026-01-01", "name": "Ano Novo", "type": "national"}])
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        rows = await fetch_ibge_and_holidays(
            include_states=True,
            municipality_states=["DF"],
            holiday_years=["2026"],
            client=client,
        )

    assert [r["record_type"] for r in rows] == ["ibge_state", "ibge_municipality", "national_holiday"]


@pytest.mark.asyncio
async def test_live_ibge_and_holidays_smoke() -> None:
    rows = await fetch_ibge_and_holidays(
        include_states=True,
        municipality_states=["DF"],
        holiday_years=["2026"],
    )
    states = [r for r in rows if r["record_type"] == "ibge_state"]
    holidays = [r for r in rows if r["record_type"] == "national_holiday"]
    assert len(states) == 27
    assert len(holidays) >= 10
