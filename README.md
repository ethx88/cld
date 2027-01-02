# cld: lịch in theo yêu cầu cho nhiều nhà in

File in cho lịch print-on-demand của nhiều nhà in, hiện có **Printify** và **Dreamship**. Nhà in được khai bằng dữ liệu. **Mỗi bộ lịch là một file JSON**, script kiểm, dựng, xem thử và đóng gói. Agent nghiên cứu và viết, người khác người viết duyệt, chủ dự án chọn ý tưởng và duyệt. Script không đăng lên Printify, Dreamship hay Etsy, không đặt in.

Mẫu dựng được, chưa in thử:

- **Printify** blueprint 1368 (lịch treo tường trống), khổ 11x8.5, 26 file 3375x2625 px ở 300 DPI.
- **Dreamship**: lịch treo tường 11x8.5, 12x12, 14x11.5, 11x17 và lịch bàn 10x5: [docs/dreamship.md](docs/dreamship.md).

Quy trình làm một bộ lịch, từ chọn ý tưởng đến gói chờ duyệt: [skills/lich-printify/SKILL.md](skills/lich-printify/SKILL.md).

## Chạy

Cần Python 3 và Pillow. Không cần mạng hay tài khoản. Font (Inter, Fraunces, giấy phép OFL) nằm trong `fonts/`.

Các ví dụ dưới đây là những lệnh riêng theo nhu cầu, **không chạy nguyên danh sách**:

- Khám phá: `python3 -B pcal.py catalog --json`; xem bản dựng lịch sử: `python3 -B pcal.py status sets/sample-2027.json --json` (chỉ đọc).
- Tạo file mẫu được phép: `python3 -B pcal.py new ten-bo-lich`.
- Chọn một mục đích: kiểm chỉ đọc `python3 -B pcal.py check sets/sample-2027.json`; **hoặc** chỉ dựng file `python3 -B pcal.py build sets/sample-2027.json`; **hoặc** dựng và tạo phiếu trống mới khi được yêu cầu `python3 -B pcal.py review sets/sample-2027.json`. Không mặc định build rồi review.
- Với phiếu đã có: `python3 -B pcal.py review-check PHIEU.json --digest FULL_DIGEST --json` (chỉ đọc). Chỉ khi được phép ghi nhận kết quả do người khác xem, mới dùng `python3 -B pcal.py verdict sets/sample-2027.json PHIEU.json`.
- Chỉ khi được phép đóng gói: `python3 -B pcal.py package sets/sample-2027.json` (bản để chủ dự án duyệt); hoặc `python3 -B pcal.py package sets/sample-2027.json --draft` (bản nháp ghi rõ không bán, nếu được yêu cầu riêng).
- Kiểm thử code: `python3 -B -m unittest discover -s tests`.

`--year 2028` và `--start-month 7` ghi đè giá trị hiệu lực của lần gọi, không sửa file JSON. `start_month` hiệu lực phải là số nguyên JSON từ 1 đến 12 (ví dụ `7`, không phải `true`, `7.0` hoặc chuỗi `"7"`); nếu thiếu mặc định là 1. Override nguyên hợp lệ vẫn thay giá trị thô không hợp lệ. Lỗi `start_month: integer 1..12` dừng trước kiểm ảnh/bố cục, dựng, ghi phiếu hoặc đóng gói; không tự ép kiểu hay sửa dữ liệu đã lưu.

### Chọn lệnh theo mục đích (agent)

Đây là các lựa chọn, **không phải chuỗi bắt buộc**. Chạy từ gốc repo. Ví dụ bên dưới dùng cùng năm/tháng bắt đầu hiệu lực (2028/7) để minh họa cú pháp; phải dùng bộ lịch và thời kỳ đã được yêu cầu, kiểm lại năm in trên bìa vì override năm không tự đổi tiêu đề. Mẫu placeholder không phải ví dụ gói đủ điều kiện bán.

**1. Chỉ cần bằng chứng không ghi file, kiểm lỗi/bố cục.** Dùng check; nó vẽ/kiểm bố cục trong bộ nhớ, không chỉ đọc schema rẻ tiền, và không sinh file in hay phiếu. Dùng schema 1:

```sh
python3 -B pcal.py check sets/dreamship-desk-2027.json --year 2028 --start-month 7 --json
```

Hoặc nếu cần đối chiếu phạm vi ngày một lần, dùng schema 2 thay cho lệnh trên:

```sh
python3 -B pcal.py check sets/dreamship-desk-2027.json --year 2028 --start-month 7 --json --date-span
```

Vẫn xem exit/status/errors/warnings/readiness_gaps (và date_span nếu yêu cầu); kiểm chỉ đọc có giá trị độc lập, chẳng hạn trước khi được phép ghi hoặc kiểm phạm vi ngày, không bỏ nó nếu có mục đích riêng. `next_action` chỉ là gợi ý, không cấp phép chạy tiếp.

**2. Được phép dựng, chỉ dựng file và xem thử, chưa yêu cầu phiếu mới.** Dùng build một lần; nhận artifact, manifest/contact/contact_guides/files_dir và full digest từ chính receipt, không tạo/reset phiếu.

```sh
python3 -B pcal.py build sets/dreamship-desk-2027.json --year 2028 --start-month 7 --json
```

**3. Được yêu cầu rõ cả artifact và phiếu trống mới cho người xem khác.** Dùng review một lần:

```sh
python3 -B pcal.py review sets/dreamship-desk-2027.json --year 2028 --start-month 7 --json
```

Review đã thực hiện một lượt build đầy đủ rồi ghi một phiếu trống, trả cả artifact giống build (folder/manifest/files_dir/contact/contact_guides/full digest/file_count) và review_sheet.path/digest/state blank, warnings/readiness_gaps. Vì vậy **không cần một lượt build riêng chỉ để lấy artifact** trước review. Nếu đã dựng độc lập để xem thử rồi mới có yêu cầu tạo phiếu, review vẫn dựng như cũ. Đây là bỏ đúng một lượt build dư trong nhánh kết hợp, không phải benchmark tốc độ hay giảm công của từng lần dựng.

Chỉ tạo/reset khi được phép: review có thể reset phiếu đã điền cùng digest; không gọi review để tìm đường dẫn. Lưu receipt thành công/đường dẫn phiếu và full digest đã lưu trong phiên bàn giao; nếu đã có phiếu, lấy đường dẫn cụ thể đó, không tạo lại. Exit 0 không nói đã duyệt; lỗi artifact/review_sheet null không bảo đảm hoàn tác file. Người xem khác phải thực sự xem contact/guide/file in và ghi nhận xét thật.

**Các bước riêng nếu có nhu cầu và quyền:** giữ cùng năm/tháng bắt đầu hiệu lực cho mọi lệnh có file bộ lịch (check/build/review/status/verdict/package), kể cả khi bỏ qua giá trị mặc định trong file. Status là tùy chọn chỉ đọc bằng chứng lịch sử, không kiểm freshness hay approval:

```sh
python3 -B pcal.py status sets/dreamship-desk-2027.json --year 2028 --start-month 7 --json
```

Đặt hai biến shell `SHEET_PATH` (đường dẫn phiếu cụ thể từ receipt đã giữ, hoặc file người xem đã điền được chỉ định) và `FULL_DIGEST` (đủ 64 ký tự hex thường từ artifact/review_sheet cùng bàn giao đã lưu; hai digest trong receipt review thành công khớp nhau). Không dùng digest từ latest hay tiền tố. Nếu cần kiểm đúng bản dựng lịch sử đã lưu thay vì con trỏ latest có thể đã đổi, dùng cùng kỳ hiệu lực và digest đầy đủ:

```sh
python3 -B pcal.py status sets/dreamship-desk-2027.json --year 2028 --start-month 7 --digest "$FULL_DIGEST" --json
```

Lệnh chỉ đọc bản được chỉ định, không tìm bản khác hoặc dựng lại nếu thiếu/lỗi. Vẫn so metadata bộ hiện tại và hash phiếu hiện tại ở đường dẫn SET, không phải freshness/approval. Review-check không nhận override năm/tháng, chỉ so phiếu với digest caller và báo cấu trúc/trường chưa điền; không thay người xem hay verdict:

