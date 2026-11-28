# ScoreLocal — ảnh tham chiếu và vòng hợp âm

Ngày: 28-11-2026. Nguồn: plan Nemotron do người dùng dán trong chat, ảnh `../ref_img/changeLayout.png`, và xác nhận tiếp theo của người dùng. File gốc chưa tồn tại khi bắt đầu; bản này ghi lại yêu cầu đã đối chiếu và kế hoạch thực thi.

## Yêu cầu gốc được giữ

- Layout theo ảnh AudioLytic: sidebar/header Denoise hiện có; một toolbar gọn; Bars → piano roll Notes + Words lớn → Chords → waveform cyan. Không khôi phục footer Play/volume đã được yêu cầu bỏ. Space phát/dừng tại con trỏ, Ctrl+wheel zoom ngang, tag bar vẫn hoạt động.
- Font 10 px hoặc nhỏ hơn nâng lên 12 px. Kiểm tra chữ thực tế trên trình duyệt; nâng cả 11 px để giao diện đạt tối thiểu 12 px. Không đổi kích thước hình học thành font size bằng tìm-thay toàn cục.
- Nút [+] ở nhãn Chords: chọn số lượng hợp âm, nhập các ký hiệu, tự điền toàn bài. Mỗi ô dài một bar về số phách, có kéo, sửa, xóa.
- Menu chuột phải chính xác sáu thao tác: Add chord on left / Add chord on right / Add blank on left / Add blank on right / Edit chords / Delete.
- Thực thi → chụp screenshot → so với ảnh ref, kiểm desktop và mobile; lưu/reload và undo phải giữ dữ liệu.

## Điểm đã hiệu chỉnh theo người dùng

Plan Nemotron mô tả N ô mỗi bar; người dùng đã xác nhận **N là số hợp âm trong vòng lặp**, không phải N hợp âm/bar. Không tự bắt đầu ở bar đầu tiên: người dùng đặt con trỏ tại nơi bắt đầu vào hợp âm (ví dụ sau vài câu hát Bông Hoa Mới). Từ đó lặp vòng, mỗi ô kéo dài số phách của một bar; bar cuối cắt tại hết audio. Không tự chèn intro/interlude/outro; người dùng thêm blank.

Không triển khai lịch scaffold NextJS/Storybook/Vercel/Railway 8 tuần trong plan: ứng dụng đã có FastAPI/SQLite và Denoise React hoạt động. Không coi các tên nút đọc nhầm từ ảnh là chức năng mới (Tuning/pv/s/Bar); giữ chức năng thật của toolbar và nhãn đúng.

## Hợp đồng triển khai

Owner: Codex, branch Kilo; input `cafbe777`. CYCLE-REF-CHORDS-20261128. Yêu cầu gốc có ưu tiên cao hơn bản đề xuất Nemotron. Không có reviewer độc lập trong phiên này.

1. Giao diện: gộp thanh công cụ thành một hàng có thể wrap trên màn nhỏ; piano roll chiếm chiều cao còn lại; giữ cột pitch sticky. Denoise sở hữu sidebar/header toàn cục; ScoreLocal sở hữu toolbar editor.
2. Schema: dùng `project.chords` hiện có, ID ổn định; bổ sung `startBeat`, `durationBeats`, `endSample`, `isBlank`, `arrangementVersion`. Backend đổi beat↔sample theo tempo map, số phách/bar theo meter. Không tạo ChordLink/database hoặc hệ endpoint cạnh tranh với command queue hiện có.
3. `fill_chord_pattern`: payload ký hiệu vòng, requestedSample đầu, replaceExisting tường minh. Backend lặp đến EOF, lưu transaction có expectedRevision + commandId. Không thay audio/note/word.
4. `insert_chord_slot`: trước/sau ô được chọn, một bar chord hoặc blank; dịch các ô tiếp theo một bar. Các ô dịch qua EOF được giữ làm phần outro do người dùng thêm; timeline bản nhạc mở rộng nhưng audio không kéo dài. Giới hạn thêm tối đa 128 bar để tránh tạo dữ liệu vô hạn.
5. `update_chord_slot`: sửa ký hiệu hoặc chuyển vị trí; drag snap 1/16 beat-grid do backend tính. Không dịch audio/note/word. Không chồng ô; lệnh lỗi rollback preview.
6. `delete_chord_slot`: xóa đúng ô được chọn, giữ nguyên thời gian các ô còn lại. Dùng blank để thể hiện khoảng chủ ý; không phát MIDI cho blank.
7. FE gửi typed commands qua hàng đợi hiện có; render chỉ sau ACK, không tự tính vòng hợp âm. Undo dùng snapshot qua command revision hiện có; retry idempotent, stale 409, invalid 422. Khôi phục dữ liệu cũ bằng Undo.
8. Phép thử: vị trí đầu sau vài câu hát, tempo đổi giữa bar, 4/4 và 6/8, partial EOF, ký hiệu rỗng/không hợp lệ, source bất biến, retry/409/422, 6 context actions, drag/edit/reload/undo, score/PDF giữ chord đúng thời gian.

## Nghiệm thu

- Không dùng con số “95% giống ảnh” nếu không có metric hình ảnh đáng tin. Ghi đối chiếu từng vùng bố cục, kích thước, màu, font và khác biệt chủ ý do nội dung/viewport.
- Theo yêu cầu cập nhật: chỉ PC ở 1920×1080 (16:9), 1920×1200 (16:10), 1600×1100 (16:11), 1100×1000 (11:10); thêm 1874×954 (ảnh ref), 1366×768. Mobile hoãn. 11:10 tự thu sidebar về cột icon 64px, không thu font/nốt. Browser đo font và overflow; kiểm piano roll, Ctrl+wheel, Space, tags.
- Gate mã: Python command/export tests, npm ci, test:lint, lint; gate UI: browser thật + screenshot; export thay đổi cần render xem PDF.
- Kiểm trên session tạm. Session người dùng giữ nguyên, không stage các file session.

Trạng thái: đã triển khai luồng PC và vòng hợp âm, tự kiểm trên browser thật đạt. Chưa có kiểm chứng độc lập/G2/G3.

- 6 viewport PC pass; font≥12px, toolbar không bị cắt, waveform trong khung; 11:10 sidebar64px và khôi phục khi trở về tỷ lệ rộng.
- Chords: fill từ con trỏ0,5s, cả6 menu actions, drag/undo/reload và source/notes bất biến pass trên session tạm.
- Python42/42 + JS10/10 + lint/build pass. Suite cũ43 pass/2 fail do thiếu audio-separator; kiểm phần không cần CLI43 pass.
- Screenshot và JSON: `../ScoreLocal_V5_2_macOS/docs/plan/architect/evidence/ui-reference-chords-2026-11-28.json`; ảnh theo tên `ui-reference-pc-*-2026-11-28.png` cùng thư mục.
- PDF nhúng đã sửa in trùng, xuất1 trang A4 và xem ảnh render. Import MusicXML bằng MuseScore chưa được nghiệm thu; không gộp với gate PDF browser.
- Còn ngoài lượt này: mobile; đồng bộ lại slot đã lưu khi user đổi tempo/meter; hợp nhất căn lời backend, tuning và gold set acoustic.
