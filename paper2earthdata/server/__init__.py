"""MCP binding of the executable-data-product interface (``paper2earthdata.products``).

    paper2earthdata serve <products> [--state <dir>] [--python <code env>]

All logic lives in ``ProductStore``; this module only maps it to MCP tools and resources.
"""
from .mcp_server import build_server

__all__ = ["build_server"]
