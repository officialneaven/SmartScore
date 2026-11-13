# Waiver cổng Impeccable — SmartScore V5.4

- **Người quyết:** Danny (ba)
- **Ngày quyết:** 13/11/2026
- **Quyết định:** Waiver cổng Impeccable cho V5.4 (cổng QC luật nhà yêu cầu `impeccable detect` exit 0 mới tuyên bố xong).
- **Ref:** `~/workspace/smartscore-cycle-v54/audit/vong-03/audit_3.md` (QC độc lập vòng 3, verdict FAIL chỉ vì cổng này + F-20 ngoài phạm vi)

## Phạm vi waiver — đúng 58 findings còn mở ở audit vòng 3

| Loại finding | Số lượng |
|---|---|
| `undersized-ui-text` | 41 |
| `low-contrast` | 10 |
| `tiny-text` | 6 |
| `em-dash-overuse` | 1 |
| **Tổng** | **58** |

Tất cả 58 findings là **nợ có từ V5.3** (label sidebar/ribbon/transport 9–10,5px, màu muted `#6f7782`/`#9aa2ad` contrast 2,4–4,4:1). Đã xác minh qua **3 vòng QC độc lập**: **0 finding mới do V5.4 gây ra** (diff `impeccable-fix1.json` / `impeccable-fix2.json`: 0 mới, 0 mất; tập findings giống hệt qua 3 vòng).

## Waiver KHÔNG bao gồm

- **F-20 Save/Load project file:** ngoài phạm vi V5.4 theo CYCLE §5, chờ ba quyết có đưa vào V5.5 không.
- **Bất kỳ finding code nào:** tất cả đã đóng ở QC vòng 3 — 0 finding mới, 0 blocker; R1–R7 + BUG-1 PASS hết lần đầu; pytest 40/40, Playwright FE 43/43; stem 200 + mix 200 (311,9s).

## Điều kiện

Nếu vòng sau chạm tới typography thì **mở lại F-15** và xử lý 58 findings này như finding thường, không dùng lại waiver này.
