"""Helpers that MCP snippets call to turn client objects into plain data.

Snippets run in the caller's environment, which may not have the MCP SDK: nothing here imports it.
Each area keeps its helpers in its own module (``common``, and one per tools module that needs
them); a snippet imports the module (``from chemotion_api.mcp.data import common``) and the tool
declares the helper as a call target (``common.plain``).
"""
