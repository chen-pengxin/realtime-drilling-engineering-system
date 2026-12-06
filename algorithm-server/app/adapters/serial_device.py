"""Serial endpoint validation shared by live, pull and export transports."""
from pathlib import Path
import re


def valid_device(value):
    if not isinstance(value, str):return False
    if value.startswith('/dev/') or re.fullmatch(r'COM[0-9]+', value, re.I):return True
    try:
        path = Path(value)
        return path.is_absolute() and path.is_symlink() and path.resolve(strict=True).is_relative_to('/dev')
    except (OSError, RuntimeError, ValueError):return False
