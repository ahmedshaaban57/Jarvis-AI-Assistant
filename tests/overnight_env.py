"""Limit environment changes to the variable under test."""

import os
from contextlib import contextmanager


@contextmanager
def temporary_env(key, value):
    # Restoring all of os.environ drops empty Git settings on Windows.
    previous = os.environ.get(key)
    os.environ[key] = value
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = previous
