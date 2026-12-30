# Lịch của Dreamship

Ngày đọc **2026-12-30**. Thông số file in, giá và ship lấy từ **catalog sản phẩm** trên app.dreamship.com (ký hiệu APP). Các mục còn lại lấy từ trang công khai. "Chưa xác minh" nghĩa là chưa tìm thấy, không phải là không có.

**Kết luận: dựng được cả 5 khổ** (dữ liệu ở `data/printers/dreamship/`). Chưa in thử cuốn nào, và một số điểm là suy ra hoặc do dự án tự chọn, xem mục "Còn phải xác nhận".

## Nguồn

| Ký hiệu | URL |
|---|---|
| APP | Catalog sản phẩm trên https://app.dreamship.com, item 1181, 1182, 1244: mục Print Areas & Templates (bảng key, pixel, DPI; PDF template; PNG từng key), giá, ship |
| W | https://dreamship.com/products/wall-calendar |
| D | https://dreamship.com/products/desk-calendar |
| T | https://dreamship.com/products/wall-calendar-11x17 |
| API-P | https://docs.dreamship.com/reference/createproduct.md |
| API-O | https://docs.dreamship.com/reference/createorder.md |
| API-I | https://docs.dreamship.com/reference/retrieveitem.md |
| MCP | https://dreamship.com/docs/mcp |
| CSV-E | https://help.dreamship.com/popular-error-with-csv-upload-popular-error-with-csv-upload |
| CSV-I | https://help.dreamship.com/fulfillment-method-csv-import-fulfillment-method-csv-import |
| LABEL | https://help.dreamship.com/prepaid-shipping-label-service-how-to-use |
| SHEET-W | https://docs.google.com/spreadsheets/d/1I-VvfvC-zj_mpQ52uj7LN3_hKRI1JNIg6K7qlY1lEuI (link từ LABEL) |
| SHEET-Z | https://docs.google.com/spreadsheets/d/1EExlRLwemZEaTAYr_c80q-OD9oG2OtgaOab6uyFKyaU (link từ LABEL) |
| PRICE | https://dreamship.com/pricing |
| BLOG | https://dreamship.com/blog/en/ai-designs-for-print-on-demand |
| TT | https://dreamship.com/solutions/integrations/tiktok |
| AMZ | https://dreamship.com/solutions/integrations/amazon |
| FAQ | https://dreamship.com/faq |

Variant id lấy từ dữ liệu nhúng trong HTML của W, D, T; key file khớp với bảng trong APP. File template của Dreamship không được chép vào repo. Dreamship có thể đổi bất cứ lúc nào.

## Mẫu, khổ, giá

Giá theo USD, Basic là gói miễn phí (khớp APP), Plus là gói trả phí (theo trang công khai). Vùng in của lịch không tính phí thêm (APP).

| Mẫu (item id) | Khổ inch | Variant id | Basic | Plus | Số file | Nguồn |
|---|---|---|---|---|---|---|
| Wall Calendar (1181) | 11x8.5 | 25615 | 8.79 | 6.99 | 26 | W |
| Wall Calendar (1181) | 12x12 | 26989 | 15.69 | 12.49 | 26 | W |
| Wall Calendar (1181) | 14x11.5 | 25616 | 17.99 | 14.39 | 26 | W |
| Desk Calendar (1182) | 10x5 | 25617 | 6.49 | 5.19 | 14 | D |
| Wall Calendar 11x17 (1244) | 11x17 | 27531 | 18.99 | 15.19 | 14 | T |

Plus giá 29.99/tháng, hoặc 19.99/tháng trả theo năm, giảm tới 30% giá sản phẩm (PRICE).

## Chất liệu và đóng gáy

| Mẫu | Giấy | Đóng gáy và treo | Màu | Sản xuất | Nguồn |
|---|---|---|---|---|---|
| Wall | "high-quality paper stock", "slight sheen"; định lượng: chưa xác minh | Gáy xoắn, lỗ treo giữa | White | Mỹ, 1-4 ngày làm việc | W |
| Desk | 270 gsm, mờ (matte), đế bìa cứng | Gáy xoắn, đứng trên bàn | White | Mỹ, 1-4 ngày làm việc | D |
| Wall 11x17 | 110# coated cover | Gáy xoắn trắng, lỗ treo giữa | White | 1-3 ngày làm việc | T |

## File in

| Mục | Giá trị | Nguồn |
|---|---|---|
| Định dạng | PNG, JPG, JPEG (dự án xuất PNG) | API-P |
| Dung lượng | Trên "100Mb" bị từ chối (dự án hiểu là 100.000.000 byte) | CSV-E |
| Hệ màu | RGB | CSV-E |
| Đúng pixel | Không chọn `resize` thì pixel file phải khớp đúng vùng in; có thể chọn `fit`/`fill` để Dreamship co giãn | API-P |
| PDF cho lịch | Khi bật `book_pdf_split`, mỗi trang PDF vào một vùng in theo thứ tự: bìa, các trang, bìa sau | API-O |
| DPI | 300 cho mọi vùng in | APP |

