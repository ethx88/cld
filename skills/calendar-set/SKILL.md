---
name: calendar-set
description: Làm một bộ lịch in (Printify hoặc Dreamship) từ nghiên cứu người mua tới gói file. Agent viết một file JSON trong sets/, script kiểm, dựng và đóng gói. Không đăng Printify/Dreamship/Etsy, không đặt in, không chi tiền.
---

# Viết một bộ lịch

Chạy từ thư mục gốc: `python3 -B pcal.py ...`. Nói với chủ dự án bằng tiếng Việt; chữ in trên lịch theo ngôn ngữ người mua.

## Thứ tự

1. **Nghiên cứu.** Ai mua, ai dùng, họ làm gì với tờ lịch. Cần ba loại bằng chứng: `use`, `buyer`, `counter` (lý do có thể không bán được), từ ít nhất hai trang bạn đã tự mở và đọc. Bài bán hàng của nhà cung cấp công cụ là bằng chứng yếu, ghi vào `limitation`. Không bịa.
2. **Chủ dự án chọn.** Bạn không tự điền `research.selection`.
3. **Viết JSON.** Chọn dòng hợp lệ trong `catalog --json`; lấy mẫu qua `new <id> --stdout --printer dreamship --template desk-calendar --size 10x5` (đổi tuple theo lựa chọn). Printify chỉ thêm `--provider <id>` nếu đã chọn provider hợp khổ. Stdout không ghi file; lưu riêng vào file mới, chỉnh nội dung rồi kiểm. Hoặc dùng `new <id>` như trước (mẫu Printify mặc định; nếu đổi sang Dreamship phải bỏ provider không phù hợp). Ghi quyền ảnh theo bằng chứng thật, không bịa quyền; không tự ghi lựa chọn owner hay duyệt.
4. **Chọn theo mục đích.** Các nhánh sau không phải chuỗi bắt buộc; giữ cùng năm/tháng bắt đầu hiệu lực trong check/build/review/status/verdict/package (truyền lại `--year` và `--start-month` đã chọn). Khi chỉ cần kiểm không ghi file, dùng `check sets/<id>.json --json` (vẫn kiểm bố cục trong bộ nhớ); khi đổi năm/tháng hoặc cần xem ngày một lần, dùng thêm `--date-span` (schema 2, báo tháng đầu/cuối và chỉ số sự kiện ngoài phạm vi, không báo sự kiện lặp; không tự dời/xóa ngày hoặc chọn locale, date_span null là chưa kiểm thành công). Nếu được phép **chỉ dựng artifact**, dùng `build sets/<id>.json --json` (có ghi file, không phải dry-run). Nếu được yêu cầu rõ cả artifact và **phiếu trống mới** cho người xem khác, dùng `review sets/<id>.json --json` một lần; nó đã dựng một lần và ghi phiếu, không cần build riêng chỉ để lấy artifact. Vẫn check hoặc build độc lập nếu có mục đích riêng, ví dụ kiểm không ghi hoặc xem thử trước khi được phép tạo phiếu. Lấy đúng artifact/digest/contact/contact_guides/files_dir từ receipt của lệnh đã chạy, và review_sheet nếu có; xem warnings/readiness_gaps, không coi exit 0 là đủ bán. Mở hai contact sheet và vài file in ở cỡ thật. Nếu artifact null thì báo lỗi, không suy diễn đã hoàn tác file. Lỗi công bố build có thể đã phục hồi artifact/phiếu cùng digest, giữ bản cũ ở recovery path `.previous-build-*` hoặc đã công bố bản mới nhưng dọn backup/ghi latest lỗi. Human/chẩn đoán build/review có đường dẫn cục bộ khi cần; verdict/package JSON vẫn phase-only/null. Dừng, không tìm/chọn backup tự khôi phục/xóa, reset phiếu, record/gói, retry/fallback; không bảo đảm crash/nhiều writer/atomic latest.
5. **Người khác duyệt.** Nếu nhánh review ở bước 4 đã tạo phiếu, dùng ngay receipt đó, không tạo lần hai. Nếu trước đó chỉ dựng artifact, chỉ khi nay được phép tạo phiếu trống mới, `review sets/<id>.json --json` vẫn dựng lại rồi ghi/reset phiếu trống như trước; lấy artifact và review_sheet.path/digest (state blank). Vì có thể xóa nội dung phiếu đã điền cùng digest, không gọi lại chỉ để xem đường dẫn. Người xem (lượt làm việc khác) thực sự xem file rồi điền phiếu. Có thể chạy chỉ đọc `review-check PHIEU.json --digest FULL_DIGEST --json`, dùng đường dẫn cụ thể và full digest đã lưu từ receipt đúng bản dựng; kiểm cấu trúc và hash caller, xem `unfilled_fields` (false là đã điền, không phải đạt), không tự điền/sửa, không dựng/reset, không suy diễn đã duyệt từ exit 0 hoặc danh sách rỗng. Khi được yêu cầu ghi thực sự từ phiếu đã điền của người xem khác, dùng `verdict sets/<id>.json PHIEU.json --json` với cùng override năm/tháng đã chọn: dựng một lần và ghi/chốt như cũ, nhận record_path và checked_build_digest; accepted chỉ qua chốt phiếu, rejected vẫn có thể đã lưu, findings không kèm note. Lỗi null không hứa hoàn tác, đừng tự chạy lại; approval/package_status vẫn not_checked. Không tự điền/duyệt hoặc thay chốt owner/rights, vẫn cần người xem khác. Người viết không tự duyệt. `review --json` exit 0 chỉ xác nhận đã dựng artifact và tạo phiếu trống, không phải duyệt; lỗi null không bảo đảm hoàn tác build.
   **Nhiều kỳ:** một SET JSON có một verdict hiện tại theo đường dẫn file, không theo year/start_month; phiếu B đúng cấu trúc bị từ chối vẫn thay record A dù artifact A nguyên. Nếu cần hai verdict độc lập cùng tồn tại, chọn ID khác nhau và đường dẫn JSON khác nhau ngay từ đầu (không đổi tên bộ đang làm hay chuyển ảnh tương đối); giữ riêng phiếu hoàn thành thật, receipt, full digest và kỳ, giữ override đúng trong mỗi bộ. Với một SET, làm verdict/package tuần tự và chỉ khi được yêu cầu. Status A có thể exit 0/artifact khớp nhưng review_hash mismatch; normal A vẫn bị chặn. Khi record đổi, dừng báo lý do, không tự ghi lại verdict, phục hồi record hay đổi draft; không dùng gói cũ thay lượt lỗi. Kiểm receipt/verify_upload không phải approval.
   **Kiểm đúng bản dựng đã lưu:** dùng `status sets/<id>.json --digest FULL_DIGEST --json` cùng năm/tháng hiệu lực từ receipt nếu cần artifact A khi latest đã sang B. Full 64 hex thường, tiền tố chỉ để tìm thư mục; đối chiếu toàn bộ hash manifest trước đọc mặt/phiếu, không đọc latest hay fallback/dựng lại nếu thiếu/lỗi. Metadata và hash phiếu kiểm trạng thái hiện tại của SET, không xác thực/freshness/approval. Không có digest thì status vẫn theo latest.
   Nếu status (cả hai chế độ) báo `artifact.state: invalid`, lỗi `manifest: duplicate JSON field`, manifest có member trùng kể cả cùng giá trị hoặc lồng. Dừng giữ bytes gốc, không tự chọn một occurrence, sửa/dựng lại hoặc fallback; mặt/phiếu/metadata chưa kiểm. Quy tắc chỉ cho manifest lịch sử, không đổi SET/phiếu hoặc chốt duyệt.
