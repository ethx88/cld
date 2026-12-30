# CLD — tiến độ và kiểm thử

## 2026-12-31 — Giai đoạn 1: đọc lại DPI của file in

- Nền: `aab2550a7546cec40565b5c277a0c387ad906877` (CLI Python/Pillow). Đã đọc kiến trúc cấu hình → chuẩn → lịch/bố cục → file in → manifest → phiếu duyệt → gói.
- Đã tái hiện trên bản nền: bộ nháp Printify 26 PNG (3375×2625), Dreamship bàn 14 PNG (3075×1575), đều có pHYs đúng. Thử lỗi có chủ đích chỉ thay mật độ dọc của một bìa Dreamship từ 300 thành 150 DPI; pixel giữ nguyên nhưng chốt cũ cho qua trước khi tạo hash. Đây là thử lỗi tổng hợp, không phải bằng chứng trình dựng bình thường sinh file lỗi.
- Ma trận đọc file gồm 22 biến thể PNG/JPEG, trong đó chốt cũ nhận nhầm 9 trường hợp so với hợp đồng file in được dựng (bao gồm JPEG chỉ EXIF đúng vật lý nhưng không có JFIF tuyệt đối). Giữ nguyên quy tắc làm tròn DPI theo số nguyên, kiểm cả X/Y và yêu cầu JFIF inch/cm cho JPEG đầu ra. Không thay render, bố cục, ảnh đầu vào, chuẩn nhà in hay quy tắc duyệt.
- Kiểm thử cần giữ 40 mặt in hợp lệ, manifest/contact sheet/hash và gói nháp không đổi; thử lỗi phải dừng trước khi thay build/gói trước đó. Các kiểm thử đọc file nhỏ bao phủ cả trục, đơn vị, ngưỡng làm tròn, trường hợp chỉ EXIF và chốt hash. Bộ nền 30 kiểm thử đạt.
- Đối chiếu khái niệm: [Pillow 13.0.0, commit 293218a (MIT-CMU)](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/LICENSE), đọc [PNG pHYs](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/src/PIL/PngImagePlugin.py#L581-L597), [JFIF](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/src/PIL/JpegImagePlugin.py#L95-L110) và [EXIF fallback](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/src/PIL/JpegImagePlugin.py#L520-L547). Lớp đọc EXIF fallback có thể dùng X cho cả hai trục; JPEG mới của CLD vốn được lưu với DPI tuyệt đối riêng. Không chép mã hay thêm dependency.

## Tiếp theo (chưa thực hiện)

1. Kiểm riêng khi lỗi I/O lúc thay thư mục build/out: gói hợp lệ đã có phải được bảo toàn, xác minh bằng thư mục tổng hợp, giữ chốt hash/phiếu duyệt.
2. Kiểm kiểu dữ liệu lồng và ngày của phiếu duyệt; lỗi cần chỉ đúng trường, không biến lời tự khai thành bằng chứng xác thực.
3. Kiểm lịch nhuận/xuyên năm trên các khổ và ảnh contact sheet; xác minh lại chuẩn chỉ khi có nguồn hợp lệ, không tự bỏ `unverified`.
4. Đo chi phí nén/đọc/resize trên cùng dữ liệu nếu cần tối ưu; giữ byte và hash khi có thể. Không suy diễn về tốc độ toàn hệ thống hay bản in.

Giới hạn: thử nghiệm trên CLI cục bộ và ảnh tổng hợp. Chưa xác minh bản in vật lý, catalog trực tiếp, người duyệt hay quy trình đăng bán.
