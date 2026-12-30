"""Raporun, Studio'nun ve vitrinin ortak görünümü: stil, logo ve tema düğmesi."""

from __future__ import annotations

import re
from pathlib import Path

from blindlab import PACKAGE_NAME

FOLDER = Path(__file__).parent
LOGO = FOLDER / "logo.svg"
_FILES = ("tokens.css", "components.css", "report.css")  # bu sırayla birleşir
# Sayfaya gömülen logo rengini sayfanın stilinden alır. Dosyanın kendi stili yalnızca sekme
# simgesi içindir, Studio'nun güvenlik kuralı da sayfa içi stile izin vermez.
_ALONE = re.compile(r'\s*<style>.*?</style>| xmlns="[^"]*"', re.DOTALL)
# Seçimi stil okur (`tokens.css`), betik gerekmez.
SWITCH = (
    '<label class="theme" title="Koyu tema">'
    '<input type="checkbox" role="switch" id="theme" autocomplete="off" aria-label="Koyu tema">'
    '<svg class="moon" viewBox="0 0 16 16" aria-hidden="true">'
    '<path d="M13.5 9.6A5.8 5.8 0 016.4 2.5a5.8 5.8 0 107.1 7.1z"/></svg>'
    '<svg class="sun" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="2.8"/>'
    '<path d="M8 1.5v1.2M8 13.3v1.2M1.5 8h1.2M13.3 8h1.2M3.4 3.4l.9.9M11.7 11.7l.9.9'
    'M12.6 3.4l-.9.9M4.3 11.7l-.9.9"/></svg></label>'
)


def stylesheet() -> str:
    return "\n".join((FOLDER / name).read_text(encoding="utf-8") for name in _FILES)


def brand() -> str:
    """Logo ve yanındaki ad. Ad logonun parçasıdır, küçük harfle yazılır."""
    logo = _ALONE.sub("", LOGO.read_text(encoding="utf-8")).strip()
    return f'{logo}<span class="wordmark">{PACKAGE_NAME}</span>'