6. **package.** Chỉ khi được yêu cầu đóng gói thực sự, dùng `package sets/<id>.json --json`; nếu được yêu cầu nháp, dùng thêm `--draft` và ghi rõ không bán. Chỉ giao đúng package.folder/upload_dir/OPEN/digest từ receipt exit 0 của lần gọi; normal ready_for_owner_approval vẫn chưa được duyệt, draft review chưa kiểm. Nếu package null, build/latest có thể đã đổi và out còn gói cũ; không lấy gói đó thay kết quả mới, không tự chạy lại hoặc đổi sang draft. Findings/lỗi máy không kèm nội dung note hay exception. Không bỏ chốt quyền/owner/duyệt, không upload/đặt in. Khi lỗi bước công bố cuối, A có thể đã được phục hồi, còn tại recovery path cục bộ trong `.previous-package-*` cùng cấp, hoặc B đã công bố nhưng backup dọn không xong. Machine vẫn null; human có đường dẫn cụ thể khi cần xử lý thủ công. Không quét/chọn backup, tự di chuyển/xóa/khôi phục hay suy diễn rollback/approval; dừng và báo lỗi, không tự retry/fallback. Chỉ workspace đơn writer, không bảo đảm crash/concurrency.

7. **Bàn giao upload sau.** Lưu receipt package exit 0 tin cậy và byte manifest nguyên gốc ngay sau lần gọi (không capture lại từ out đã đổi). Dùng helper Python `printcal.handoff.verify_upload(receipt, captured_manifest_bytes, root=ROOT)` theo [README](../../README.md) để kiểm đúng full digest/manifest/tập mặt in SHA-256, nhận tuple đường dẫn tuyệt đối. Nếu lỗi, dừng, không fallback latest hoặc tự package lại. Chỉ dùng ở workspace riêng không writer khác; không xác thực receipt, kiểm freshness/approval hay checksum preview/OPEN/ZIP (file đó cần checksum riêng). Không upload/đăng bán.

   **Tên mặt và thứ tự:** tuple verify_upload là basename theo thứ tự từ điển, không ghép theo chỉ số hoặc tên tháng. Match đúng basename; thứ tự xem cục bộ lấy từ format/mảng pages[].position của template đã giữ ở bản dựng, không lấy thứ tự key manifest. Printify 1368 có 26 file nhưng 14 ô contact (12 cặp art/grid); đọc year/month ở grid/combined, mặt art nối theo slot với grid. Không đoán tháng từ label; đây không xác nhận mapping nhà in hay checksum contact, không phải phê duyệt.

