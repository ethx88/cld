# CLD — yêu cầu sản phẩm

## Mục tiêu và phạm vi

Dựng bộ lịch print-on-demand từ cấu hình JSON, có thể kiểm lại từng mặt in trước khi người duyệt và chủ dự án quyết định. CLI chạy cục bộ bằng Python/Pillow và font có sẵn; không cần tài khoản nhà in hay mạng để dựng. Hỗ trợ các chuẩn Printify/Dreamship đang lưu trong repo, không tự đoán thông số còn thiếu.

## Các luồng chính

- `new` tạo mẫu cấu hình; agent chọn theo mục đích: `check` kiểm cấu hình/lịch/chuẩn/bố cục trong bộ nhớ không ghi file; `build` khi được phép chỉ dựng artifact/file in/contact sheet/manifest; `review` khi được yêu cầu rõ cả artifact và phiếu trống mới, đã dựng một lần rồi ghi phiếu, không cần build riêng chỉ để lấy artifact. Check/dựng độc lập vẫn có ích nếu có mục đích riêng.
- `review` tạo/reset phiếu trống để người xem khác thực sự xem, không dùng để lấy đường dẫn phiếu đã điền; `verdict` ghi/chốt phiếu đúng bản dựng khi được yêu cầu. Giữ cùng năm/tháng bắt đầu hiệu lực cho check/build/review/status/verdict/package, giữ đường dẫn phiếu và full digest đã lưu cho review-check chỉ đọc. Không bỏ lượt dựng/chốt của verdict/package hay tự phê duyệt. `package --draft` đóng gói bản nháp có nhãn không bán; bản thường phải qua các chốt readiness và phiếu duyệt.
- Chủ dự án duyệt ý tưởng, quyền sử dụng ảnh, nội dung và bản in. Script không đặt hàng, không tải lên nhà in, không xác thực lời tự khai.

## Tiêu chí nghiệm thu

