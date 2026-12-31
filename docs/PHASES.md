# CLD — tiến độ và kiểm thử

## 2026-12-31 — Giai đoạn 1: đọc lại DPI của file in

- Nền: `aab2550a7546cec40565b5c277a0c387ad906877` (CLI Python/Pillow). Đã đọc kiến trúc cấu hình → chuẩn → lịch/bố cục → file in → manifest → phiếu duyệt → gói.
- Đã tái hiện trên bản nền: bộ nháp Printify 26 PNG (3375×2625), Dreamship bàn 14 PNG (3075×1575), đều có pHYs đúng. Thử lỗi có chủ đích chỉ thay mật độ dọc của một bìa Dreamship từ 300 thành 150 DPI; pixel giữ nguyên nhưng chốt cũ cho qua trước khi tạo hash. Đây là thử lỗi tổng hợp, không phải bằng chứng trình dựng bình thường sinh file lỗi.
- Ma trận đọc file gồm 22 biến thể PNG/JPEG, trong đó chốt cũ nhận nhầm 9 trường hợp so với hợp đồng file in được dựng (bao gồm JPEG chỉ EXIF đúng vật lý nhưng không có JFIF tuyệt đối). Giữ nguyên quy tắc làm tròn DPI theo số nguyên, kiểm cả X/Y và yêu cầu JFIF inch/cm cho JPEG đầu ra. Không thay render, bố cục, ảnh đầu vào, chuẩn nhà in hay quy tắc duyệt.
- Kiểm thử cần giữ 40 mặt in hợp lệ, manifest/contact sheet/hash và gói nháp không đổi; thử lỗi phải dừng trước khi thay build/gói trước đó. Các kiểm thử đọc file nhỏ bao phủ cả trục, đơn vị, ngưỡng làm tròn, trường hợp chỉ EXIF và chốt hash. Bộ nền 30 kiểm thử đạt.
- Đối chiếu khái niệm: [Pillow 13.0.0, commit 293218a (MIT-CMU)](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/LICENSE), đọc [PNG pHYs](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/src/PIL/PngImagePlugin.py#L581-L597), [JFIF](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/src/PIL/JpegImagePlugin.py#L95-L110) và [EXIF fallback](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/src/PIL/JpegImagePlugin.py#L520-L547). Lớp đọc EXIF fallback có thể dùng X cho cả hai trục; JPEG mới của CLD vốn được lưu với DPI tuyệt đối riêng. Không chép mã hay thêm dependency.

## 2026-12-31 — Giai đoạn 2: giữ phiếu duyệt khi dựng lại

- Nền: `87c8eb6855d569b4e8ec3dde3d73c193d10f695d`. Tái hiện qua CLI trên hai bản nháp Dreamship bàn tổng hợp: `review` sinh phiếu, điền tại chỗ, sau đó `verdict` đúng đường dẫn bị lỗi mất file; `build` không đổi nội dung cũng xóa phiếu đã điền. Bản sao ngoài thư mục build vẫn dùng được. Không phải sự cố mất phiếu của người dùng thật.
- Cải tiến chỉ mang file `review-blank.json` thường, giữ nguyên byte và mode, vào staging **trước khi** thay thư mục khi manifest cũ có đúng hash đầy đủ của bản vừa dựng. Không đọc lại phiếu để giả lập thành công rồi xóa file; không bỏ qua dựng/kiểm file mới. Nếu phiếu hoặc manifest không an toàn, không đọc được, khác hash đầy đủ hay sao chép thất bại thì dừng trước khi xóa bản cũ. Phiếu không theo hash mới; lệnh `review` được gọi lại để tạo phiếu trống vẫn là hành vi cũ.
- Nghiệm thu giữ nguyên 14 PNG 3075×1575, manifest/hash/contact sheet và gói nháp trước đó; metadata người mua thay đổi phải tạo hash mới dù file in giống nhau. Phiếu thử lỗi/stale/cùng người viết vẫn bị từ chối và lưu theo đúng quy tắc cũ; thiếu chọn ý tưởng/quyền ảnh vẫn chặn gói bán.
- Tham khảo khái niệm staging trước khi commit từ [Git v2.51.0, lockfile.h](https://github.com/git/git/blob/c44beea485f0f2feaf460e2ac87fdd5608d63cf0/lockfile.h#L5-L32) ([GPLv2](https://github.com/git/git/blob/c44beea485f0f2feaf460e2ac87fdd5608d63cf0/COPYING)). Git khóa và rename file; CLD không áp dụng đảm bảo đó cho việc thay thư mục có nội dung. Không chép mã, không thêm dependency. Chưa giải quyết lỗi I/O trong gói, mất điện hoặc người ghi đồng thời.

## 2026-12-31 — Giai đoạn 3: bảo toàn gói trước khi gói mới sẵn sàng

- Nền: `d3464b0e0a4b396ee4a9725a4e381def7b4c1d54`. Đã tái hiện trên bản nháp Dreamship bàn tổng hợp: gói cũ có đủ 21 đường dẫn (kể cả thư mục), sau khi thay chú thích bìa rồi cố ý gây lỗi sao chép preview ngay sau khi upload đủ 14 file, gói cũ chỉ còn 16 đường dẫn của upload, mất preview/manifest/OPEN. Đây là lỗi thử có chủ đích, không phải sự cố dữ liệu thật.
- Cải tiến: chuẩn bị gói mới trong thư mục tạm cùng thư mục cha, với thư mục gói bên trong có mode như trước. Sao chép upload, preview, manifest; đọc lại upload theo hash/chuẩn; ghi xong OPEN; sau đó mới thay đích. Lỗi trong các bước chuẩn bị giữ nguyên gói trước đó và dọn staging. Không đổi render, digest, phiếu duyệt, quyền ảnh, owner, trạng thái nháp hay nội dung hướng dẫn.
- Nghiệm thu: cùng một lỗi sao chép phải giữ nguyên toàn bộ byte/mode/đường dẫn gói cũ, chạy lại rõ ràng mới tạo gói hợp lệ mới. Bìa đổi theo chú thích, 13 mặt còn lại đúng byte; phiếu cũ vẫn không hợp lệ cho hash mới, gói bán vẫn bị chặn, phiếu và bản ghi cũ được giữ. Kiểm nhỏ bổ sung lỗi copy/verify/OPEN, thay gói thành công và đích symlink/file không an toàn bị từ chối.
- Học khái niệm staging trước commit từ [Git v2.51.0, lockfile.h](https://github.com/git/git/blob/c44beea485f0f2feaf460e2ac87fdd5608d63cf0/lockfile.h#L5-L32) ([GPLv2](https://github.com/git/git/blob/c44beea485f0f2feaf460e2ac87fdd5608d63cf0/COPYING)). Không sao chép mã hay thêm dependency; thao tác thay thư mục có nội dung không có cùng bảo đảm như rename file. Chưa xử lý lỗi tại bước xóa/rename cuối, mất điện hoặc ghi đồng thời; chưa in thử.

## Tiếp theo (chưa thực hiện)

1. Kiểm riêng lỗi tại bước công bố cuối của build/out (xóa/rename), sau khi đã chuẩn bị gói đầy đủ; chưa bảo đảm giao dịch khi mất điện hoặc nhiều người ghi đồng thời.
2. Kiểm kiểu dữ liệu lồng và ngày của phiếu duyệt; lỗi cần chỉ đúng trường, không biến lời tự khai thành bằng chứng xác thực.
3. Kiểm lịch nhuận/xuyên năm trên các khổ và ảnh contact sheet; xác minh lại chuẩn chỉ khi có nguồn hợp lệ, không tự bỏ `unverified`.
4. Đo chi phí nén/đọc/resize trên cùng dữ liệu nếu cần tối ưu; giữ byte và hash khi có thể. Không suy diễn về tốc độ toàn hệ thống hay bản in.

Giới hạn: thử nghiệm trên CLI cục bộ và ảnh tổng hợp. Chưa xác minh bản in vật lý, catalog trực tiếp, người duyệt hay quy trình đăng bán.