## File JSON

```json
{
  "id": "my-set", "title": "…", "written_by": "tên lượt làm việc của bạn",
  "template": "1368", "size": "11x8.5", "provider": "99",
  "year": 2027, "start_month": 1, "week_start": "sunday",
  "holidays": ["us"],
  "events": [{"date": "03-20", "label": "…"}, {"date": "2027-09-01", "label": "…"}],
  "theme": {"paper": "#FBF8F2", "ink": "#22262B", "accent": "#2F5D50", "rule": "#8C918C", "holiday": "#8A3B12"},
  "cover": {"title": "…", "subtitle": "…", "art": {"file": "art/my-set/cover.png", "rights": "…"}},
  "months": [{"art": {"file": "art/my-set/01.png", "focus": [0.5, 0.5], "rights": "…"}, "caption": ""}],
  "back": {"title": "…", "note": "…"},
  "research": {
    "buyer": "…", "user": "…",
    "evidence": [{"kind": "use", "source": "https://…", "date": "2026-12-25", "observation": "…", "limitation": "…"}],
    "selection": null
  }
}
```

- `printer`: nhà in, mặc định `printify`; dữ liệu ở `data/printers/`. Với `dreamship`: template, khổ và điểm còn phải xác nhận ở `docs/dreamship.md`; không có `provider`.
- `size`: chuỗi key chính xác từ dòng catalog cục bộ đã chọn (ví dụ `"11x8.5"`), không mảng kích thước/object/số/null/boolean. Nếu báo `size: use an exact text key from the local catalog`, chọn key thật; không trim/ép kiểu hay tự đoán khổ. Giữ lựa chọn provider và các chốt kiểm như trước.
- `holidays`: khai mảng ID ngày lễ từ `data/holidays/`, ví dụ ["us"]; bỏ khóa vẫn mặc định ["us"], [] không nạp ngày lễ (vẫn giữ events). Null/boolean/số báo `holidays: use a list of local holiday IDs, or [] for no holidays`; hỏi/chọn rõ ý muốn, không tự ép kiểu hay suy diễn locale, không sửa ngầm iterable của bộ cũ.
- Trong object `research`, khai `evidence` là mảng object; chưa có bằng chứng thì để [] hoặc bỏ khóa. Lỗi shape `research.evidence: must be an array` / `research.evidence[N]: must be an object` (N từ 0) cần sửa rõ, không ép kiểu hay đổi legacy rỗng. Row object thiếu nội dung vẫn có readiness gaps; không tự bịa nguồn/nhận xét/quyền hoặc chọn thay owner.
- `moon_phases`: `true` để vẽ bốn pha trăng chính, mặc định tắt; `moon_timezone` mặc định `America/New_York`. Chỉ bật khi chủ dự án yêu cầu.
- `months` đúng 12 mục theo **thứ tự của lịch**: mục đầu là tháng bắt đầu.
- `events`: `MM-DD` lặp mỗi năm, `YYYY-MM-DD` một lần. Nhãn ngắn là chuỗi có nội dung, không boolean/số/list/object hoặc chỉ khoảng trắng; không vừa ô thì build báo lỗi. Giữ nguyên nhãn hợp lệ và thứ tự (không trim/ép kiểu); lỗi `events[N].label: non-empty text` cần sửa rõ sau chốt ngày. Không có sự kiện thì dùng []; không dùng nhãn trắng để mong chỉ tô màu số ngày. Nếu brief cần đánh dấu ngày không chữ, hỏi rõ thay vì tự thêm nhãn.
- Chữ in: `cover.title` là chuỗi bắt buộc theo chốt cũ; `cover.subtitle`, `back.title`, `back.note`, `months[N].caption` có thể bỏ hoặc ghi chuỗi rỗng, nếu khai phải là chuỗi (không null/boolean/số/list/object). Bỏ `back` để dùng {} hoặc khai object. Lỗi `...: text` / `back: must be an object` cần sửa rõ trước glyph/bố cục/dựng/ghi; giữ nguyên Unicode/khoảng trắng hợp lệ, không tự trim/ép kiểu/chèn chữ, vẫn giữ chốt năm in/duyệt.
- Chữ in (tiêu đề, năm trong phụ đề) không tự đổi theo `--year`. Đổi năm thì sửa lại chữ; lịch vắt hai năm ghi cả hai (`2027-2028`), nếu không `package` từ chối.
- Chưa có ảnh: `{"placeholder": "hills"}`. Ảnh giữ chỗ không bao giờ đóng gói bán được.
- Đường dẫn `file` tính từ thư mục chứa file JSON.
- Object ảnh khai đúng một selector: `file` là chuỗi đường dẫn (không null/boolean/số/list/object; lỗi `...art.file: path text`) hoặc `placeholder` là chuỗi tên cục bộ hợp lệ (lỗi lựa chọn cũ nếu sai kể cả list/object). Không tự trim/ép kiểu đường dẫn hay bỏ lỗi focus; giữ chốt thiếu ảnh/quyền ảnh, không gói placeholder để bán.

