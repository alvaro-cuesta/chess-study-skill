"""A tool's --help from its docstring (not a command-line tool)."""

from __future__ import annotations

import argparse


def from_docstring(doc: str) -> dict:
    """For ArgumentParser(**from_docstring(__doc__)). The first line and the "Read first:" block, if there is one, go
    above the options, because agents often print only the beginning of a --help. The rest goes below."""
    top, _, rest = doc.strip().partition("\n")
    rest = rest.strip("\n")
    if rest.startswith("Read first:"):
        block, _, rest = rest.partition("\n\n")
        top += "\n\n" + block
    return {"description": top, "epilog": rest.strip(), "formatter_class": argparse.RawDescriptionHelpFormatter}