```sh
python3 -B pcal.py review-check "$SHEET_PATH" --digest "$FULL_DIGEST" --json
```

Chỉ sau nhận xét thật của người xem khác và khi được yêu cầu ghi verdict, với `SHEET_PATH` trỏ đúng phiếu đã điền:

```sh
python3 -B pcal.py verdict sets/dreamship-desk-2027.json "$SHEET_PATH" --year 2028 --start-month 7 --json
```

Khi được phép đóng gói thường, dùng lệnh dưới đây; chỉ kết quả của chính lần gọi, không phải approval thực. Hoặc yêu cầu riêng gói nháp ở ví dụ cuối, ghi rõ không bán; không tự chuyển sang draft khi lỗi normal:

```sh
python3 -B pcal.py package sets/dreamship-desk-2027.json --year 2028 --start-month 7 --json
```

```sh
python3 -B pcal.py package sets/dreamship-desk-2027.json --year 2028 --start-month 7 --json --draft
```

Không tự chạy tiếp chỉ vì lệnh trước thành công: việc bỏ build dư **không bỏ lượt dựng/chốt của verdict/package** khi được yêu cầu; giữ người xem khác, chốt quyền/owner và quyết định của chủ dự án. Với bàn giao upload muộn, lưu receipt và manifest byte của package thành công rồi dùng `verify_upload` như phần bên dưới, dừng nếu không khớp, không fallback/repackage. Không upload, đặt in hoặc duyệt tự động.

### Khám phá cấu hình cho agent (JSON, chỉ đọc)

```sh
python3 -B pcal.py catalog --json
```

Lệnh không cần file bộ lịch, không dựng/đóng gói hay gọi nhà in. Đọc đúng một object JSON (một dòng ASCII, schema_version số nguyên `1`, `command: "catalog"`, `scope: "local_config"`):

- `entries` liệt kê các bộ printer/template/size theo thứ tự chuỗi, từ file JSON mẫu trực tiếp trong `data/printers/<printer>/` (không duyệt đệ quy, không liệt kê thư mục chỉ có printer.json). Mỗi cấu hình đi qua cùng chốt chuẩn với bộ lịch.
- Dòng `status: "valid"` có `spec`: printer_name, template_name, product, format và max_bytes hiệu lực, dpi, canvas_px, canvas_mm, trim_in, bleed_in, file_count (số mặt khai trong mẫu), variant_ids, providers (id/name có khai đúng khổ trong dữ liệu cục bộ). ID là tham chiếu trong snapshot, không xác nhận hàng, giá hay khả năng đặt in hiện tại.
- Dòng `status: "blocked"` có `spec: null` và `errors` chứa thông báo gốc của chốt kiểm; nếu không đọc/liệt kê được khổ thì vẫn có một dòng với `size: null`. Không đoán hoặc tự sửa chuẩn. Dòng hợp lệ khác vẫn có mặt trong kết quả. Catalog không tự mở file mẫu/liên kết cấu hình hoặc thư mục không an toàn (symlink, FIFO, file không thường); không bảo đảm trước việc thay đường dẫn đồng thời.
- Exit 0, `status: "ok"`, `ok: true`: có mẫu và mọi dòng đều hợp lệ **theo cấu hình cục bộ**. Exit 1, `status: "error"`, `ok: false`: có dòng bị chặn hoặc không có file mẫu; lỗi toàn catalog nằm trong `errors`, lỗi riêng nằm ở từng dòng. Lỗi ngoài dự kiến: `status: "internal_error"`, exit 1, `entries: null`, thông báo chung stdout và chẩn đoán stderr, không xuất kết quả dở dang. Sai cú pháp vẫn exit 2, usage ở stderr.
- Không kiểm dự án, ảnh, quyền, phiếu duyệt, readiness hay gói. Sau khi chọn mẫu hợp lệ và viết bộ lịch, dùng `check ... --json` riêng; không suy diễn `valid` thành phép bán.

### JSON khởi đầu theo đúng cấu hình đã chọn (chỉ stdout)

```sh
python3 -B pcal.py new my-desk --stdout --printer dreamship --template desk-calendar --size 10x5
python3 -B pcal.py new my-wall --stdout --printer printify --template 1368 --size 11x8.5 --provider 28
```

Chọn bộ `printer/template/size` từ dòng hợp lệ của `catalog --json`; phải khai đủ cả ba với `--stdout`. Lệnh chỉ kiểm đúng cấu hình cục bộ và chuẩn tương ứng bằng resolver hiện có, không duyệt mọi mẫu, không chọn thay provider hoặc hạ xuống mẫu mặc định. Chỉ thêm `--provider` khi đã chọn giá trị khai đúng khổ: bỏ tùy chọn thì **không có trường provider** (kể cả Printify); giá trị rỗng hoặc sai bị từ chối. Đây không phải catalog trực tuyến hay quyết định đặt in.

Exit 0: đúng một object JSON bộ lịch (một dòng ASCII + LF) ở stdout, không phải envelope, không tạo/sửa file; có thể lưu riêng thành file mới để chỉnh rồi `check ... --json`. ID hợp lệ có thể đang tồn tại vì lệnh không ghi; người gọi phải tránh ghi đè khi lưu stdout. Mặc định năm/địa lý/người mua chỉ là mẫu để chỉnh, chưa có quyền ảnh, tác giả, nghiên cứu hay duyệt; placeholder và `research.selection: null` giữ nguyên. Lỗi tuple/provider/ID hoặc đường dẫn cấu hình không an toàn: exit 1, stdout rỗng, lỗi stderr; sai cú pháp exit 2. Giống catalog, kiểm đường dẫn đã chọn trước khi mở (không symlink/FIFO, không bảo đảm thay đổi đồng thời). Không gọi check/dựng/duyệt hay gói ngầm.

`new ID` không có tùy chọn vẫn ghi mẫu cũ vào `sets/ID.json` (Printify 1368/11x8.5/provider99, phải chưa tồn tại). ID của bộ lịch phải là chuỗi khớp toàn bộ dạng `[a-z0-9][a-z0-9-]*`: cho phép bắt đầu bằng số hoặc kết thúc dấu gạch nối, không chấp nhận rỗng, khoảng trắng hoặc ký tự xuống dòng cuối. `new`, loader, stdout starter, status và handoff dùng cùng quy tắc ID bộ lịch; JSON null/boolean/số/list/object không phải ID. Sửa rõ theo nhãn lỗi `id: lowercase letters, digits and '-' only`, không tự trim/ép kiểu/đổi tên artifact hay receipt cũ. Không chấp nhận tùy chọn chọn tuple/provider nếu thiếu `--stdout`, tránh ghi file ngoài ý muốn. Khi đổi mẫu cũ sang Dreamship, cần bỏ trường provider không phù hợp; tùy chọn mới giúp tránh lỗi này.

### Bản dựng đã lưu cho agent (JSON, chỉ đọc)

```sh
python3 -B pcal.py status sets/sample-2027.json --json
```

Có thể dùng `--year` và `--start-month` để chọn thư mục bản dựng theo đúng giá trị hiệu lực. File bộ lịch được chỉ định phải nằm trong repo cục bộ, đường dẫn không có `..`; lệnh không duyệt tìm bộ lịch, không gọi loader kiểm đầy đủ, không mở ảnh nguồn/chuẩn/font, không dựng hoặc ghi file. Mặc định vẫn đọc JSON bộ lịch đã chỉ định, `build/<id>-<year>-<month>/latest`, manifest, các mặt khai trong manifest và hash phiếu `<set>.review.json`. Nếu thêm `--digest FULL_DIGEST`, dùng full SHA-256 đã lưu từ receipt đúng kỳ (64 ký tự hex thường, không tiền tố/trim); không đọc latest hoặc tìm bản khác. Chỉ chọn thư mục 12 ký tự đầu trong đúng khóa kỳ, rồi đối chiếu toàn bộ hash manifest với digest caller trước đọc các mặt/phiếu. Thiếu thư mục, đường dẫn không an toàn, thiếu manifest hoặc hash đầy đủ khác thì lỗi, không fallback. Kiểm đường dẫn trực tiếp và từng thư mục cha dưới gốc repo, từ chối symlink/đường dẫn không thường trước khi mở; không bảo đảm trước thay đổi đường dẫn đồng thời. Schema 1 và trạng thái hiện có giữ nguyên; nếu dữ liệu hoặc phiếu hiện tại đã đổi thì metadata_match/review_hash có thể khác dù artifact cũ vẫn nguyên.

