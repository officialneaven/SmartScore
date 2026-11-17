# FE AGENT ROUND 01 — Triển khai Frontend (Khối D)

## 1. Ngăn xếp công nghệ
- Next.js 14 App Router
- React 18 + TypeScript
- Tailwind CSS + Denoise Design System tokens (`src/styles/denoise-tokens.css`)
- Zustand (state management)
- Axios + TanStack Query (data fetching)
- class-variance-authority + @radix-ui/react-slot (component variants)

## 2. Cấu trúc thư mục đã tạo
```
frontend/
├── next.config.js          (rewrite /api → http://127.0.0.1:8000/api)
├── tailwind.config.js
├── tsconfig.json
├── postcss.config.js
├── package.json
├── src/
│   ├── app/
│   │   ├── layout.tsx
│   │   ├── globals.css
│   │   └── (dashboard)/
│   │       ├── layout.tsx          (Sidebar + main)
│   │       ├── page.tsx            (Tổng quan)
│   │       ├── sessions/
│   │       │   ├── page.tsx        (Session Manager — Denoise Table)
│   │       │   └── [id]/
│   │       │       ├── page.tsx    (Session Details — Sidebar + Tabs)
│   │       │       └── editor/
│   │       │           ├── layout.tsx (Header + editor area)
│   │       │           └── page.tsx   (NotationCanvas + TranscriptionView + CrossModalView)
│   ├── components/
│   │   ├── denoise/
│   │   │   ├── Button.tsx, Badge.tsx, Card.tsx, Input.tsx, Table.tsx, StatCard.tsx
│   │   └── layout/
│   │       ├── Sidebar.tsx, Header.tsx
│   ├── services/
│   │   ├── api.ts                  (Axios instance)
│   │   └── sessionService.ts       (TanStack Query hooks)
│   ├── stores/
│   │   └── sessionStore.ts         (Zustand)
│   ├── styles/
│   │   └── denoise-tokens.css      (Design tokens C10)
│   └── types/
│       └── index.ts                (Mirror schemas.py)
```

## 3. Design tokens (C10)
Màu chính `--color-primary: #2563eb`, surface, background, border, text; spacing-1..8; radius-sm..xl; shadow-sm..xl. Tất cả component dùng `var()`.

## 4. Trạng thái (ROUND 01 — HOÀN TẤT KẾT NỐI BE→FE)
- Scaffold NextJS 14 + Denoise tokens hoàn tất.
- Session Manager (`/sessions`) gọi `GET /api/sessions` qua `useSessions()` (TanStack Query), đồng bộ vào Zustand `useSessionStore`, nút "Tạo phiên mới" gọi `POST /api/sessions` qua `useCreateSession()`.
- Session Details (`/sessions/[id]`) gọi `GET /api/sessions/{id}` qua `useSession(id)`, đồng bộ `currentSession` vào zustand.
- Editor Workspace (`/sessions/[id]/editor`) hiện là placeholder (NotationCanvas / TranscriptionView / CrossModalView).
- Chưa cài `npm install` (chờ môi trường Node) → chưa chạy dev server.
- Component editor sẽ kết nối API timestamp-links / sheetsage2-async trong round sau.

