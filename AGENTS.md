# Làm việc với CLD

CLD là CLI Python/Pillow chạy cục bộ để dựng lịch print-on-demand; không phải công cụ đăng bán hoặc đặt in.

## Bắt đầu

- Đọc [README.md](README.md), [PRD](docs/PRD.md) và [nhật ký giai đoạn](docs/PHASES.md).
- Dùng [calendar-set](skills/calendar-set/SKILL.md) để viết JSON và [lich-printify](skills/lich-printify/SKILL.md) cho quy trình nghiên cứu, người viết, người duyệt khác và chủ dự án.
- Khám phá mẫu/khổ trước khi viết JSON: `python3 -B pcal.py catalog --json`. Đây chỉ là dữ liệu cấu hình cục bộ; chỉ dùng dòng `status: "valid"`, xem lỗi từng dòng bị chặn dù còn dòng hợp lệ. Không phải catalog trực tuyến hay duyệt bán.
- Sau khi chọn đúng dòng catalog đã khai, lấy JSON khởi đầu **chỉ trên stdout**: `python3 -B pcal.py new <id> --stdout --printer dreamship --template desk-calendar --size 10x5`. Printify chỉ thêm `--provider <id>` nếu đã chọn provider đúng khổ; không tự chọn hay giữ provider mặc định từ mẫu cũ. Lưu payload vào file mới riêng khi được yêu cầu, chỉnh nội dung rồi check; không ghi đè file người dùng. Mẫu giữ placeholder và lựa chọn chủ dự án rỗng, chưa đủ bán.
- Xem bằng chứng bản dựng đã lưu: `python3 -B pcal.py status sets/<id>.json --json`. Chỉ kiểm byte/hash các mặt khai trong manifest cũ, dữ liệu bộ lịch hiệu lực và hash phiếu đã lưu. Kể cả exit 0, `input_freshness`, `approval` và `package_status` vẫn `not_checked`: ảnh cùng đường dẫn có thể đã đổi; không dùng kết quả này thay dựng/kiểm/duyệt mới.
- Chạy từ thư mục gốc: `python3 -B pcal.py check sets/<id>.json --json`. Đây là kiểm chỉ đọc; đọc exit code và một JSON object schema_version 1. `ok: true` chỉ nói kiểm kỹ thuật đạt. Xem `warnings`, `readiness_gaps`, `errors`; `review_checked` luôn false, `package_status` luôn not_checked. `next_action` là gợi ý, không phải phép tự chạy.

- Khi đổi năm/tháng bắt đầu hoặc có sự kiện ghi ngày cụ thể, dùng `check sets/<id>.json --json --date-span` (schema_version 2, opt-in). `date_span` báo tháng đầu/cuối hiệu lực và chỉ số gốc (từ 0) của các sự kiện một lần nằm ngoài 12 tháng; xem lại theo brief, không tự sửa hoặc xóa ngày, không chọn locale thay chủ dự án. Chỉ là thông tin, không phải lỗi/điều kiện bán; schema 1 không đổi, nếu kiểm lỗi thì date_span là null.
- Khi kiểm báo `status: "error"`, sửa trường được chỉ ra trong `errors` (ví dụ `months[0]: must be an object`) rồi kiểm lại. `internal_error` là lỗi ngoài dự kiến: xem chẩn đoán stderr, không tự suy diễn thành lỗi dữ liệu hay bỏ qua chốt.

- Khi đã được phép **dựng file**, dùng `python3 -B pcal.py build sets/<id>.json --json` để nhận đúng artifact vừa dựng (schema 1): folder, files_dir, manifest, contact, contact_guides, digest đầy đủ và file_count. Đây vẫn là build có ghi file, không phải check/dry-run. Đường dẫn tương đối gốc repo; không đoán `latest`, không coi OK là duyệt/bán, vẫn xem warnings/readiness_gaps và yêu cầu người duyệt khác. Lỗi có artifact null, không đảm bảo hoàn tác file đã ghi.

- Chỉ khi được yêu cầu tạo phiếu mới, dùng `python3 -B pcal.py review sets/<id>.json --json` để nhận đường dẫn tương đối gốc repo của artifact và `review_sheet.path`/full digest/state blank. Lệnh dựng lại rồi ghi phiếu trống như review cũ, **có thể reset cả phiếu đã điền cùng digest**; đừng gọi lại chỉ để tìm đường dẫn hay xem kết quả. Không tự điền/duyệt/verdict/gói, người xem khác phải thực sự xem file. Exit 0 không chứng nhận đã duyệt/bán; lỗi có artifact/review_sheet null, không hứa hoàn tác.