Một object ASCII schema_version 1, `command: "status"`, `scope: "historical_artifact"`:

- `project`: id/year/start_month đã chọn. `artifact.state` là `matches_manifest`, `mismatch`, `invalid`, `missing` hoặc `not_checked`; có đường dẫn tương đối, full digest, số mặt khai và số mặt khớp hash, lỗi khi xác định được. `matches_manifest` chỉ nói tập tên trực tiếp và byte file khớp manifest lưu: không xác thực manifest, không đọc ảnh để kiểm DPI/bố cục hiện tại.
- Manifest lịch sử do build ghi có tên member JSON duy nhất. Status mặc định và `--digest` từ chối member trùng trong bất kỳ object nào của manifest đã parse hợp lệ (kể cả trùng giá trị, tên tương đương sau giải mã escape, object lồng). Exit 1, `artifact.state: "invalid"`, `artifact.errors: ["manifest: duplicate JSON field"]`; không đọc mặt/phiếu, metadata và review_hash vẫn not_checked. Giữ lỗi đọc/cú pháp/root không phải object như trước, không xuất tên/giá trị member trùng. Giữ file nguyên và báo lỗi, không tự sửa, chọn occurrence, dựng lại hay fallback. Chỉ riêng manifest lịch sử; không đổi decoder SET/phiếu, package/handoff hay schema.
- `metadata_match`: matches/mismatch/not_checked. Tính lại SHA-256 đúng công thức build từ danh sách hash mặt **khai trong manifest** và JSON bộ lịch hiệu lực (default/override như khi dựng). Đây không phải hash nguồn: ảnh có thể bị thay ngay cùng đường dẫn dù metadata và file in cũ vẫn khớp.
- `review_hash.state`: matches/mismatch/missing/invalid/not_checked; chỉ so **full hash lưu trong phiếu** với digest lịch sử. Không kiểm người duyệt, câu trả lời, ngày, quyền ảnh hay kết luận. Phiếu thiếu hoặc không khớp là thông tin, không tự duyệt hoặc dựng.
- Exit 0 (`status: "ok"`, `ok: true`) chỉ khi byte/tên khớp manifest, metadata khớp full digest và không có lỗi đọc/cấu trúc hash phiếu (thiếu hoặc khác hash phiếu vẫn phải xem riêng). Exit 1 khi bản dựng thiếu/lỗi, metadata không khớp, hash phiếu sai cấu trúc hoặc đường dẫn không an toàn; xem errors toàn lệnh và riêng artifact/review_hash. Lỗi ngoài dự kiến: internal_error, stdout chung, stderr chẩn đoán, không kết quả dở dang; sai cú pháp exit 2.
- **`input_freshness: "not_checked"`, `approval: "not_checked"`, `package_status: "not_checked"` luôn cố định.** Không coi exit 0 hoặc hash phiếu khớp là đủ bán hay bản dựng hiện tại. Kiểm/dựng/duyệt mới và chốt gói thường vẫn như cũ.

### Kiểm cho agent (JSON, chỉ đọc)

```sh
python3 -B pcal.py check sets/sample-2027.json --json
```

Ngoài `catalog --json` và `status ... --json`, `check` hỗ trợ `--json`. Lệnh kiểm không dựng file, không sửa JSON/phiếu duyệt/gói đã có; `--year`/`--start-month` vẫn là giá trị cho lượt kiểm. Đọc **cả exit code và một object trên stdout** (schema_version là số nguyên `1`):

- `status: "ok"`, `ok: true`, exit 0: kiểm cấu hình và bố cục đạt, **không đồng nghĩa đủ điều kiện bán**. `warnings` và `readiness_gaps` là hai danh sách thông báo gốc, có thể không rỗng; `errors` rỗng.
- `status: "error"`, `ok: false`, exit 1: lỗi kiểm đã biết; `errors` chứa thông báo gốc. `status: "internal_error"`, exit 1: lỗi ngoài dự kiến, stdout chỉ có thông báo chung, xem stderr để chẩn đoán. Khi lỗi, `project`, `spec`, `warnings` và `readiness_gaps` là null (chưa có kết quả hoàn chỉnh, không coi là không có vấn đề).
- `command` luôn là `"check"`. Khi thành công, `project` gồm id, year, start_month, printer, template, size; `spec` gồm format, file_count, canvas_px, dpi.
- `review_checked: false` và `package_status: "not_checked"` luôn cố định: lệnh không kiểm phiếu duyệt hay chốt đóng gói. `next_action` chỉ là gợi ý: `fix_errors` (sửa lỗi), `inspect_error` (xem chẩn đoán), `resolve_readiness` (xử lý các cảnh báo/điểm còn thiếu), hoặc `build_and_review` (chọn hành động dựng/phiếu theo mục đích ở trên, rồi duyệt độc lập khi được phép; không bắt buộc chạy build rồi review). Không tự chạy hành động tiếp theo.
- Lỗi cú pháp gọi lệnh (ví dụ tham số sai kiểu) vẫn dùng argparse, exit 2, usage ở stderr và không có JSON. Lệnh mặc định không đổi, không cần đổi cách đọc của người dùng.

#### Kiểm phạm vi ngày (opt-in, schema 2)

```sh
python3 -B pcal.py check sets/dreamship-desk-2027.json --start-month 7 --json --date-span
```

Khi đổi năm/tháng bắt đầu, ngày một lần có thể không còn ô lịch. Chỉ khi thêm `--date-span` cùng `--json`, kết quả check dùng `schema_version: 2` và thêm `date_span`:

```json
{"first_month":"2027-07","last_month":"2028-06","outside_one_off_events":[{"index":0,"date":"2027-03-20"}]}
```

- Tháng đầu/cuối lấy từ 12 slot tháng hiệu lực (kể cả override); `index` là vị trí từ 0 trong mảng events gốc, giữ cả các mục trùng ngày. Chỉ báo ngày một lần dạng chính xác YYYY-MM-DD nằm ngoài phạm vi; không báo ngày lặp MM-DD, kể cả 02-29 khi không có ô tương ứng trong phạm vi. Danh sách rỗng chỉ nói không có ngày một lần ngoài phạm vi, không xác nhận nội dung đầy đủ.
- Khi check lỗi đã biết hoặc lỗi nội bộ, date_span là null. Vẫn một object ASCII + LF, giữ exit code, warnings, readiness_gaps, errors, next_action, review_checked và package_status như check cũ. Không có `--json` thì `--date-span` là lỗi cú pháp (exit 2); check JSON v1 và check mặc định giữ nguyên.
- Đây là thông tin để agent đối chiếu brief trước khi dựng, không tự dịch chuyển/xóa sự kiện, không sửa locale hoặc bất kỳ điều kiện bán/duyệt nào. Lượt check này vẫn chỉ đọc, kiểm bố cục trong bộ nhớ; không dựng file in.

Kiểm đầu vào JSON: bộ lịch phải là object; `cover`, `theme` (nếu khai) và từng phần tử trong `months`/`events` phải là object, `months` là mảng. Lỗi hình dạng ở các trường này báo `errors` theo đường dẫn trường (ví dụ `months[0]: must be an object`, `events: must be an array`) thay vì traceback nội bộ. Dùng mảng cho `events` (không có sự kiện thì `[]`); giá trị rỗng `{}` và `""` trước đây vẫn được chấp nhận và giữ nguyên để không đổi dữ liệu gắn hash. Đây không phải schema toàn diện cho mọi trường; lỗi ngoài dự kiến thực sự vẫn là `internal_error`.

