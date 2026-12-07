# Installation

Installation is as simple as:

=== "pip"

    ```bash
    pip install albert
    ```

=== "uv"

    ```bash
    uv add albert
    ```

---

## Dependencies

Albert has a few dependencies:

- [pydantic](https://pypi.org/project/pydantic/) — For model validation
- [pandas](https://pypi.org/project/pandas/) — For Data frames

If you’re on Python 3.10+ and already have **pip** or **uv** set up, you’re ready to go!

!!! warning "Python 3.10 deprecation"
    Python 3.10 reached end of life in October 2026 and will remain supported through **2027-02-28**. The first minor SDK release after that date will require Python 3.11 or later.

    Older SDK releases will remain available on [PyPI](https://pypi.org/project/albert/). On Python 3.10, `pip` will continue installing the last compatible SDK release. Upgrade to Python 3.11 or later to keep receiving new features, bug fixes, and security updates.

    On Python 3.10, treating `FutureWarning` as an error, such as with `python -W error`, will cause `import albert` to raise an error.

## Install from repository

And if you prefer to install albert directly from the repository:

=== "pip"

    ```bash
    pip install 'git+https://github.com/albert-labs/albert-python@main'
    ```

=== "uv"

    ```bash
    uv add 'git+https://github.com/albert-labs/albert-python@main'
    ```