Pixel và vùng an toàn đo từ PNG template. "Lề" là khoảng cách từ mép file đến mép trong của vạch Safe Area (trái, trên, phải, dưới, px).

| Khổ | Pixel file | Cỡ file inch | Lề an toàn (px) | Lỗ treo, mã vạch, gáy trên template |
|---|---|---|---|---|
| Wall 11x8.5 | 3375x2625 | 11.25x8.75 | 78, 74, 78, 78 | Lỗ: bìa và trang lưới ở dưới, trang hình ở trên. Mặt sau: ô mã vạch góc phải dưới; lỗ ở trên chỉ thấy trong PDF |
| Wall 12x12 | 3675x3675 | 12.25x12.25 | 58, 58, 58, 58 | Lỗ: bìa, trang lưới, mặt sau ở dưới; trang hình ở trên |
| Wall 14x11.5 | 4275x3525 | 14.25x11.75 | 99, 106, 99, 106 | Lỗ: bìa và trang lưới ở dưới, trang hình ở trên. Mặt sau: ô mã vạch, không có lỗ |
| Desk 10x5 | 3075x1575 | 10.25x5.25 | 81, 159, 80, 84 | Dải "Coiled Area" cao 105 px ở mép trên mọi mặt; không có lỗ |
| Wall 11x17 | 3375x5175 | 11.25x17.25 | 95, 184, 95, 89 | Không vẽ lỗ hay gáy |

Với 14x11.5, lề lấy phần giao của các PNG (vạch trái của mặt sau lấn thêm 1 px, nên lề trái là 99 cho mọi mặt). Bleed 0.125 inch mỗi cạnh là **suy ra** từ cỡ file trừ cỡ thành phẩm; template không ghi bleed hay đường cắt.

Tên file và thứ tự là `key` của vùng in; vai trò từng mặt đọc từ PDF template:

| Mẫu | Vùng in theo thứ tự | Vai trò |
|---|---|---|
| Wall 11x8.5, 12x12, 14x11.5 | `cover_NN`, `pg1_NN` đến `pg24_NN`, `back_NN` (NN = 11, 12, 14) | PDF ghi `pg` lẻ là "Artwork", `pg` chẵn là "Calendar": `pg1` là hình tháng đầu, `pg2` là lưới tháng đầu. PNG không khớp PDF ở vài key: `pg2_11` và `pg2_14` ghi "(Artwork)", `pg2_12` ghi "(Calendar)"; dự án theo PDF |
| Desk 10x5 | `cover_10`, `pg1_10` đến `pg12_10`, `back_10` | PDF chỉ ghi "Interior": mỗi mặt một tháng |
| Wall 11x17 | `cover`, `pg1` đến `pg12`, `back` | 14 trang PDF cùng một nhãn: dự án coi mỗi mặt là một tháng |

Item 1181 còn khai thêm bộ vùng `_17` (`cover_17`, `pg1_17` đến `pg24_17`, `back_17`) trong dữ liệu nhúng của W (không có trong bảng key đã đọc ở APP), nhưng danh sách khổ của item chỉ có ba khổ trên; khổ 11x17 bán ở item 1244.

Cách dàn trang của dự án: wall là hình một mặt, lưới một mặt; 11x17 là hình trên, lưới dưới; desk là hình trái, lưới phải (theo ảnh mockup trên D, template không quy định).

## Ship và đóng gói

| Mục | Giá trị | Nguồn |
|---|---|---|
| Ship US Economy | Cuốn đầu 4.99, mỗi cuốn thêm 1.99, phụ phí ngày lễ 0.50 | APP |
| Giao hàng dự kiến (US Economy) | 4-8 ngày | APP |
| Thời gian ship Economy trung bình | Wall 3.51, Desk 3.43 ngày làm việc; 11x17: **chưa xác minh** (trang hiện "5 Business Days" nhưng dữ liệu nhúng cùng trang ghi 0) | W, D, T |
| Nước ship tới | Mỹ và 128 nước khác (wall) | W |
| Cân nặng kèm bao | Wall 8.5x11: 14 oz; Wall 11x14: 24 oz; Desk: 8 oz; kiện 36x44x1 cm | SHEET-W |
| ZIP gửi hàng | 20705 hoặc 85040 | SHEET-Z |
| Prepaid label (TikTok, Amazon...) | Có cho Wall và Desk, 0.75 mỗi line item | LABEL |

Bảng cân nặng ghi khổ "11 x 14", không khớp tên khổ 14x11.5 đang bán.

## Kênh bán

| Kênh | Hỗ trợ | Nguồn |
|---|---|---|
| Etsy, Shopify | Đăng kèm mockup, đơn tự về | W |
| TikTok Shop | Đăng thẳng, đơn và tracking tự đồng bộ. Fulfillment 48 giờ chỉ cho hàng phổ biến, **chưa xác minh** có lịch | TT, FAQ |
| Amazon | Chỉ nhập đơn và đẩy tracking; người bán tự tạo listing và ghép một lần | AMZ |
| Walmart, WooCommerce, BigCommerce, eBay, API | Có kết nối | W |
| Amazon FBA | Chỉ một số sản phẩm (cốc, ornament...), không thấy nêu lịch | FAQ |

