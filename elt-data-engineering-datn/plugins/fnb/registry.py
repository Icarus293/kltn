"""Bảng đăng ký adapter: tên website trong categories.yaml -> module (có ORIGIN, crawl, parse)."""

from types import ModuleType


def get_site(site: str) -> ModuleType:
    from fnb import bachhoaxanh, lotteria, lottemart

    registry = {m.SITE: m for m in (bachhoaxanh, lottemart, lotteria)}
    if site not in registry:
        raise KeyError(f"Chưa có adapter cho website '{site}'")
    return registry[site]
