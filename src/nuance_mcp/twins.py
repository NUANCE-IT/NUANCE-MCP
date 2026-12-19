# Copyright © 2026 by Northwestern University. All Rights Reserved.
# SPDX-License-Identifier: MIT
# Terms of use: See LICENSE and TERMS_OF_USE.md for permitted use, disclaimers, and limitations.

"""Digital-twin simulators mounted into the NUANCE-MCP server.

TEM-view, SEM-view, AFM-view and FIB-view are physics-based simulators and digital twins of the same family. Each ships
a Node MCP server. ``nuance-mcp serve --twins all`` mounts them next to the microscope adapter, so one MCP endpoint
answers for the real instrument and for its twins::

    nuance-mcp serve --adapter simulator --twins all        # get_microscope_state, ..., semview_twin, fibview_mill, ...
    nuance-mcp serve --adapter jeol --twins temview         # the live column plus its twin, for side-by-side checks
    nuance-mcp twins                                        # which twins this machine can start

Each twin's tools keep their own names behind a namespace prefix: SEM-view's ``twin`` becomes ``semview_twin``.
Twins are found in ``$NUANCE_TWINS_DIR`` (default: the folder that holds this checkout, then the current folder's
parent), as checkouts named after the repository, with ``npm install`` run in the server folder. ``$NUANCE_TWIN_<NAME>``
(for example ``NUANCE_TWIN_SEMVIEW``) points at one checkout directly.

The twins never touch hardware. Their live-exhibit sockets are opened on a free port, so a browser exhibit someone has
open is not disturbed, and their image files go to a temporary folder unless ``<NAME>_OUT`` is set.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

# Preload that stops a twin when NUANCE-MCP exits (see twin_guard.mjs).
GUARD = Path(__file__).with_name("twin_guard.mjs")


@dataclass(frozen=True)
class Twin:
    name: str  # namespace and CLI name
    title: str  # display name
    checkouts: tuple  # folder names to look for
    server: str  # MCP server folder inside the checkout
    env: str  # the simulator's own env-var prefix (PORT, OUT)
    repository: str
    technique: str


TWINS = {
    t.name: t
    for t in (
        Twin(
            "temview",
            "TEM-view",
            ("TEM-view",),
            "tools/temview-mcp",
            "TEMVIEW",
            "https://github.com/Advanced-EM/TEM-view",
            "TEM/STEM imaging, diffraction and spectroscopy",
        ),
        Twin(
            "semview",
            "SEM-view",
            ("SEM-view",),
            "tools/semview-mcp",
            "SEMVIEW",
            "https://github.com/Advanced-EM/SEM-view",
            "SEM imaging, EBSD, TKD, EDS, CL",
        ),
        Twin(
            "afmview",
            "AFM-view",
            ("AFM-view",),
            "tools/afmview-mcp",
            "AFMVIEW",
            "https://github.com/Advanced-EM/AFM-view",
            "AFM and scanned-probe modes",
        ),
        Twin(
            "fibview",
            "FIB-view",
            ("FIB-view", "FIB-View"),
            "tools/fibview-mcp",
            "FIBVIEW",
            "https://github.com/Advanced-EM/FIB-view",
            "FIB milling, deposition, lamella and cryo-FIB",
        ),
    )
}


def _roots() -> list[Path]:
    roots = []
    if os.environ.get("NUANCE_TWINS_DIR"):
        roots.append(Path(os.environ["NUANCE_TWINS_DIR"]).expanduser())
    roots.append(
        Path(__file__).resolve().parents[3]
    )  # <codes>/nuance-mcp/src/nuance_mcp/twins.py -> <codes>
    roots.append(Path.cwd().parent)
    return roots


def server_dir(name: str) -> Path | None:
    twin = TWINS[name]
    direct = os.environ.get(f"NUANCE_TWIN_{name.upper()}")
    candidates = (
        [Path(direct).expanduser()]
        if direct
        else [r / c for r in _roots() for c in twin.checkouts]
    )
    for c in candidates:
        d = c / twin.server
        if (d / "server.mjs").exists():
            return d
    return None


def status(name: str) -> tuple[bool, str]:
    """(usable, reason) for one twin on this machine."""
    twin = TWINS[name]
    if not shutil.which("node"):
        return False, "Node.js is not installed"
    d = server_dir(name)
    if d is None:
        return (
            False,
            f"no {twin.title} checkout found (set NUANCE_TWINS_DIR or NUANCE_TWIN_{name.upper()})",
        )
    if not (d / "node_modules").exists():
        return False, f"run `npm install` in {d}"
    return True, str(d)


def resolve(spec: str | None) -> list[str]:
    """'all' -> every usable twin; 'semview,fibview' -> those, which must be usable."""
    if not spec:
        return []
    if spec == "all":
        return [n for n in TWINS if status(n)[0]]
    names = [s.strip() for s in spec.split(",") if s.strip()]
    for n in names:
        if n not in TWINS:
            raise ValueError(f"unknown twin {n!r}; choices: {', '.join(TWINS)}")
        ok, why = status(n)
        if not ok:
            raise RuntimeError(f"{TWINS[n].title}: {why}")
    return names


def mount_twins(mcp, names: list[str], transports: list | None = None) -> list[str]:
    """Mount each twin's MCP server into ``mcp`` under its namespace. Returns the mounted names.

    Each transport is appended to ``transports`` so the caller can stop the twin
    processes with :func:`close_twins` when the server shuts down.
    """
    from fastmcp.client.transports import StdioTransport
    from fastmcp.server import create_proxy

    out_root = Path(tempfile.mkdtemp(prefix="nuance-twins-"))
    for n in names:
        twin, d = TWINS[n], server_dir(n)
        env = dict(os.environ)
        env.setdefault(f"{twin.env}_PORT", "0")  # free port for the exhibit socket
        env.setdefault(f"{twin.env}_OUT", str(out_root / n))
        transport = StdioTransport(
            command="node",
            args=["--import", GUARD.as_uri(), "server.mjs"],
            env=env,
            cwd=str(d),
            keep_alive=True,
        )
        if transports is not None:
            transports.append(transport)
        mcp.mount(create_proxy(transport, name=n), namespace=n)
    return names


async def close_twins(transports: list, timeout_s: float = 10.0) -> None:
    """Stop the twin processes.

    The twin servers keep running after their stdin closes (the exhibit socket
    keeps Node alive), so they must be closed explicitly or they outlive this
    server. Closing a transport closes stdin, then terminates the process tree.
    """
    import anyio

    async def close(transport) -> None:
        with anyio.move_on_after(timeout_s):
            try:
                await transport.close()
            except Exception as exc:  # noqa: BLE001 - shutdown must reach every twin
                print(f"[nuance-mcp] closing twin failed: {exc}", file=sys.stderr)

    async with anyio.create_task_group() as tg:
        for transport in transports:
            tg.start_soon(close, transport)
    transports.clear()


def describe() -> str:
    lines = []
    for n, t in TWINS.items():
        ok, why = status(n)
        lines.append(
            f"{n:8s} {t.title:9s} {'ready' if ok else 'unavailable'}: {why if not ok else t.technique}"
        )
    return "\n".join(lines)
