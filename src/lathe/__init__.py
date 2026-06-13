"""Lathe package: minimal narrator-driven local story game."""

try:
    from importlib.metadata import version, PackageNotFoundError
except ImportError:  # pragma: no cover
    from importlib_metadata import version, PackageNotFoundError

try:
    __version__ = version("lathe")
except PackageNotFoundError:  # pragma: no cover
    # Fallback when running from source tree without editable install (best effort)
    try:
        import re
        from pathlib import Path
        pyproject = Path(__file__).parents[2] / "pyproject.toml"
        match = re.search(r'version\s*=\s*"([^"]+)"', pyproject.read_text())
        __version__ = match.group(1) if match else "0.0.0-dev"
    except Exception:
        __version__ = "0.0.0-dev"
