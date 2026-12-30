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
5. **check, build.** Script tự tính ngày, thứ, lễ và kiểm đủ file, đúng pixel, phủ bleed, chữ trong vùng an toàn, chừa lỗ treo và gáy.
6. **Xem thử.** Tự nhìn contact sheet (lỗi hình, chữ hoặc người lọt vào ảnh, phong cách lệch), gửi chủ dự án kèm ảnh.
7. **Duyệt độc lập.** Người không viết, chỉ đọc. Spec nêu:
   - ngày, thứ, lễ Mỹ và mốc riêng của chủ đề, đối chiếu nguồn độc lập với code;
   - đủ file, đúng pixel, bleed, vùng an toàn;
   - các chốt chặn `package` có vượt qua được không;
   - nhìn ảnh xuất ra; ghi lỗi nào chặn bán, kèm cách tái hiện.
   Lỗi nặng: gửi lại worker viết, rồi duyệt lại.
8. **Chủ dự án duyệt** bản xem thử.
9. **Đóng gói.** `package` không `--draft`, phiếu `sets/<ten>.review.json` do người duyệt commit. Bị từ chối thì báo lý do, không sửa code hay dữ liệu để lách. Gói ở `out/<ten>-<nam>-<thang>/` (`upload/`, `preview/`, `manifest.json`, `OPEN.txt`).
10. **Kiểm gói** rồi báo chủ dự án: đếm file và đo pixel trong `upload/`, đường dẫn, điểm chưa chắc.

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