Chữ in: `cover.title` là chuỗi (vẫn phải có theo chốt bắt buộc cũ); `cover.subtitle`, `back.title`, `back.note` và `months[N].caption` có thể bỏ hoặc dùng chuỗi rỗng, nhưng nếu khai phải là chuỗi, không dùng null/boolean/số/list/object. `back` có thể bỏ (mặc định {}) hoặc khai object. Sau các chốt nạp/ngày/nhãn hiện có, lỗi kiểu chữ in báo nhãn tĩnh như `cover.title: text`, `months[0].caption: text` hoặc `back: must be an object` trước glyph/bố cục/dựng/ghi; giữ nguyên chữ hợp lệ (kể cả Unicode và khoảng trắng), không ép kiểu, trim hay tự thêm nội dung. Không đổi chốt năm in, quyền ảnh, người duyệt hoặc status lịch sử.

Một mục sự kiện phải có ngày hợp lệ và `label` là chuỗi có nội dung, không phải boolean/số/list/object hay chỉ khoảng trắng. Sau các lỗi ngày/cấu trúc hiện có, nhãn sai được báo bằng `events[N].label: non-empty text` (N từ 0); lỗi thiếu/rỗng trước đây vẫn dùng nhãn lỗi ngày và label cũ. Không tự trim/ép kiểu nhãn hợp lệ (kể cả khoảng trắng ngoài, Unicode, trùng lặp, thứ tự); không đổi quy tắc MM-DD/YYYY-MM-DD, Feb 29 hoặc phạm vi ngày. Trước đây nhãn chỉ khoảng trắng có thể đổi màu số ngày mà không vẽ chữ; không có quy ước nhãn như vậy trong tài liệu hiện tại. Nếu đã dùng cách đánh dấu ngày không chữ, xem lại theo brief và sửa rõ, không tự thêm chữ hay đổi artifact/hash đã lưu.

### Kết quả bản dựng cho agent (JSON, có ghi file)

```sh
python3 -B pcal.py build sets/dreamship-desk-2027.json --json
```

Chỉ dùng khi đã được phép dựng. Đây là đúng lệnh build hiện có (ghi/thay thế file như trước, có thể giữ phiếu cùng digest), không phải check hay dry-run. `--year` và `--start-month` vẫn áp dụng. Chỉ riêng opt-in `--json` xuất một object ASCII + LF, `schema_version: 1`, `command: "build"`:

- Exit 0, status ok/ok true: project gồm id/year/start_month/printer/template/size hiệu lực. artifact gồm folder, manifest, files_dir, contact, contact_guides (đường dẫn tương đối gốc repo), digest **đầy đủ** và file_count, lấy từ đúng bản dựng vừa trả về; không đọc lại latest hoặc dựng lần hai. Mở contact/contact_guides rồi các file in để người duyệt khác xem.
- warnings và readiness_gaps lấy nguyên từ manifest (có thể còn thiếu để bán), errors rỗng. `review_checked: false`, `package_status: "not_checked"` luôn cố định, kể cả khi bản dựng giữ phiếu cũ; không bảo đảm độ mới sau lệnh, không xác thực quyền ảnh, phê duyệt hay đủ điều kiện bán. Build không gọi review/verdict/package.
- Exit 1, status error/ok false: lỗi kiểm hoặc dựng đã biết trong errors. internal_error: lỗi ngoài dự kiến, chỉ thông báo chung stdout và chẩn đoán stderr. project, artifact, warnings, readiness_gaps đều null khi lỗi; **không hứa hoàn tác** các file có thể đã ghi trước lỗi. Sai tham số vẫn argparse exit 2, không JSON. Lệnh build không có `--json` giữ nguyên cách in cũ.

### Bàn giao phiếu duyệt mới cho agent (JSON, có ghi file)

```sh
python3 -B pcal.py review sets/dreamship-desk-2027.json --json
```

Chỉ chạy khi được phép tạo **phiếu trống mới**. Đây là đúng hành động review cũ: dựng lại bộ lịch theo giá trị hiệu lực (`--year`/`--start-month` nếu có) rồi ghi `review-blank.json` gắn full digest. Gọi lại review **reset phiếu đã điền** ở bản dựng cùng digest; không gọi chỉ để tìm đường dẫn. Nếu cần giữ phiếu, không yêu cầu reset.

- Opt-in `--json` xuất đúng một object ASCII + LF, `schema_version: 1`, `command: "review"`. Exit 0, status ok/ok true: project và artifact cùng trường như build JSON; `review_sheet.path` là đường dẫn phiếu vừa ghi (tương đối gốc repo), `review_sheet.digest` là full digest bản dựng, `review_sheet.state: "blank"` là phiếu trống chờ người xem khác. Các warning/readiness_gaps nguyên theo manifest.
- `review_checked: false`, `package_status: "not_checked"` luôn cố định. Không tự điền phiếu, đánh giá/đọc kết luận duyệt, lưu verdict hoặc đóng gói; không xác thực quyền hay đủ điều kiện bán. Người xem khác phải mở contact/guide và file in, điền nhận xét thật; quy trình `verdict` và chốt gói giữ nguyên.
- Exit 1: lỗi đã biết trong errors hoặc internal_error với thông báo chung stdout/chẩn đoán stderr, project/artifact/review_sheet/warnings/readiness_gaps null. **Không suy diễn đã hoàn tác**: build có thể đã thành công và ghi file trước lỗi tạo phiếu hoặc xuất kết quả. Sai cú pháp exit 2 không JSON. Review mặc định giữ cách in và ghi file cũ.

### Kiểm phiếu đã có cho agent (JSON, chỉ đọc)

```sh
python3 -B pcal.py review-check PHIEU.json --digest FULL_DIGEST --json
```

Dùng đường dẫn phiếu cụ thể trong repo và **full digest 64 ký tự hex thường từ bàn giao review/build mà người dùng định duyệt**, không đoán từ tiền tố hay gọi lại review để lấy đường dẫn. Lệnh chỉ đọc file phiếu được chỉ định: kiểm đường dẫn và từng thư mục cha cục bộ bằng metadata trước khi mở file thường, từ chối symlink, FIFO, thư mục và thành phần `..`; không bảo đảm an toàn trước thay đổi đường dẫn đồng thời. Không mở bộ lịch, latest, manifest/ảnh, không dựng, reset phiếu, lưu verdict hoặc gói.

- Cần cả `--digest` và `--json`; stdout đúng một object ASCII + LF, `schema_version: 1`, `command: "review-check"`, `scope: "submitted_sheet"`. Exit 0 / status ok / ok true chỉ nói JSON qua **chốt cấu trúc phiếu đã có** và trường hash khớp đủ digest do caller cung cấp. `sheet` là đường dẫn tương đối gốc repo, `expected_digest`, `sheet_digest`, `digest_match: "matches"`; không xác thực digest đó là bản mới hoặc đúng file in.
- `unfilled_fields` liệt kê trường chưa có giá trị đúng kiểu tối thiểu: reviewer/date cần chuỗi không toàn khoảng trắng, sáu câu trả lời đã biết cần `ok` boolean thật (cả false và true là đã điền), note cần chuỗi không toàn khoảng trắng. Phiếu trống hợp lệ về cấu trúc vẫn exit 0 nhưng còn trường chưa điền; danh sách rỗng không nghĩa câu trả lời đạt, có bằng chứng hay người xem khác. Không xuất tên người hay nội dung nhận xét, không đánh giá ngày tương lai/sai dạng, người viết tự duyệt, tính xác thực hoặc chốt bán.
- Hash khác: exit 1, `digest_match: "mismatch"`, hai full digest và danh sách trường vẫn có, errors chỉ rõ khác hash. Lỗi cấu trúc (object phiếu/answers/câu đã biết hoặc ngày có dạng YYYY-MM-DD không tồn tại), digest sai dạng, file thiếu/sai JSON/đường dẫn không an toàn: exit 1, errors cụ thể, sheet/digest/unfilled_fields null, digest_match not_checked. Lỗi ngoài dự kiến: internal_error, thông báo chung stdout và chẩn đoán stderr, không có dữ liệu dở dang. Sai cú pháp exit 2 không JSON.
- `review_checked: false`, `approval: "not_checked"`, `package_status: "not_checked"` luôn cố định. Đây không phải verdict/dry-run verdict, không thay việc người khác thực sự xem file/nguồn, không tự điền hay sửa phiếu, không cho phép duyệt hoặc đóng gói. `status` vẫn kiểm bằng chứng artifact lịch sử riêng; `verdict` rõ ràng vẫn dựng/ghi và áp dụng chốt cũ.

