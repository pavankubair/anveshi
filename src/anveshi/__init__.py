# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Anveshi: Find your fund. Give a fund name, get its official facts.

cli, mcp_server   the two front ends: the terminal and AI assistants
ui                the common look of the terminal, without fund code
core              answers each question, and saves the data
sources           gets data from AMCs, AMFI, NSE and BSE
readers           reads portfolios, factsheets and statements
"""

__version__ = "0.21.0"

PERSONAL_USE = (
    "For personal, non-commercial use. The data belongs to its source: the"
    " fund house, AMFI, the exchange, FI or the SEC. Do not republish or sell it."
)
