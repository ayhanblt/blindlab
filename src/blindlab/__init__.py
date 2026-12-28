"""Kodlama ajanlarını izole kaplarda kıyaslayan yerel değerlendirme motoru."""

from importlib.metadata import PackageNotFoundError, version

# Ürün adının koddaki tek yeri. Ad değişince burası, pyproject.toml ve paket klasörü değişir.
PRODUCT_NAME = "Blindlab"
PACKAGE_NAME = PRODUCT_NAME.lower()  # komut, paket ve Docker etiketleri küçük harf ister
FORMER_NAME = "agent-eval-core"  # önceki adla yapılmış ajan girişleri Docker'da bu etiketle durur

try:
    __version__ = version(PACKAGE_NAME)
except PackageNotFoundError:
    __version__ = "0"