### Kết quả verdict cho agent (JSON, có ghi file)

```sh
python3 -B pcal.py verdict sets/dreamship-desk-2027.json PHIEU.json --json
```

Chỉ chạy khi đã được yêu cầu **ghi verdict thực sự** từ phiếu của người xem khác. Đây là đúng hành động cũ: load bộ lịch có hiệu lực (`--year` / `--start-month` nếu có), dựng lại một lần, lưu phiếu đúng cấu trúc vào file verdict rồi áp dụng các chốt review cũ. Kể cả kết luận âm/hash cũ/người viết tự duyệt, phiếu đúng cấu trúc vẫn có thể được lưu như trước. Không tự điền hoặc sửa phiếu; chỉ kiểm cấu trúc trước thì dùng review-check, không gọi verdict.

- Opt-in `--json` xuất một object ASCII + LF, `schema_version: 1`, `command: "verdict"`. Exit 0 / status ok / ok true và `verdict.state: "accepted"` chỉ nghĩa các chốt kiểm phiếu của verdict hiện có đạt; không xác thực người, nhận xét, quyền ảnh hoặc cho phép bán. Exit 1 / status rejected / ok false với `verdict.state: "rejected"` nghĩa đã có kết quả chốt âm và phiếu vẫn được ghi. Cả hai có `review_checked: true`.
- Kết quả hoàn chỉnh có project/artifact từ đúng build vừa trả về (đường dẫn artifact tương đối gốc repo, full digest, file_count), warnings/readiness_gaps nguyên trong manifest; `verdict.record_path` là path file verdict đúng như thao tác cũ trả về (tương đối hoặc tuyệt đối theo file được chỉ định), `checked_build_digest` là full digest của **bản dựng được kiểm**, không khẳng định hash trong phiếu bị từ chối khớp. Không đọc lại latest hay gọi verdict lần hai.
- `findings` là các chốt âm cố định: ví dụ `review.grid: not passed` không kèm ghi chú, cùng các lỗi hash/người xem/ngày/note còn thiếu đã có; finding chưa nhận diện dùng thông báo chung. Không xuất giá trị reviewer hay nội dung note từ phiếu. `errors: []` khi thao tác đã trả kết quả, kể cả rejected. `approval` và `package_status` luôn not_checked, không chạy package hay tự thay readiness/điều kiện owner/rights.
- Exit 1 / status error: lỗi kỹ thuật đã biết trước đọc phiếu được giữ; lỗi cấu trúc phiếu đã biết (object/date) giữ thông báo cố định, lỗi đọc/JSON hoặc lỗi ghi nhận chưa nhận diện dùng thông báo chung không chứa đường dẫn lỗi/nội dung phiếu. Lỗi ngoài dự kiến `internal_error` có thông báo chung stdout và tên bước lỗi cố định stderr, không có exception/traceback hoặc dữ liệu phiếu. Khi chưa có report hoàn chỉnh, project/artifact/verdict/warnings/readiness_gaps/findings là null, review_checked false; **không suy diễn đã hoàn tác**: build hoặc file verdict có thể đã được ghi trước lỗi. Sai cú pháp exit 2 không JSON. Verdict mặc định giữ nguyên cách in/chốt/ghi file, kể cả ghi chú trong stderr lỗi cũ.

### Một bộ lịch, một verdict hiện tại

`--year` và `--start-month` tách bản dựng theo `build/<id>-<năm>-<tháng>/<digest-prefix>/` và gói theo `out/<id>-<năm>-<tháng>/`, **nhưng không tách verdict**. Cả verdict ghi và package thường đọc cùng một file được đổi đuôi từ đường dẫn SET JSON bằng `path.with_suffix(".review.json")` (ví dụ `sets/ten.review.json`). Nếu gọi cùng SET cho kỳ A rồi kỳ B, chỉ có một verdict hiện tại; phiếu B đúng cấu trúc vẫn được lưu và thay A kể cả khi B bị từ chối. Phiếu sai cấu trúc vẫn bị từ chối trước khi ghi như cũ. Đây là hành vi chốt cố ý, không phải mất file in A.

- Nếu cần hai bộ lịch được duyệt độc lập và giữ các verdict cùng tồn tại, chọn ID khác nhau **và** đường dẫn JSON khác nhau ngay từ đầu (ví dụ ID `ten-2027-01` cho `sets/ten-2027-01.json`, ID `ten-2028-07` cho `sets/ten-2028-07.json`). Chỉ tạo bộ mới khi được phép; không đổi tên bộ đã duyệt, chuyển thư mục ảnh tương đối, chép verdict hay giả lập quyền/nhận xét để sửa tình trạng cũ. Trong từng bộ vẫn giữ cùng năm/tháng hiệu lực khi gọi set-based commands.
- Giữ riêng các phiếu đã hoàn thành thực sự từ người xem khác, receipt, đường dẫn, full digest và kỳ của mỗi lần bàn giao; không gọi review để tìm lại phiếu đã có. Với một SET, thực hiện tuần tự các lượt verdict/package được yêu cầu, không xen một lượt verdict của kỳ khác vào giữa. Nếu record đổi, dừng và báo lý do; không tự ghi lại verdict, phục hồi phiếu cũ vào record, tự duyệt hoặc đổi sang draft.
- Ví dụ A vẫn có file in/manifest nguyên, `status --json` có thể exit 0 với artifact.state `matches_manifest`, metadata_match `matches`, nhưng review_hash.state `mismatch` vì record hiện là B. Ngay cả review_hash khớp (kể cả verdict âm) cũng không phải approval. Normal package A vẫn dựng và áp dụng chốt hiện có, phải từ chối nếu verdict hiện tại không khớp full digest/chưa đạt; lỗi có package null, không suy diễn đã hoàn tác mọi file.
- Gói cũ của A có thể còn nguyên, và `verify_upload` có thể xác nhận danh tính các mặt upload từ receipt/manifest A đã lưu; đó chỉ là kiểm byte/định danh, không xác nhận current approval, freshness hoặc chốt package hiện tại. Khi lượt package mới lỗi, không dùng gói cũ thay kết quả mới và không tự package lại. Giữ riêng người xem thật, quyền ảnh, lựa chọn và quyết định của chủ dự án.

### Kết quả package cho agent (JSON, có ghi file)

```sh
python3 -B pcal.py package sets/dreamship-desk-2027.json --json
python3 -B pcal.py package sets/dreamship-desk-2027.json --draft --json
```

Chỉ chạy khi được phép **đóng gói thực sự**. Vẫn đúng hành động cũ: load bộ lịch hiệu lực, dựng một lần qua package, kiểm các chốt cũ (normal), copy/kiểm file và ghi OPEN rồi công bố gói. `--draft` là yêu cầu riêng, bỏ chốt bán như cũ và ghi rõ không bán; không tự chọn draft để che lỗi normal. Không gọi dịch vụ nhà in, upload, đặt in hoặc duyệt thay chủ dự án.

