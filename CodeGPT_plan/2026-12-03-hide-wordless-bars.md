# Ẩn ô lời trống và thu gọn toolbar sheet

Yêu cầu: bộ lọc dựa vào lời, không dựa vào hợp âm; bỏ Bố cục ô nhịp/Auto
trên toolbar. Auto trước đây là span trạng thái, không phải button.

Entry index.html: phân biệt ô không lời (để ẩn) với ô tacet (để vẽ rest).
Giữ ô có từ chờ cao độ, cả khoảng ngân của nốt liên kết lời. Nốt không lời
hoặc hợp âm riêng không ngăn ẩn ô. Marker trong ô ẩn không được dồn lên ô
kế tiếp. Timeline/sample/bar numbers/lyrics/chords không bị ghi thay đổi.

Giữ cách chỉnh bố cục trong Inspector; không chuyển cụm này lên toolbar.
Ẩn nhãn Auto ở Inspector vì chỉ là thông tin phụ. Filter là lựa chọn hiển thị
lưu localStorage, bật/tắt đảo ngược và cùng kết quả ở preview/print.

Kiểm: npm ci,35JS test,lint; mở CMTT và Tiến Lên Nào, bật/tắt/reload,
so sánh nguyên project, kiểm từ pending/nốt,4PC ratios và PDF từng trang.
Không rerun audio, không sửa revision, không commit/push.
Framework SHA256 8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.

Trạng thái: triển khai xong, đang kiểm browser/PDF.

## Kết quả

Đã kiểm CMTT v13:80/98ô hiện,363noteIDs giữ đủ; Tiến v83:156/187ô,
447noteIDs giữ đủ. Chords của ô bịẩn không bịdồn lên đầu ôhiện tiếp theo.
Bật/tắt vàreloadpass; JSONproject trước/sau nguyênvẹn,0writes/0pageerrors.
Toolbar chỉ còn View/Edit/Ẩn ô lời trống.4PC ratiospass.
SVGpreview/print và typography trùng; PDF4+5trang đượcrender vàxem.
Evidence ../docs/plan/architect/evidence/hide-wordless-bars-2026-12-03/hidden-bars-verification.json.
35JS/npmci/lintpass; existing dependency advisory unchanged.
