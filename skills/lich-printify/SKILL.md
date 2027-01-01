---
name: lich-printify
description: Quy trình làm một bộ lịch in cho Printify hoặc Dreamship, từ chọn ý tưởng đến gói file chờ duyệt. Dùng khi được bảo làm bộ lịch mới, thêm khổ/mẫu lịch, sửa, duyệt hoặc đóng gói.
---

# Quy trình làm lịch in (Printify, Dreamship)

Khổ, số file, giá, nhà in: đọc `printify-catalog.md` cạnh file này; Dreamship: `docs/dreamship.md`. Dữ liệu mẫu ở `data/printers/<nhà in>/`.

## Nơi làm
- Lệnh chạy chính xác nằm trong README và skill viết JSON của repo.
- Một agent điều phối; agent viết; agent khác duyệt.

## Các bước
1. **Ý tưởng.** Worker nghiên cứu người mua, đưa 3 ý tưởng kèm nguồn vào `docs/ideas.md`. Bằng chứng yếu thì nói là yếu, không bịa. Chủ dự án chọn một.
2. **Chọn mẫu.** Treo tường: 1368. Để bàn: 1170. Mẫu mới: khổ, nhà in, tên mặt in, vùng an toàn là dữ liệu, không sửa code; đo vùng an toàn, lỗ treo, gáy từ SVG của designer API, không đo được thì ghi là giả định.
3. **JSON.** Một file cho mỗi bộ: `sets/<ten>.json`. Năm và tháng bắt đầu là tham số. Pha trăng là tùy chọn, mặc định cho bộ giáo viên là tắt.
4. **Ảnh.** Dùng `image-use` hoặc tự vẽ. Không dùng tác phẩm có bản quyền của người khác. Trước khi có ý tưởng được chọn thì dùng ảnh giữ chỗ.
5. **Chọn theo mục đích.** Xem ba nhánh [skill calendar-set](../calendar-set/SKILL.md#thứ-tự) và ví dụ README. Check chỉ đọc (vẫn vẽ/kiểm bố cục trong bộ nhớ, có tùy chọn date-span khi cần); nếu được phép chỉ dựng artifact thì build; nếu được yêu cầu rõ cả artifact và phiếu trống mới cho người xem khác thì review --json một lần đã dựng và ghi phiếu, không cần build riêng chỉ để lấy artifact. Vẫn check hoặc build độc lập nếu có mục đích riêng. Giữ cùng năm/tháng bắt đầu hiệu lực cho check/build/review/status/verdict/package, không tự quay về mặc định. Script vẫn tính ngày, thứ, lễ và kiểm các chốt tương ứng; không coi exit 0 là duyệt.
6. **Xem thử.** Tự nhìn contact sheet (lỗi hình, chữ hoặc người lọt vào ảnh, phong cách lệch), gửi chủ dự án kèm ảnh.
7. **Duyệt độc lập.** Người xem phải là người không viết; thực sự xem file rồi ghi nhận xét vào phiếu dành cho họ. Nếu bước 5 đã tạo phiếu thì dùng đúng receipt/đường dẫn và full digest đó; nếu đã có phiếu điền thì không gọi review để tìm đường dẫn (có thể reset cùng digest). Chỉ tạo phiếu trống mới khi được phép rõ. Review-check chỉ đọc cấu trúc và khớp digest caller, không thay việc xem, không ghi verdict. Spec nêu:
   - ngày, thứ, lễ Mỹ và mốc riêng của chủ đề, đối chiếu nguồn độc lập với code;
   - đủ file, đúng pixel, bleed, vùng an toàn;
   - các chốt chặn `package` có vượt qua được không;
   - nhìn ảnh xuất ra; ghi lỗi nào chặn bán, kèm cách tái hiện.
   Lỗi nặng: gửi lại worker viết, rồi duyệt lại.
   **Nhiều kỳ độc lập:** mỗi đường dẫn SET JSON có một verdict hiện tại; year/start-month chỉ tách build/out. Verdict B đúng cấu trúc dù bị từ chối vẫn thay A nếu dùng chung SET. Chọn ID khác nhau và đường dẫn JSON khác nhau ngay từ đầu nếu muốn giữ từng verdict; giữ phiếu hoàn thành thật, receipt, full digest và kỳ riêng, không đổi tên bộ cũ/chuyển ảnh. Với một SET, làm verdict/package tuần tự khi được yêu cầu. Status A có thể vẫn OK nhưng review_hash mismatch; normal A vẫn bị chặn. Nếu record đổi hoặc package lỗi, dừng báo lý do, không tự ghi lại verdict, phục hồi hay tự duyệt; không dùng gói cũ thay kết quả mới. Receipt và kiểm byte không phải approval.
8. **Chủ dự án duyệt** bản xem thử.
9. **Ghi nhận và đóng gói.** Chỉ khi được yêu cầu ghi verdict từ phiếu thật của người xem khác, dùng verdict đúng cùng năm/tháng đã chọn; kết quả đạt chốt cục bộ chưa phải quyết định của chủ dự án. Khi được phép package không `--draft`, giữ các chốt readiness/phiếu/quyền/owner và lượt dựng hiện có; gói nháp chỉ theo yêu cầu riêng. Bị từ chối thì báo lý do, không sửa code/dữ liệu để lách, không dùng out cũ hay tự gọi lại. Gói ở `out/<ten>-<nam>-<thang>/` (`upload/`, `preview/`, `manifest.json`, `OPEN.txt`), lấy receipt thực trả từ lần thành công.
10. **Kiểm gói** rồi báo chủ dự án: đếm file và đo pixel trong `upload/`, đường dẫn, điểm chưa chắc. Nếu bàn giao muộn, lưu receipt thành công và manifest byte ngay từ lần gọi, dùng `verify_upload` như README để kiểm đúng mặt in đã khai; không fallback, tự package lại hoặc suy diễn approval/freshness.

   **Đối chiếu mặt in:** match theo basename, tuple verify_upload thứ tự từ điển, không ghép theo chỉ số hoặc tên tháng. Giữ mảng pages[].position/format của template cục bộ đúng bản dựng để lập thứ tự xem; object manifest không phải thứ tự. Printify 1368 có 26 file nhưng 14 ô contact; cặp art/grid theo slot, year/month ở grid hoặc mặt month kết hợp, art riêng nối với grid cùng slot. Không suy diễn ngày từ label, không xác nhận mapping nhà in, không coi contact hay receipt là approval.

## Không làm khi chủ dự án chưa duyệt
Đăng Printify/Dreamship/Etsy, đặt in, tạo tài khoản hay token, chi tiền, push.

## Lỗi đã gặp, duyệt phải thử lại
- Phiếu duyệt cũ dùng lại được sau khi sửa bộ lịch.
- `--year 2028` mà bìa vẫn in 2027.
- Ảnh xám 16-bit ra trắng.
- Lịch giáo viên thiếu Teacher Appreciation Week/Day.
- Ảnh sinh ra bị thiếu chi tiết (găng tay thiếu ngón cái).

## Còn mở (25/12/2026)
- Chưa in thử mẫu nào; thứ tự mặt in của lịch bắt đầu từ tháng 7 chưa được xác nhận.
- Ảnh nguồn khoảng 1428 px, chi tiết thật chỉ khoảng 127 dpi ở khổ 11x8.5.
- `OPEN.txt` vẫn ghi đầu trang "not approved, not published".
- Bật pha trăng thì chưa có chú giải ký hiệu.
- `--draft` cho ra giống file bán; variant ghi thừa cho Harrier 94; sự kiện ngoài 12 tháng bị bỏ im lặng; lưới nhỏ bìa sau chưa được kiểm.
- Thuật toán âm lịch Hồ Ngọc Đức: trang gốc trả 404, giấy phép chưa xác minh.