## So với Printify: giá gốc cộng ship US (một cuốn)

Printify: giá không Premium và ship Standard, đọc 2026-12-30 từ `https://printify.com/product-catalog-service/api/v2/blueprints/<id>/print-providers?target_market=USA` (API nội bộ của web). Dreamship: gói Basic cộng ship US Economy cuốn đầu 4.99 (APP), chưa tính phụ phí ngày lễ 0.50.

| Khổ | Dreamship Basic + ship | Dreamship Plus + ship | Printify tương đương + ship |
|---|---|---|---|
| Treo 11x8.5 | 8.79 + 4.99 = 13.78 | 6.99 + 4.99 = 11.98 | 1368 Fujifilm 9.85 + 7.79 = 17.64; 1368 Printify Choice 11.16 + 7.79 = 18.95; 1183 Choice 11.19 + 7.79 = 18.98 |
| Treo 14x11.5 | 17.99 + 4.99 = 22.98 | 14.39 + 4.99 = 19.38 | 1368 Choice 21.45 + 7.79 = 29.24; 1183 Choice 21.51 + 7.79 = 29.30 |
| Treo 12x12 | 15.69 + 4.99 = 20.68 | 12.49 + 4.99 = 17.48 | 965 (in ở Úc): giá riêng khổ 12x12 chưa xác minh, cả ba khổ 7.18 đến 18.24, ship 10.19 |
| Để bàn 10x5 | 6.49 + 4.99 = 11.48 | 5.19 + 4.99 = 10.18 | 1170 District Photo 6.88 + 7.79 = 14.67 |
| Treo 11x17 | 18.99 + 4.99 = 23.98 | 15.19 + 4.99 = 20.18 | Không thấy mẫu tương đương trong danh mục đã ghi |

- Giá 14x11.5 của Printify là đầu trên của khoảng giá một nhà in có hai khổ (suy ra, API không ghi giá theo khổ).
- Printify còn có ship Economy 6.79 cho Choice và District Photo.
- Dreamship treo tường có 26 file, tương đương Printify 1368 (26 file); 1183 chỉ 14 file.

## Dải chừa cạnh đóng gáy (suy ra, cần in thử)

Template wall và 11x17 không vẽ dải gáy xoắn. Dự án chừa một dải **105 px** (đúng chiều cao "Coiled Area" đo trên template desk, mức tối thiểu) không đặt chữ, khung hay lưới; hình nền vẫn tràn hết mép.

| Mặt | Cạnh chừa | Căn cứ |
|---|---|---|
| Wall: trang hình | Đáy | Lỗ treo vẽ ở trên, nên gáy được đọc là ở dưới |
| Wall: bìa, trang lưới | Đỉnh | Lỗ treo vẽ ở dưới |
| Wall: mặt sau | Đỉnh và đáy | Các template không khớp nhau về lỗ, chừa cả hai |
| 11x17: mọi mặt | Đỉnh và đáy | Không biết cạnh đóng; lề trên rộng hơn (184 so với 89 px) chỉ gợi ý là ở trên |

Đây là suy luận của dự án, không phải quy định của Dreamship. Phải in thử một cuốn để biết gáy che tới đâu; nếu che quá 105 px thì tăng dải trong `data/standards/dreamship/` và `data/printers/dreamship/`.

## Còn phải xác nhận (nên in thử một cuốn trước khi bán)

- Wall và 11x17: chiều cao và vị trí dải gáy (mục trên).
- Mặt sau wall: các template không khớp nhau về lỗ treo (11x8.5 PDF có lỗ ở trên còn PNG không, 12x12 có lỗ ở dưới, 14x11.5 không có). Mỗi khổ chừa đúng chỗ file của nó vẽ.
- Bleed và đường cắt: suy ra, chưa được Dreamship ghi.
- 11x17: gán tháng cho `pg1` đến `pg12` là giả định; chưa biết chỗ lỗ treo.
- Desk: bố cục hình trái, lưới phải là lựa chọn của dự án.
- Cân nặng, thời gian ship thực tế, TikTok fulfillment cho lịch: chưa xác minh.

## Dùng trong dự án

Số mặt, key, thứ tự, loại mặt, pixel, DPI, vùng an toàn và vùng cấm của từng khổ được ghim ở `data/standards/dreamship/`, tách khỏi `data/printers/`. `check` và `build` từ chối khi hai bên lệch nhau.

Bộ lịch chọn bằng `"printer": "dreamship"` và một trong: `"template": "wall-calendar"` (`11x8.5`, `12x12`, `14x11.5`), `"desk-calendar"` (`10x5`), `"wall-calendar-11x17"` (`11x17`). Không có `provider`. Ví dụ: `sets/dreamship-wall-2027.json`, `sets/dreamship-desk-2027.json`.

Ô ngày của lịch để bàn thấp: tháng có 6 hàng mà một ngày mang ba dòng nhãn sẽ bị `build` từ chối, khi đó rút ngắn nhãn.
