# Copyright © 2026 by Northwestern University. All Rights Reserved.
# SPDX-License-Identifier: MIT
# Terms of use: See LICENSE and TERMS_OF_USE.md for permitted use, disclaimers, and limitations.

"""Digital twins mounted into the NUANCE-MCP server (``--twins``). Skipped where a twin's checkout is missing."""

import asyncio

import pytest

from nuance_mcp import twins
from nuance_mcp.server import build_server


def test_registry_and_unknown_name():
    assert set(twins.TWINS) == {"temview", "semview", "afmview", "fibview"}
    assert twins.resolve(None) == [] and twins.resolve("") == []
    with pytest.raises(ValueError):
        twins.resolve("xrdview")


def test_missing_checkout_is_reported(monkeypatch, tmp_path):
    monkeypatch.setenv("NUANCE_TWIN_SEMVIEW", str(tmp_path))
    ok, why = twins.status("semview")
    assert not ok and "checkout" in why
    with pytest.raises(RuntimeError):
        twins.resolve("semview")


@pytest.mark.parametrize(
    "name,tool",
    [
        ("semview", "twin"),
        ("afmview", "twin"),
        ("fibview", "mill"),
        ("temview", "simulate"),
    ],
)
def test_twin_tools_are_mounted_with_prefix(name, tool):
    if not twins.status(name)[0]:
        pytest.skip(twins.status(name)[1])
    mcp = build_server("simulator", twins=name)
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert f"{name}_{tool}" in names and "get_microscope_state" in names


def test_server_without_twins_is_unchanged():
    names = {t.name for t in asyncio.run(build_server("simulator").list_tools())}
    assert not any(n.split("_")[0] in twins.TWINS for n in names)
