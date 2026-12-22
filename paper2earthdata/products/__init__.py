"""Use of executable data products: read, regenerate, verify and query them through ``ProductStore``
(the MCP server in ``paper2earthdata.server`` is a thin binding over it). See ``store.py``."""
from .store import ProductError, ProductStore

__all__ = ["ProductError", "ProductStore"]
