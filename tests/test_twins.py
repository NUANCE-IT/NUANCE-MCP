# Copyright © 2026 by Northwestern University. All Rights Reserved.
# SPDX-License-Identifier: MIT
# Terms of use: See LICENSE and TERMS_OF_USE.md for permitted use, disclaimers, and limitations.

"""Digital twins mounted into the NUANCE-MCP server (``--twins``). Skipped where a twin's checkout is missing."""

import asyncio
import os
import shutil
import subprocess
import sys
import time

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


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_twin_guard_stops_child_when_parent_dies():
    # Like a twin, the Node child reads its stdin, which its parent holds. The
    # parent prints the child's pid and exits without cleaning up; the guard
    # preload must end the child, which otherwise would run forever.
    parent = (
        "import subprocess, sys;"
        f"p = subprocess.Popen(['node', '--import', {twins.GUARD.as_uri()!r},"
        " '-e', 'process.stdin.resume(); setInterval(() => {}, 1000)'],"
        " stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL);"
        "print(p.pid, flush=True)"
    )
    out = subprocess.run(
        [sys.executable, "-c", parent],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    pid = int(out.stdout.split()[0])
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.2)
    os.kill(pid, 9)
    pytest.fail("the guarded node child outlived its parent")


def test_twin_guard_ships_with_the_package():
    assert twins.GUARD.is_file()