- Kiểm chỉ đọc phiếu cụ thể trước bàn giao: `python3 -B pcal.py review-check PHIEU.json --digest FULL_DIGEST --json`, lấy full digest từ kết quả review/build đã định, không reset phiếu để tìm đường dẫn. Exit 0 chỉ là cấu trúc và hash caller khớp; đọc `unfilled_fields` (phiếu trống vẫn có thể ok; false là đã điền chứ không phải đạt). Không coi danh sách rỗng là duyệt thật; không tự điền, không mở/render artifact, không lưu verdict/gói, review_checked false và approval/package_status not_checked. Người xem khác phải thực sự xem và chịu trách nhiệm nhận xét; giữ chốt verdict riêng. Lỗi hash/cấu trúc/file/đường dẫn có errors, không bỏ qua.
  
- Chỉ khi có yêu cầu rõ ghi verdict từ phiếu đã do người xem khác lập, dùng `python3 -B pcal.py verdict sets/<id>.json PHIEU.json --json`. Đây là lệnh ghi/dựng lại, không phải review-check. Exit 0 và state accepted chỉ là chốt phiếu cũ đạt; exit 1 state rejected vẫn có thể đã lưu verdict, xem findings cố định (không có nội dung note). Nhận record_path thực trả và checked_build_digest của bản dựng được kiểm; không tự suy diễn hash phiếu stale khớp. Review_checked true khi có kết quả hoàn chỉnh, approval/package_status vẫn not_checked. Xem warnings/readiness_gaps và giữ các chốt quyền ảnh/owner/package riêng, không tự gửi/điền/duyệt. Lỗi report null không bảo đảm chưa ghi file; không chạy lại tự động.

- Chỉ khi được phép đóng gói thực sự, dùng `python3 -B pcal.py package sets/<id>.json --json` (hoặc thêm `--draft` nếu được yêu cầu bản nháp rõ ràng). Đây là hành động ghi/dựng như package cũ, không phải check. Chỉ dùng package paths/digest đúng khi exit 0 và receipt package có dữ liệu của lần gọi. Normal chỉ ready_for_owner_approval, chưa duyệt/đăng; draft_not_for_sale, review_checked false. Khi exit 1/package null, build/latest có thể đã đổi mà out còn gói cũ; không gửi nhầm gói, không tự retry/fallback/draft. Xem errors nhãn chốt an toàn, không note/reviewer/exception thô, errors không cho phép bỏ chốt owner/quyền ảnh/duyệt thật. Approval not_checked, không upload/đặt in.

- Nếu giữ kết quả package để bàn giao sau, lưu receipt exit 0 tin cậy của lần gọi và **byte manifest nguyên gốc ngay lúc đó**, trước writer khác. `out` cùng khóa có thể đã là bản mới. Dùng `printcal.handoff.verify_upload(receipt, captured_manifest_bytes, root=ROOT)` như ví dụ [README](README.md): nhận đúng các Path mặt in nếu manifest và full digest/tập file/hash khớp, lỗi thì dừng (không fallback/latest/repackage). Chỉ áp dụng trong workspace riêng không writer khác, không kiểm preview/OPEN/ZIP, freshness, authenticity hoặc approval; nếu cần giao các file đó, lưu và kiểm checksum riêng.

## Ranh giới

- `new`, `build`, `review`, `verdict`, `package` có thể ghi file. Chỉ khám phá/kiểm thì không gọi chúng; dùng review-check cho phiếu cụ thể đã có. Gọi lại `review` tạo phiếu trống mới; tránh xóa phiếu đã điền. Phiếu duyệt gắn hash đầy đủ, người viết không tự duyệt.
- Không tự ghi lựa chọn chủ dự án, tự xác nhận quyền ảnh hoặc bịa nghiên cứu/duyệt. Thiếu điều kiện thì chỉ gói nháp khi được yêu cầu, ghi rõ không bán. Không bỏ qua chốt bằng sửa chuẩn/phiếu, không đăng hoặc tải lên nhà in, không đặt in/chi tiền.
- Thông số nhà in lấy từ `data/printers/` và `data/standards/`; không đoán thông số chưa xác minh. Xem `preview/contact.png`, `contact-guides.png` và ảnh in thật, không suy diễn chất lượng in vật lý.

## Khi sửa code

- Giữ cấu trúc/exit code mặc định và chốt kiểm; ưu tiên cải tiến có thể nghiệm thu bằng dữ liệu tổng hợp, không ảnh hưởng bản hợp lệ trước đó.
- Chạy `python3 -B -m unittest discover -s tests -v` và cập nhật [PHASES](docs/PHASES.md) với phạm vi/kiểm thử/giới hạn.