- `--json` xuất một object ASCII + LF, schema_version 1, command package, mode normal/draft. Chỉ exit 0/status ok/ok true khi lần gọi package **vừa trả kết quả**, có project, package và warnings/readiness_gaps từ manifest thực trả. `package.folder/manifest/upload_dir/contact/contact_guides/open` là path tương đối gốc repo của đúng gói vừa công bố, full digest và file_count từ manifest đó; không tra lại latest, không tự dùng thư mục out cũ cùng tên, không dựng hoặc package lần hai.
- Normal thành công: `review_checked: true` chỉ nghĩa chốt review cục bộ của package đã chạy/đạt, `package_status: "ready_for_owner_approval"`; chưa được owner duyệt, chưa xác thực quyền/ý kiến thật/chất lượng bản in, chưa đăng. Draft thành công: review_checked false, package_status draft_not_for_sale; warnings/readiness_gaps có thể còn thiếu. `approval: "not_checked"` luôn cố định.
- Exit 1 / status error: errors gồm nhãn chốt cục bộ cố định nhận diện được (owner, quyền ảnh, placeholder, review/static rule, ID trang với cảnh báo DPI nguồn, v.v.); bỏ nội dung note/reviewer, giá trị ngày sai và lỗi động không nhận diện dùng nhãn chung. Không chuyển Problem/đường dẫn lỗi thô vào machine streams. Lỗi ngoài dự kiến internal_error có thông báo chung stdout và tên bước cố định stderr, không exception/traceback/nội dung phiếu. Với lỗi, project/package/warnings/readiness_gaps null, review_checked false vì không có report hoàn chỉnh, package_status not_completed. Sai cú pháp exit 2 không JSON.
- **Không suy diễn rollback hoặc gói mới từ file có sẵn.** Cùng id/năm/tháng, một lần đóng gói B thất bại có thể đã dựng B và cập nhật build/latest. Nếu package null, không chuyển giao A hoặc B như gói mới, không tự chạy lại, đổi draft hay tìm gói thay thế. Nếu bước đổi tên cuối lỗi và đích còn trống, package thử phục hồi A một lần. Nếu không thể phục hồi hoặc đích đã có mục khác, giữ bản cũ tại đường dẫn recovery cục bộ trong thư mục riêng `.previous-package-*` cùng cấp, không ghi đè mục khác. Nếu B đã công bố nhưng dọn backup lỗi, giữ B và báo lỗi; backup có thể không còn đầy đủ. Machine vẫn trả null và chẩn đoán tên bước; chế độ human có đường dẫn recovery/cleanup cụ thể khi cần xử lý thủ công. Dừng bàn giao, kiểm tra cục bộ và xin chỉ dẫn trước khi sửa/di chuyển/xóa file; không quét backup tự chọn, tự khôi phục hay suy diễn phê duyệt. Các chốt bán và lỗi human cũ về note giữ nguyên.

#### Bàn giao file upload theo receipt đã lưu (chỉ đọc, không gọi package lại)

Thư mục `out/<id>-<năm>-<tháng>` (và biến thể `-draft`) có thể được thay thế bởi lần package thành công sau. Receipt A vẫn là kết quả thật của lần A, nhưng cùng đường dẫn có thể đã chứa B. Nếu bàn giao chậm, giữ **receipt thành công đã parse và byte nguyên gốc của manifest** ngay sau lần gọi A, trước khi một tác vụ khác ghi vào cùng workspace. Chỉ capture manifest từ đường dẫn của receipt tin cậy của chính lần gọi exit 0, không từ input lạ, không lấy manifest mới để thay bản đã giữ.

Ví dụ cho agent dùng Python từ gốc repo; hai phần là hai thời điểm, không chạy lại package:

```python
import json
from pathlib import Path
from printcal import ROOT, Problem
from printcal.handoff import verify_upload

# Ngay khi lần package --json được phép kết thúc với exit 0:
# saved_stdout là stdout của CHÍNH lần gọi đó.
receipt = json.loads(saved_stdout)
if receipt.get("ok") is not True or receipt.get("status") != "ok":
    raise Problem("No complete package receipt")
captured = (ROOT / receipt["package"]["manifest"]).read_bytes()
# Giữ receipt và captured nguyên vẹn trong ngữ cảnh/ổ lưu tin cậy riêng,
# không ghi đè chúng theo out hoặc build/latest.

# Khi cần bàn giao các file in sau đó, trong cùng workspace không có writer khác:
try:
    faces = verify_upload(receipt, captured, root=ROOT)
except Problem:
    # Dừng bàn giao; báo mismatch, không lấy latest/đường dẫn cũ hay tự package lại.
    raise
# faces là tuple Path tuyệt đối của mặt upload đã kiểm, thứ tự từ điển theo basename.
# Chỉ sử dụng trong cùng workspace không có writer khác; không tự upload/đăng bán.
```

Helper kiểm schema 1 package thành công, khóa id/năm/tháng/mode và đường dẫn chuẩn tương đối, full digest/các trường project/số lượng, byte manifest hiện tại bằng **bản capture đã giữ**, tập tên file upload bằng đúng khai báo và SHA-256 từng file. Tên file chỉ là basename PNG/JPG hợp lệ; thiếu/thừa, hash/manifest sai, symlink hay file không regular đều dừng. Root là workspace tuyệt đối thông thường do caller tin cậy chọn, không phải từ receipt; helper chỉ đi theo đường dẫn cố định, không đọc set/art/review/latest, không dựng, ghi hay tìm gói thay thế. Không có CLI mới.

#### Ghép mặt in theo tên, không theo thứ tự hoặc tên tháng

`verify_upload` trả tập mặt đã kiểm theo **thứ tự từ điển của basename**, không phải thứ tự mặt in của template hay tháng hiển thị. Theo quy ước OPEN cục bộ, ghép đúng basename với tên mặt in; **không ghép theo chỉ số** (ví dụ zip tuple với danh sách slot) hoặc suy diễn tháng từ tên file.

Nếu cần trình bày theo thứ tự xem của template cục bộ, giữ `captured_spec` (format và mảng pages[].position) của **đúng cấu hình đã dùng lúc dựng**, từ nguồn tin cậy trong cùng workspace; helper/receipt không xác thực thứ tự spec đó. Không lấy spec mới thay bản đã giữ. Dùng phép ghép tên này; thiếu, thừa, trùng hoặc không rõ spec gốc thì dừng việc suy ra thứ tự, không đoán:

```python
by_name = {path.name: path for path in faces}
expected_names = [entry["position"] + "." + captured_spec["format"]
                  for entry in captured_spec["pages"]]
if (len(by_name) != len(faces) or len(expected_names) != len(set(expected_names))
        or set(expected_names) != set(by_name)):
    raise Problem("Captured template and verified face names differ")
ordered_for_local_preview = tuple(by_name[name] for name in expected_names)
```

`ordered_for_local_preview` chỉ là danh sách trình bày theo mảng template đã giữ, không xác nhận mapping nhà in trực tiếp, không mở hay kiểm ảnh contact. Kết quả này không đổi tuple `faces` hoặc hash đã kiểm. Hai ví dụ từ cấu hình/source cục bộ (không phải ảnh render hay gói in mới):

- **Dreamship desk 10×5:** cấu hình bắt đầu cover_10, pg1_10, pg2_10; basename từ điển bắt đầu back_10.png, cover_10.png, pg10_10.png. Ghép theo chỉ số lệch **14/14**; 14 file mặt in, 14 ô contact.
- **Printify 1368 11×8.5:** cấu hình bắt đầu front_cover, january, january_grid; basename từ điển bắt đầu april.png, april_grid.png, august.png. Ghép theo chỉ số lệch **26/26**. Có **26 file** mặt in nhưng 14 ô contact vì 12 cặp art/grid theo slot và 2 bìa đơn; đếm ô xem thử không phải đếm file in.

Tên slot là định danh vị trí, không nhất thiết là tháng hiển thị. Theo quy tắc slot cục bộ, kỳ bắt đầu tháng 7/2028 có `january + january_grid` tương ứng **2028-07**, `july + july_grid` tương ứng **2029-01**, `december + december_grid` tương ứng **2029-06** (Dreamship lần lượt pg1_10, pg7_10, pg12_10). Trong manifest.pages của bản dựng, đọc year/month của mặt grid hoặc mặt month kết hợp; mặt art riêng không có year/month, đối chiếu slot trong captured_spec với grid đồng hành. Không lấy thứ tự từ key của các object manifest.pages/manifest.files, và không suy ra ngày thật từ label contact. Dùng số file/hash khai trong manifest, nhóm từ template và metadata tháng đúng bản dựng; nếu giao chính ảnh contact/OPEN/ZIP, vẫn cần checksum riêng. Đây là minh họa source và fixture, không suy diễn approval, render vật lý hay mapping nhà in hiện hành.

Đây là kiểm định danh mặt in, không phải kiểm độ mới nguồn, tính xác thực receipt/manifest, quyền ảnh, phê duyệt, điều kiện bán hay bảo đảm khi nhiều writer cùng thay file (không chống race/TOCTOU). Digest build bao gồm dữ liệu bộ lịch và hash các mặt in, **không** là checksum cả gói, preview, OPEN hoặc ZIP. Nếu cần giao preview/OPEN/ZIP, capture và kiểm checksum riêng của chính file đó. Draft vẫn không bán; normal vẫn cần owner quyết định.

