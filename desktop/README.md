# Kí Âm desktop shell

Ứng dụng PC độc lập trong repo SmartScore. Không chạy hoặc gọi backend/frontend Denoise.

- `npm ci`, `npm run dev`: frontend localhost:5174.
- Backend ScoreLocal riêng tại 127.0.0.1:8769, cùng repo; Vite proxy `/api` và `/score-engine` tới backend này.
- Chạy toàn bộ bằng `../quickstart.bat` hoặc `../tools/quickstart.ps1`.
- Session/audio/model nằm trong repo Kí Âm theo cấu hình launcher. Không sao chép DB người dùng, cache hoặc model của Denoise.

Đã sao chép chọn lọc từ Denoise commit `58aabb1`: `PageTitle.tsx`, `tailwind.config.js`, logo192/favicon. Bố cục danh mục theo SessionsPage; chỉ có các thao tác phục vụ kí âm. Phần shell/routing/API tự quản lý, không import hay symlink sang Denoise. Các scaffold NextJS cũ được giữ nguyên, launcher không dùng chúng.

Luồng: tạo phiên và thêm audio → chọn full mix hoặc vocal → kí âm trong backend Kí Âm → chỉnh nốt/lời/chords → lưu bản cuối. Tách vocal chỉ cho full mix; không chạy denoise tăng cường bắt buộc trên vocal sạch. Auto-save bản nháp khác với thao tác xác nhận bản cuối.
