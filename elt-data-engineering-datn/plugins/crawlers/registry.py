"""Bảng đăng ký adapter: tên website trong categories.yaml -> lớp crawler."""

from crawlers.base import BaseCrawler


def get_crawler(site: str) -> BaseCrawler:
    from crawlers.dienmaycholon import DienMayChoLonCrawler
    from crawlers.dienmayxanh import DienMayXanhCrawler
    from crawlers.fptshop import FptShopCrawler
    from crawlers.mediamart import MediaMartCrawler
    from crawlers.nguyenkim import NguyenKimCrawler, PicoCrawler

    registry = {
        "dienmayxanh": DienMayXanhCrawler,
        "fptshop": FptShopCrawler,
        "nguyenkim": NguyenKimCrawler,
        "pico": PicoCrawler,
        "dienmaycholon": DienMayChoLonCrawler,
        "mediamart": MediaMartCrawler,
    }
    if site not in registry:
        raise KeyError(f"Chưa có adapter cho website '{site}'")
    return registry[site]()