Hướng dẫn tác vụ cho agent: [AGENTS.md](AGENTS.md).

Sau `review`, điền trực tiếp phiếu `review-blank.json` tại đường dẫn được in rồi dùng chính đường dẫn đó cho `verdict`. Khi dựng lại đúng hash đầy đủ, script giữ nguyên file phiếu đã điền; bản dựng hash khác không nhận phiếu cũ. Gọi lại `review` là yêu cầu tạo phiếu trống mới, vì vậy giữ một bản sao nếu muốn làm lại phiếu mà không mất bản đã điền.

Khi công bố `build` cùng digest, chuẩn bị/kiểm mặt in, preview, manifest và giữ phiếu hiện có theo chốt full digest trước; đặt mode stage rồi chuyển bản cũ sang backup riêng cùng cấp `.previous-build-*`. Nếu rename stage lỗi I/O đồng bộ và quan sát đích trống, thử phục hồi đúng một lần, báo lại lỗi ban đầu. Nếu không thể kiểm/phục hồi hoặc đích có mục khác, giữ recovery path cục bộ, không ghi đè. Nếu bản mới đã công bố nhưng dọn backup lỗi, giữ bản mới và báo lỗi; backup có thể thiếu. `latest` chỉ được ghi sau khi công bố/dọn backup thành công, không hứa ghi atomic hay rollback nếu ghi latest lỗi. Build/review/verdict/package lỗi vẫn có thể trả null và giữ side effect trước đó, không tự retry, tìm backup, khôi phục, thay phiếu hoặc dùng artifact cũ thay kết quả mới. Human/chẩn đoán build/review có đường dẫn recovery khi cần; verdict/package JSON giữ phase-only/null để không lộ note. Dừng và xin chỉ dẫn trước khi xử lý file thủ công; không crash/concurrency/TOCTOU/no-replace hay xác nhận duyệt.

`verdict` từ chối phiếu JSON sai cấu trúc (phiếu, `answers` hoặc câu trả lời đã biết không phải object) và ngày có dạng YYYY-MM-DD nhưng không tồn tại trong lịch, trước khi ghi đè `<set>.review.json`. Phiếu đúng cấu trúc nhưng không đạt (ví dụ kết luận không đạt, thiếu trả lời, ngày trống/sai dạng/tương lai, hash cũ, người viết tự duyệt) vẫn được lưu như trước. Định dạng đúng không xác thực người hay nội dung duyệt.

## Pha trăng (tùy chọn, mặc định tắt)

Thêm `"moon_phases": true` vào file bộ lịch để vẽ bốn pha chính ở góc trên phải ô ngày: đĩa đặc = trăng mới, đĩa rỗng = trăng tròn, nửa trái tối = thượng huyền, nửa phải tối = hạ huyền (nhìn từ bắc bán cầu). `"moon_timezone"` là tên múi giờ IANA, mặc định `America/New_York`.

