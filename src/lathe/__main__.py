"""Support `python -m lathe` (and `python -m lathe new`) from the project root or when the package is on PYTHONPATH.

This is the standard way to run a package's CLI entry point without requiring
a console script install (e.g. during development, before `pip install -e .`).

It delegates to the same main() used by the installed `lathe` command and the
bin/lathe wrapper.
"""

from .main import main

if __name__ == "__main__":
    main()
