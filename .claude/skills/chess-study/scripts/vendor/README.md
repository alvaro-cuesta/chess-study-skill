# Libraries

What the tools need besides Python, so that there is nothing to install and everyone has the version that was tested.

`chess/` is [python-chess](https://github.com/niklasf/python-chess) 2.1.0, by Niklas Fiekas and others, under the GPL 3.0 or later, the same license as this skill. Its text and the credits are in `chess-2.1.0.dist-info/`. The files are unchanged, as they come in [its package on PyPI](https://pypi.org/project/chess/2.1.0/) (SHA-256 `fbdb9b008e15525d47fd7fbdcd36c78df562899b80a4978439a7c29dc1b0ef39`), and they are the source code.

To update it, delete both folders, unzip the `.whl` of the new version here, change the version and the SHA-256 above, and run the tests. If it needs a newer Python, also change `support/paths.py`, the docs and `test.yml`.