Giờ lấy từ [API của USNO](https://aa.usno.navy.mil/data/api) (UT1), đổi sang múi giờ trên rồi mới xếp ô, nên ngày có thể khác ngày UT. Dữ liệu nằm sẵn trong `data/moon/<năm>.json` (đang có 2026-2030), build không cần mạng. Thiếu năm nào thì `check` báo lỗi kèm URL để tải. Lịch bắt đầu từ tháng 1 cần cả năm liền trước và liền sau, vì ngày đầu và cuối năm có thể lệch qua ranh giới năm.

Kết quả:

- `build/<id>-<năm>-<tháng>/<hash>/`: `files/`, `preview/contact.png` (như khi treo), `preview/contact-guides.png` (đen: đường cắt, xanh: vùng an toàn, đỏ: lỗ treo và ô nhãn), `manifest.json`. File `latest` cạnh đó ghi hash mới nhất.
- `out/<id>-<năm>-<tháng>[-draft]/`: `upload/` (tên file trùng tên mặt in), `OPEN.txt`.

`package` chuẩn bị toàn bộ gói mới trong thư mục tạm cùng nơi, kiểm lại file upload và ghi xong `OPEN.txt` rồi mới công bố. Lỗi khi chuẩn bị (sao chép, kiểm file, ghi hướng dẫn) không xóa gói trước đó. Gói cũ là thư mục thật được chuyển vào backup riêng cùng cấp trước khi đổi tên stage. Khi lỗi I/O đồng bộ trước khi stage chuyển thành đích, nếu quan sát đích trống (kể cả kiểm link treo), thử trả nguyên thư mục cũ về đúng tên và báo lỗi ban đầu; không coi đó là giao dịch crash-safe hay bảo đảm không ghi đè khi có writer đồng thời. Trường hợp không thể xác nhận/khôi phục thì giữ recovery path để người vận hành xử lý; trường hợp đã công bố B mà dọn backup lỗi thì không rollback từ backup có thể đã bị xóa một phần. Build cũng dùng cùng helper riêng với backup `.previous-build-*` và chốt phiếu/manifest cũ, sau khi chuẩn bị mode; `latest` vẫn được ghi riêng sau công bố (không bảo đảm atomic hay rollback pointer).

## Script kiểm gì

| Kiểm | Cách |
|---|---|
| Ngày, thứ, ngày lễ | Từng ô đã vẽ được so với một cách tính thứ hai (Zeller, so khớp luật lễ) |
| Đủ file, đúng pixel, RGB không trong suốt, DPI cả hai trục, dưới 100 MB | Đọc lại file PNG/JPEG thật |
| Phủ kín tràn lề | Lớp nền phải đặc 100%; ảnh có phần trong suốt bị từ chối |
| Chữ trong vùng an toàn, chừa lỗ treo, gáy, ô nhãn bìa sau | So điểm ảnh của lớp chữ với mặt nạ vùng cho phép |
| Chữ không vừa ô, ký tự font không vẽ được, chữ dưới 6 pt | Báo lỗi, không cắt bớt |

DPI của **file in đã dựng** phải đúng trên cả trục ngang (X) và dọc (Y), theo quy tắc làm tròn hiện có. PNG cần mật độ tuyệt đối (pHYs); JPEG do script dựng cần JFIF có đơn vị inch hoặc cm, không chỉ EXIF. Chốt này không áp dụng cho siêu dữ liệu của ảnh nghệ thuật đầu vào.

Script không kiểm nội dung ảnh: phần quan trọng nằm dưới gáy hay lỗ treo, bản quyền, gu. Đó là việc của người xem.

Ảnh từ file có thể bỏ khóa `focus` để dùng crop ở giữa (mặc định renderer). Nếu khai, dùng đúng mảng hai số thật từ 0 đến 1, theo thứ tự ngang/dọc, ví dụ `"focus": [0.25, 0.75]`. Không dùng `null`, boolean, chuỗi, object, số không hữu hạn hoặc ngoài khoảng; lỗi tĩnh `cover.art.focus: two numbers 0..1` hoặc `months[N].art.focus: two numbers 0..1` (N là chỉ số từ 0) dừng ở loader trước mở ảnh/dựng. Giá trị hợp lệ và khóa bị bỏ giữ nguyên byte dữ liệu hiệu lực/hash, không tự ép kiểu/thêm mặc định. Quy tắc này chỉ cho ảnh file có cấu trúc hợp lệ; placeholder và chốt quyền ảnh không đổi.

Trong object ảnh đúng dạng (chỉ một trong hai selector), `file` phải là chuỗi đường dẫn, không null/boolean/số/list/object; lỗi tĩnh `cover.art.file: path text` hoặc `months[N].art.file: path text` trước khi kiểm đường dẫn/mở ảnh. Vẫn kiểm focus độc lập nếu khai. Chuỗi đường dẫn hợp lệ/không tìm thấy giữ cách xử lý cũ, không trim/ép kiểu hay đổi quy tắc đường dẫn. `placeholder` phải là chuỗi tên trong danh sách cục bộ (hiện hills); cả giá trị list/object sai dùng lỗi lựa chọn đã có. Không tự xác nhận quyền ảnh hoặc biến placeholder thành ảnh bán được.

`package` (không `--draft`) còn đòi: bằng chứng người mua, chủ dự án đã chọn, không còn ảnh giữ chỗ, mỗi ảnh có `rights`, ảnh đủ 250 dpi, năm in trên bìa khớp năm của lưới, và phiếu duyệt đạt cho đúng bản dựng. Phiếu hết hiệu lực khi đổi bất cứ thứ gì trong file bộ lịch (kể cả `research`, `rights`, `written_by`) hoặc trong file in.

Khi `research` là object và khai `evidence`, dùng mảng các object (ví dụ [] nếu chưa có bằng chứng; bỏ khóa cũng được). Sau các chốt nạp hiện có, lỗi kiểu mảng báo `research.evidence: must be an array`, phần tử không phải object báo tất cả chỉ số `research.evidence[N]: must be an object` (N từ 0), trước check/layout/dựng/ghi. Chuỗi/object rỗng legacy vẫn giữ nguyên byte/dữ liệu hiệu lực; không đổi kiểu research khác, trường thiếu, thứ tự hay nội dung row. Row object chưa đủ nguồn/ngày/nhận xét/hạn chế vẫn báo readiness gaps như trước; không tự thêm bằng chứng/chọn owner/duyệt, không sửa hoặc xác thực nội dung.

Kiểm năm chỉ đọc số 4 chữ số (và dạng `2027-28`) trong chữ bìa trước, bìa sau và chú thích; không đọc `'27`, chữ trong ảnh hay nhãn `events`.

### Giới hạn: các chốt này dựa trên tự khai

Script không xác thực được người hay sự thật. Nghiên cứu, `selection.by: "owner"`, `rights`, `written_by` và phiếu duyệt đều là chữ ai cũng viết được: nguồn không được mở để kiểm, người viết có thể tự điền phiếu dưới tên khác, ảnh giữ chỗ lưu lại thành PNG thường thì không bị nhận ra. Dòng "Ready for the owner's approval" trong `OPEN.txt` chỉ có nghĩa là các trường đã đủ, **không phải bằng chứng**. chủ dự án tự mở trang nguồn, xem ảnh và biết ai đã duyệt trước khi đăng.

## Thêm khổ, nhà in, mẫu

Dữ liệu chia theo nhà in trong `data/printers/<nhà in>/`:

- `printer.json`: `name`, `format` (`png` hoặc `jpg`), `max_bytes` (một khổ có thể ghi đè hai giá trị này).
- `<mẫu>.json`: `name`, `product` (dòng ghi trong `OPEN.txt`), `sizes`. Thiếu trường hay sai kiểu thì `check` báo kèm tên file. Mỗi khổ có pixel, DPI, bleed, `variant_ids`, `geometries` và `pages`. Thứ tự `pages` là thứ tự file; `position` là tên file (trùng tên vùng in); số file là số trang. Mỗi trang khai `role` (`cover`, `art`, `grid`, `month` = hình và lưới cùng một mặt: hình trên lưới dưới, hoặc `"layout": "side"` là hình trái lưới phải; `split` là phần dành cho hình, `back`), `month` 0..11 và `geometry` (vùng an toàn và vùng cấm, theo toạ độ `view_box`).
- Khổ có `unverified` (danh sách thông số còn thiếu) thì `check`/`build` từ chối. Không đoán số để bỏ nó đi.

Chuẩn của từng mẫu nhà in được ghim riêng ở `data/standards/<nhà in>/<mẫu>.json`: `source` (đo ở đâu, ngày nào), và với mỗi khổ là pixel, DPI, trim, bleed, từng loại mặt (`safe`, `keepout` tính bằng pixel) cùng danh sách `pages` `[key, role, month, mặt]` theo đúng thứ tự. Config lệch chuẩn (số mặt, key, thứ tự, tháng, canvas, DPI, `view_box`, vùng an toàn, vùng cấm, lệch quá 1 px) hoặc không có chuẩn thì `check` và `build` đều từ chối. Sửa chuẩn chỉ khi đo lại từ nguồn của nhà in, không chép ngược từ config. `check` cũng dựng thử mọi mặt trong bộ nhớ để bắt lỗi bố cục.

File bộ lịch chọn bằng `"printer"`, `"template"`, `"size"`. Thiếu `printer` là `printify`. `"provider"` là xưởng in bên trong Printify, chỉ dùng cho mẫu có khai `providers`.

Giá trị `size` phải là chuỗi key chính xác của template cục bộ đã chọn từ `catalog --json`, ví dụ `"10x5"`, không phải `[10, 5]`, object kích thước, số, boolean hay null. Sau các chốt cấu hình printer/template, sai kiểu báo lỗi tĩnh `size: use an exact text key from the local catalog` trước chọn spec/kiểm provider/bố cục/ghi file. Sửa rõ key theo catalog, không tự trim/ép kiểu hay suy diễn kích thước. Các key chuỗi không tồn tại (kể cả khoảng trắng/sai hoa thường), thiếu trường, lỗi cấu hình cũ và giá trị hợp lệ giữ cách xử lý hiện có.

Thêm khổ, mẫu hay nhà in chỉ cần dữ liệu (config và chuẩn), trừ khi bố cục mới thì phải thêm `role` hoặc `layout` trong `printcal/render.py`. Với Printify, nguồn SVG vùng an toàn: `https://printify.com/designer-api/api/v2/blueprints/<mẫu>/<nhà in>`, ảnh ở `https://images.printify.com/<svg id>`. Danh sách ngày lễ: `data/holidays/<tên>.json`.

Với SET mới, chọn rõ `"holidays": ["us"]` (ID file dữ liệu cục bộ) hoặc `"holidays": []` nếu không cần ngày lễ; bỏ khóa **vẫn mặc định ["us"]**. Không suy diễn địa phương của người dùng. Nhãn tĩnh `holidays: use a list of local holiday IDs, or [] for no holidays` từ chối null/boolean/số ngay tại chốt nạp ngày lễ, sau các chốt cấu hình/provider hiện có. Không tự chuyển giá trị thành [] hay mặc định; giữ nguyên xử lý iterable cũ (chuỗi/object/mảng, gồm chuỗi/object rỗng và ID lặp), lỗi ID không có, dữ liệu/hash/nhãn/sự kiện và chốt duyệt. Khuyến nghị dùng mảng ID rõ ràng cho nội dung mới, không sửa bộ cũ ngầm.

## Vì sao không dùng GPU

Đo ngày 2026-12-30 khi đóng gói nháp hai bộ có sẵn (52 file, khoảng 33 giây): nén PNG khoảng 23 giây, giải mã ảnh khoảng 4 giây, co giãn LANCZOS khoảng 4 giây. Nén PNG và giải mã chạy trên CPU trong Pillow. Co giãn có thể viết lại bằng MLX, nhưng phép tính số thực trên GPU không cho ra đúng từng byte như Pillow, sẽ đổi hash bản dựng và làm mất phiếu duyệt, mà chỉ rút được khoảng một phần mười thời gian.

## Hình học 1368, 11x8.5 (đọc từ SVG ngày 2026-12-25)

File 11.25x8.75 in, tràn lề 0.125 in. Toạ độ viewBox 810x630 (72 đơn vị mỗi inch).

| Trang | Vùng an toàn (x0, y0, x1, y1) | Lỗ treo (tâm, bán kính chừa) |
|---|---|---|
| Bìa trước, lưới | 14.7, 34.5, 795.3, 615.3 (gáy ở trên) | 405, 604; 11.3 (dưới) |
| Ảnh tháng | 14.7, 14.7, 795.3, 595.5 (gáy ở dưới) | 405, 26; 11.3 (trên) |
| Bìa sau | như lưới, trừ thêm ô nhãn từ (728.4, 548.8) tới góc dưới phải | 405, 604; 11.3 |

## Giả định còn mở

- Chưa in thử cuốn nào; hình học lấy từ lớp phủ của trình thiết kế.
- Tên mặt `january`..`december` được hiểu là thứ tự tờ: khi bắt đầu từ tháng khác, `january` chứa tháng đầu tiên của lịch. Printify không ghi điều này.
- Fujifilm (440) có thêm vùng `all` không cho upload; coi là ảnh tổng quan.
- API đọc hình học là API nội bộ của web, có thể đổi.
- Khổ 14x11.5 và mẫu 1170 chưa có dữ liệu.