## Ảnh

- Canvas 3375x2625 (tỉ lệ 9:7). Ảnh được cắt cho phủ kín; `focus` chọn phần giữ lại. Cần ít nhất 250 dpi sau khi phủ (khoảng 2813x2188 px).
- Trang ảnh tháng: gáy che khoảng 0.5 in phía **dưới**, lỗ treo ở giữa phía **trên**. Bìa trước ngược lại. Không đặt mặt, chữ hay chi tiết chính ở đó.
- Bìa trước có khung tiêu đề ở khoảng 1/4 phía dưới: chủ thể nằm cao hơn.
- Tự vẽ hoặc sinh bằng `image-use`. Không dùng tác phẩm, nhân vật, thương hiệu hay người thật của người khác; không đưa tên hoạ sĩ còn sống vào prompt. `rights` ghi: ai tạo, công cụ, ngày, prompt hoặc file nguồn.
- Chữ trong ảnh không được kiểm: đừng để ảnh chứa chữ.
- Thêm vào prompt `no painted border, no frame and no paper margin`, nếu không model hay vẽ viền giấy.
- Ảnh sinh ra khoảng 1428x1102 đến 1536x1024, chưa đủ 250 dpi: cần upscale và ghi bước đó vào `rights`.
- Điểm mở, chờ in thử: ảnh gốc khoảng 1428 px nên chi tiết thật chỉ khoảng 127 dpi, upscale không thêm chi tiết. Chưa sửa; xem bản in thử rồi mới quyết.

## Người duyệt

Mở contact sheet và từng file, mở lại trang bằng chứng, đối chiếu vài ngày lễ với nguồn ngoài. Mỗi câu trả lời ghi đã thấy gì. `reviewer` chỉ đúng lượt làm việc của bạn. Phiếu gắn với hash của file in và toàn bộ file JSON: đổi gì cũng phải xem lại.
