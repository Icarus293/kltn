"""Thu thập giá thực phẩm & đồ uống (siêu thị, chuỗi F&B) bằng Selenium.

Mỗi website một module trong gói này, gồm hai hàm tách biệt:
  - crawl(browser, slug)  -> mở trang bằng Selenium, tải đủ sản phẩm, trả về HTML + thống kê
  - parse(html, category, slug) -> tách sản phẩm từ HTML đã lưu (không cần mạng)
Nhờ tách hai bước, HTML gốc được lưu lại và có thể parse lại mà không phải cào lại.
"""
