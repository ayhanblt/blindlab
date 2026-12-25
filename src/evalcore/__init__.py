"""Kodlama ajanlarını izole kaplarda kıyaslayan yerel değerlendirme motoru."""

from importlib.metadata import PackageNotFoundError, version

# Ürün adının koddaki tek yeri. Ad değişince burası ve pyproject.toml değişir.
PRODUCT_NAME = "agent-eval-core"

try:
    __version__ = version(PRODUCT_NAME)
except PackageNotFoundError:
    __version__ = "0"
