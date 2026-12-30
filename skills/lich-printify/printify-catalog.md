# 9 mẫu lịch Printify (lấy ngày 25/12/2026)

Pixel đã gồm bleed, 300 DPI. Giá vốn thấp nhất (không Premium) / ship US món đầu, USD.

| Mã | Mẫu | Khổ inch | File px | Số file | Giá / ship | Nhà in (id) |
|---|---|---|---|---|---|---|
| 1368 | Treo tường trống | 11x8.5, 14x11.5 | 3375x2625, 4275x3525 | 26 | 9.85 / 7.79 | 440, 99, 28 (US), 94 (GB) |
| 1183 | Treo tường 2027 | 11x8.5, 14x11.5 | 3375x2625, 4275x3525 | 14 | 11.19 / 7.79 | 99, 28 (US) |
| 965 | Standard Wall 2027 | 11x8.2, 12x12, 13.7x11 | 3425x2469, 3685x3650, 4205x3343 | 14 | 7.18 / 10.19 | 66 (AU) |
| 1253 | Calendar 2027 (không đánh dấu lễ) | 10.8x8.4 | 3454x2725 | 13 | 11.87 / 7.09 | 99, 234 |
| 1170 | Để bàn trống | 10x5 | 3075x1575 | 13 | 6.88 / 7.79 | 28 (US) |
| 952 | Để bàn trống | 10x5 | 3083x1571 | 13 | 7.42 / 9.59 | 66 (AU) |
| 1239 | Simplex để bàn trống | 10x5 | 3071x1571 | 13 | 9.57 / 28.29 | 94 (GB) |
| 1353 | Để bàn 2027 | 10x5 | bìa 3075x1571, tháng 1862x1571 | 13 | 6.85 / 7.79 | 99, 28 |
| 1352 | Simplex để bàn 2027 | 10x5 | bìa 3071x1571, tháng 1858x1571 | 13 | 9.57 / 28.29 | 94 (GB) |

## Số file
- 26: `front_cover`, 12 tranh tháng, 12 `<month>_grid`, `back_cover`.
- 14: `front_cover`, `january`..`december`, `back_cover`. 13: không có bìa sau.
- Vùng `all` của nhà in 440 không phải file upload.

## Tiêu chuẩn
- JPEG/PNG tối đa 100 MB, SVG 20 MB, khuyến nghị 300 DPI: https://help.printify.com/hc/en-us/articles/4483617936657 . Chưa thấy yêu cầu hệ màu riêng cho lịch, dùng sRGB.
- Tranh phủ kín bleed; chữ trong đường nét đứt; tháng không có file in trắng.
- Giấy đa số 250 gsm (1253: 270 gsm bán bóng). Trang lưới của 1368, 1183, 965 là giấy mờ.

## Vênh
- 1353: tên ghi 2027, chi tiết ghi "2026 month grid". 1170: ghi cả 250 và 270 gsm.

## Lấy lại số liệu (API nội bộ, không cần đăng nhập, có thể đổi; User-Agent chung)
- `https://printify.com/product-catalog-service/api/v1/blueprints/search?page=1&limit=60&show_other_target_markets=true&target_market=USA&tags%5B%5D=Calendars`
- `.../api/v2/blueprints/<id>?target_market=USA`, thêm `/print-providers`, `/size-guide`
- `https://printify.com/designer-api/api/v2/blueprints/<id>/<providerId>`: `designAreas` (tên mặt in, mm, dpi), `locations[].assets` (SVG vùng an toàn, lỗ, gáy)
