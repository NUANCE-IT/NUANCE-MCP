# Copyright © 2026 by Northwestern University. All Rights Reserved.
# SPDX-License-Identifier: MIT
# Terms of use: See LICENSE and TERMS_OF_USE.md for permitted use, disclaimers, and limitations.

"""FastMCP server with vendor-agnostic adapter selection.

Usage::

    nuance-mcp serve --adapter gatan
    nuance-mcp serve --adapter jeol --mode offline
    nuance-mcp serve --adapter simulator         # default
    nuance-mcp serve --adapter gatan --transport http --port 8000

The server is a thin glue layer: it instantiates the chosen adapter,
registers the generic typed tools (:mod:`nuance_mcp.tools`) against it,
registers the vendor-portable skills (:mod:`nuance_mcp.core.skills`),
and starts the chosen MCP transport.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastmcp import FastMCP

from . import __version__
from .adapters import load_adapter
from .core import MicroscopeAdapter, register_skills
from .tools import register_tools
from .twins import TWINS, close_twins, mount_twins
from .twins import resolve as resolve_twins

TWINS_NOTE = """
Digital twins mounted on this server: {twins}. They are simulators: their
tools never reach hardware, and their results describe the twin, not the
instrument.
"""


INSTRUCTIONS_TEMPLATE = """\
NUANCE-MCP — vendor-agnostic LLM control of multimodal electron microscopy.

This server is bound to a {vendor} ({model}) adapter. The tool surface is
identical regardless of vendor; capability availability is exposed through
``get_capabilities``. Always call ``get_microscope_state`` first.

Capabilities declared by this adapter:
{caps}
"""


def build_server(
    adapter_name: str = "simulator",
    adapter_kwargs: dict | None = None,
    twins: str | None = None,
) -> FastMCP:
    """Instantiate the adapter, register tools + skills, mount any digital twins, return the server."""

    adapter_cls = load_adapter(adapter_name)
    adapter: MicroscopeAdapter = adapter_cls(**(adapter_kwargs or {}))
    adapter.open()

    caps = ", ".join(sorted(c.value for c in adapter.capabilities)) or "(none)"
    twin_transports: list = []

    @asynccontextmanager
    async def lifespan(_server):
        try:
            yield {}
        finally:
            await close_twins(twin_transports)

    mcp = FastMCP(
        name="nuance_mcp",
        version=__version__,
        instructions=INSTRUCTIONS_TEMPLATE.format(
            vendor=adapter.vendor,
            model=adapter.model,
            caps=caps,
        ),
        lifespan=lifespan,
    )

    register_tools(mcp, adapter)
    register_skills(mcp)
    names = mount_twins(mcp, resolve_twins(twins), twin_transports)
    if names:
        mcp.instructions += TWINS_NOTE.format(
            twins=", ".join(f"{TWINS[n].title} (tools prefixed {n}_)" for n in names)
        )
    return mcp


def run_server(
    adapter_name: str = "simulator",
    transport: str = "stdio",
    host: str = "127.0.0.1",
    port: int = 8000,
    adapter_kwargs: dict | None = None,
    twins: str | None = None,
) -> None:
    mcp = build_server(adapter_name, adapter_kwargs, twins)
    if transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="http", host=host, port=port)
