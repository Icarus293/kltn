"""Chuẩn hóa logo cho dashboard (chạy lại khi thay logo gốc):  python build_logos.py

Đầu vào: logo gốc trong thư mục này (tải 1 lần từ website thương hiệu, đã kiểm tra robots.txt) + logo trường.
Đầu ra (marks/): mỗi thương hiệu một BIỂU TƯỢNG VUÔNG 256×256, góc bo 22%, nền ngoài trong suốt:
  - logo vốn là ô màu (app icon: BHX, Co.op, Lotte, TCH, Domino's) -> giữ nguyên ô, chỉ cắt sát + bo góc;
  - logo không có nền (Kingfoodmart, GO!, Lotteria) -> đặt lên ô trắng cùng kích thước.
  "Logo chữ" (wordmark) trên dashboard = biểu tượng + tên thương hiệu (ui.brand_lockup), hoặc file wordmark gốc
  khi thương hiệu có (wordmarks/). Không đổi màu, không vẽ lại logo.
Logo trường: vlu.png – bỏ nền trắng (chỉ phần trắng nối với mép ảnh), nền trong suốt.
"""

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).resolve().parent
S = 256
R = int(S * 0.22)


def rounded(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA").resize((S, S), Image.LANCZOS)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), R, fill=255)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return img


def trim(img: Image.Image, bg=(255, 255, 255), tol=40) -> Image.Image:
    img = img.convert("RGBA")
    rgb = Image.new("RGBA", img.size, bg + (255,))
    flat = Image.alpha_composite(rgb, img).convert("RGB")
    diff = ImageChops.difference(flat, Image.new("RGB", img.size, bg)).convert("L").point(lambda v: 255 if v > tol else 0)
    box = diff.getbbox()
    return img.crop(box) if box else img


def on_white_tile(img: Image.Image, pad=0.16) -> Image.Image:
    img = trim(img)
    inner = int(S * (1 - 2 * pad))
    k = min(inner / img.width, inner / img.height)          # phóng to cả logo nhỏ (thumbnail chỉ thu nhỏ)
    img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    tile = Image.new("RGBA", (S, S), (255, 255, 255, 255))
    tile.alpha_composite(img, ((S - img.width) // 2, (S - img.height) // 2))
    return rounded(tile)


def crop_tile(img: Image.Image, frac=1.0) -> Image.Image:
    """Ô màu: cắt phần ô (bỏ viền trắng / trong suốt), frac < 1 = phóng to phần giữa."""
    img = img.convert("RGBA")
    box = img.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox() or (0, 0, *img.size)
    img = img.crop(box)
    if frac < 1:
        w, h = img.size
        cw, ch = int(w * frac), int(h * frac)
        img = img.crop(((w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2))
    side = min(img.size)
    return rounded(img.crop(((img.width - side) // 2, (img.height - side) // 2,
                             (img.width + side) // 2, (img.height + side) // 2)))


def white_to_alpha(img: Image.Image, tol=28) -> Image.Image:
    """Bỏ nền trắng nối với mép ảnh (giữ phần trắng bên trong logo)."""
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    seen, stack = set(), [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    while stack:
        x, y = stack.pop()
        if (x, y) in seen or not (0 <= x < w and 0 <= y < h):
            continue
        seen.add((x, y))
        r, g, b, a = px[x, y]
        if min(r, g, b) < 255 - tol:
            continue
        px[x, y] = (r, g, b, 0)
        stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return img.crop(img.getchannel("A").getbbox())


def main():
    out = HERE / "marks"
    out.mkdir(exist_ok=True)
    src = lambda n: Image.open(HERE / n)  # noqa: E731
    marks = {
        "bachhoaxanh": crop_tile(src("bachhoaxanh.png")),
        "cooponline": crop_tile(src("cooponline.png")),
        "lottemart": crop_tile(src("lottemart.png"), frac=0.42),
        "thecoffeehouse": crop_tile(src("thecoffeehouse.png")),
        "dominos": on_white_tile(Image.open(HERE / "dominos_favicon.ico").convert("RGBA"), pad=0.14),
        "kingfoodmart": on_white_tile(src("kingfoodmart.png"), pad=0.16),
        "sieuthigo": on_white_tile(src("sieuthigo.png"), pad=0.08),
        "lotteria": on_white_tile(src("lotteria.png"), pad=0.12),
    }
    for k, im in marks.items():
        im.save(out / f"{k}.png")
    white_to_alpha(src("vlu.jpg")).save(HERE / "vlu.png")
    sheet = Image.new("RGBA", (len(marks) * 136 + 150, 150), (246, 246, 247, 255))
    for i, im in enumerate(marks.values()):
        sheet.alpha_composite(im.resize((120, 120), Image.LANCZOS), (10 + i * 136, 15))
    v = Image.open(HERE / "vlu.png")
    v.thumbnail((120, 120))
    sheet.alpha_composite(v, (10 + len(marks) * 136, 15))
    sheet.save(HERE / "marks" / "_contact_sheet.png")


if __name__ == "__main__":
    main()
