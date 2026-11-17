# BA + DATA ROUND 01 — Chốt đặc tả dữ liệu (Khối C)

## 1. Mô hình dữ liệu (schemas.py)
Các entity mới được thêm vào `ScoreLocal_V5_2_macOS/schemas.py`:

| Entity | Trường chính | Ghi chú |
|--------|-------------|---------|
| TimestampAnchor | id, timestamp_seconds (readonly), audio_source_id, created_at, updated_at | Neo trung tâm timeline |
| ChordLink | id, timestamp_anchor_id, symbol, source, is_editable, order_index | Hợp âm gắn neo |
| NoteLink | id, timestamp_anchor_id, midi, confidence, volume, is_vocal_melody, slur_group_id, is_editable, order_index | Nốt gắn neo |
| WordLink | id, timestamp_anchor_id, text, source, is_editable, order_index | Từ gắn neo |
| TimestampLinkGroup | id, timestamp_anchor_id, chord_link_id, note_link_ids[], word_link_id, created_at, updated_at | Nhóm liên kết |

## 2. Ràng buộc
- `timestamp_anchor_id` và `timestamp_seconds` readonly sau khi tạo.
- Tối đa 2 note trong nhóm; nếu 2 note → cùng `slur_group_id`.
- Không xóa dữ liệu đầu vào (âm thanh, MIDI, lời thô).

## 3. Endpoint API
| Endpoint | Phương thức | Mục đích |
|----------|-------------|----------|
| /api/timestamp-links | GET | Lấy tất cả nhóm liên kết |
| /api/timestamp-links | POST | Tạo nhóm liên kết mới |
| /api/timestamp-links/{id} | PUT | Cập nhật (swap, drag, CRUD) |
| /api/timestamp-links/{id} | DELETE | Xóa nhóm liên kết |
| /api/timestamp-links/{id}/swap | POST | Hoán đổi 2 nhóm trên timeline |
| /api/timestamp-links/vocal-melody | POST | Đánh dấu nốt vocal (confidence cao nhất + volume lớn nhất) |

## 4. Luồng vocal melody
detect_vocal_melody_notes: nhóm note theo 0.5s window → chọn note confidence cao nhất + volume lớn nhất → is_vocal_melody = true nếu cùng note thỏa cả 2.
