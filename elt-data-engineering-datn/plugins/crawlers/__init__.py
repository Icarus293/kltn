"""Bộ thu thập dữ liệu giá sản phẩm từ website bán lẻ điện máy – điện tử.

Mỗi website là một adapter kế thừa `BaseCrawler`, trả về danh sách `ProductRecord`
theo cùng một lược đồ để nạp vào `raw.market_product_snapshot`.
"""