- Mặt in đúng số, tên, pixel, RGB đặc, DPI cả X/Y đọc từ file thực tế, kích thước file trong giới hạn; chuẩn riêng phải khớp dữ liệu nhà in đã ghim.
- Ngày, thứ, ngày lễ và pha trăng (nếu bật) đúng dữ liệu; chữ không lấn vùng cấm, nền phủ tràn lề.
- Gói nháp hiển thị rõ trạng thái; thay đổi nội dung làm đổi hash và vô hiệu phiếu duyệt cũ. Cải tiến không liên quan đến hình ảnh phải giữ nguyên mặt in và hash hợp lệ.
- Thông báo lỗi chỉ đúng chốt đang thất bại. Kiểm thử bằng dữ liệu tổng hợp, chạy qua CLI và đọc lại file; không suy diễn từ kết quả dựng sang chất lượng in thực tế.
- Agent khám phá mẫu/khổ qua catalog JSON chỉ đọc, có kết quả hợp lệ theo chuẩn cục bộ và lỗi riêng của cấu hình bị chặn, không bỏ qua cấu hình lỗi hoặc suy diễn thành catalog trực tuyến.
- Phân biệt một số lỗi hình dạng JSON tại biên nạp bộ lịch có thể sửa (trường/phần tử cụ thể trong errors) với lỗi nội bộ thật; không đổi dữ liệu hợp lệ, hash, schema kết quả hay quyền duyệt. Tháng bắt đầu hiệu lực là số nguyên thực sự 1..12, mặc định 1, áp dụng override trước kiểm; dừng trước kiểm ảnh/bố cục hoặc ghi file nếu sai. Không ép kiểu hoặc nới chốt đọc status/handoff. Ảnh file hợp lệ về cấu trúc có focus hiện diện là mảng đúng hai số không boolean, hữu hạn, 0..1; bỏ khóa giữ crop mặc định và dữ liệu hiệu lực cũ. Lỗi nhãn trường trước mở ảnh/render/ghi, không ép kiểu, không đổi placeholder/renderer/quyền ảnh.
- Agent xem bằng chứng bản dựng cũ chỉ đọc, tách khớp hash các mặt khai trong manifest, metadata hiệu lực và hash phiếu khỏi độ mới nguồn/duyệt/gói chưa kiểm. Không suy diễn tính xác thực hay chất lượng in, không tự dựng hoặc dùng file cũ bỏ qua chốt gói.
- ID bộ lịch dùng cùng quy tắc chuỗi khớp toàn bộ `[a-z0-9][a-z0-9-]*` ở legacy new, loader và reader; lỗi trường tĩnh nếu sai, không trim/ép kiểu hay migration đường dẫn/hash/receipt. Giữ chốt không ghi đè và quy tắc ID printer/template riêng hiện có.
- Agent lấy JSON khởi đầu chỉ stdout sau khi chọn đúng tuple cục bộ, provider nếu đã chọn phải hợp lệ với khổ; không tự chọn, không ghi đè hay bịa nghiên cứu/duyệt, giữ giao diện new cũ.
- Sự kiện phải có label là chuỗi không chỉ khoảng trắng; báo nhãn lỗi tĩnh theo index sau chốt ngày hiện hành, trước glyph/layout/build/ghi. Không trim/ép kiểu giá trị hợp lệ, không đổi thứ tự, map trùng lặp, ngày nhuận hoặc default no-event; không tự chuyển nhu cầu đánh dấu ngày không chữ thành nhãn.
- Kiểu chữ in hợp lệ: `cover.title` chuỗi và giữ chốt bắt buộc cũ; các khóa subtitle, back.title/note, months[N].caption nếu có phải là chuỗi, giữ trường bỏ/chuỗi rỗng và giá trị chữ hợp lệ; back bỏ hoặc object. Nhãn lỗi tĩnh theo trường sau các chốt nạp/ngày/nhãn hiện hành, trước glyph/năm in/bố cục/ghi, không ép kiểu/trim hoặc đổi dữ liệu hiệu lực, hash, status lịch sử, chốt bán/duyệt.
- Agent có thể yêu cầu phạm vi tháng và các sự kiện một lần nằm ngoài phạm vi hiệu lực qua check JSON opt-in schema 2; chỉ thông tin, không đổi schema 1, dữ liệu, điều kiện bán hay quyền duyệt.
- Sau một build được phép, agent có kết quả JSON opt-in về đúng bản dựng trả về, full digest/đường dẫn file in và preview/warnings/điều kiện chưa đủ; không đoán latest, không dựng hoặc duyệt lần hai, không hứa rollback hay biến kết quả thành phê duyệt.
- Sau yêu cầu tạo phiếu duyệt mới rõ ràng, agent nhận JSON opt-in về đúng artifact và phiếu trống vừa ghi/full digest; giữ semantics reset cùng digest, không tự điền/đánh giá/verdict/gói, không hứa hoàn tác hay cấp phép duyệt.
- Agent có thể kiểm chỉ đọc cấu trúc phiếu đã có, so đủ digest với giá trị caller và nhận danh sách trường chưa điền (không xuất nội dung nhận xét), tách khỏi status lịch sử, nhận xét/duyệt thật và hành động verdict ghi file. Phiếu trống hoặc nhận xét âm có thể hợp lệ cấu trúc; không tự điền, dựng, xác thực digest mới hay cấp phép bán.
- Sau yêu cầu ghi verdict rõ ràng, agent nhận JSON opt-in của đúng lần ghi/chốt hiện có, phân biệt accepted/rejected đã lưu với lỗi chưa hoàn thành; checked_build_digest thuộc bản dựng được kiểm, không tự khẳng định hash phiếu khớp hay quyền/owner/duyệt/gói. Không xuất nội dung note/reviewer từ phiếu, không tự điền/ghi lại hoặc hứa hoàn tác, giữ người xem khác và các chốt bán riêng.
- Mỗi đường dẫn SET JSON có một verdict hiện tại theo đuôi `.review.json`, không theo các override năm/tháng; kết quả âm nhưng đúng cấu trúc vẫn có thể thay record cũ, status artifact OK không đồng nghĩa đủ điều kiện package thường. Agent chọn ID khác nhau và đường dẫn JSON khác nhau ngay từ đầu nếu cần verdict độc lập cùng tồn tại; giữ phiếu hoàn thành thật/receipt/full digest/kỳ riêng, không đổi tên hay di chuyển ảnh của bộ đã duyệt. Với một SET, verdict/package tuần tự khi được yêu cầu; mismatch thì dừng, không tự ghi lại verdict, phục hồi record, tự duyệt; không dùng gói cũ thay lượt lỗi.
- Sau yêu cầu đóng gói rõ ràng, agent nhận JSON opt-in từ đúng out/manifest/full digest của lần package thành công; không lấy gói cũ cùng khóa hoặc build/latest nếu lần gọi lỗi. Draft giữ không bán/review chưa kiểm, normal qua chốt local để owner quyết định, không tự duyệt. Lỗi package null và nhãn an toàn (không ghi nội dung note/reviewer/exception), không hứa hoàn tác hoặc tự chạy lại/đổi draft/đăng bán.
- Khi bàn giao upload muộn, agent giữ receipt package thành công và manifest byte nguyên gốc ngay sau lần gọi; helper Python `printcal.handoff.verify_upload` chỉ đọc đối chiếu khóa gói/full digest/manifest chính xác/tập mặt in/hash trong workspace riêng, dừng nếu đã bị thay hoặc không an toàn. Không fallback, không tự dựng/gói lại, không coi đây là xác thực, freshness, phê duyệt hoặc checksum preview/OPEN/ZIP; không bảo đảm nhiều writer/race.
- Handoff đã kiểm byte chỉ đưa basename theo thứ tự từ điển; không ghép theo chỉ số hoặc tên tháng. Agent ghép tên mặt in, dùng mảng pages[].position/format của template đã giữ cho thứ tự xem cục bộ, manifest year/month ở grid/combined và art theo slot đồng hành. Tách số file in khỏi ô xem thử (ví dụ Printify 1368 có 26 file, 14 ô contact); giữ checksum riêng nếu giao contact/OPEN/ZIP, đây không xác nhận mapping nhà in, độ mới hay phê duyệt.
- Agent có đường kiểm chỉ đọc với kết quả JSON có version, phân biệt lỗi kiểm, cảnh báo, điều kiện chưa đủ và trạng thái chưa kiểm duyệt/gói. Không biến kết quả kỹ thuật thành duyệt người, quyền ảnh hay phép đăng bán.

## Chưa xác minh / ngoài phạm vi

Chưa có bản in thử vật lý. Chuẩn nhà in là snapshot được ghi ngày trong repo, không phải xác nhận catalog hiện tại. Quyền ảnh, chất lượng thẩm mỹ, người duyệt và an toàn lúc in vẫn cần con người. Không tự động hóa đăng bán, thanh toán, đặt in hoặc tải ảnh lên dịch vụ bên ngoài.

Nhật ký nghiệm thu và đầu việc tiếp theo: [PHASES.md](PHASES.md).
