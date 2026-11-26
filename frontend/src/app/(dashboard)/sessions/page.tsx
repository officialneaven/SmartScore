'use client';

import { useEffect } from 'react';
import Link from 'next/link';
import { useSessionStore } from '@/stores/sessionStore';
import { useSessions, useCreateSession } from '@/services/sessionService';
import { Badge } from '@/components/denoise/Badge';
import { Button } from '@/components/denoise/Button';
import { Table } from '@/components/denoise/Table';

export default function SessionManagerPage() {
  const { data: sessions, isLoading, isError } = useSessions();
  const createSession = useCreateSession();
  const setSessions = useSessionStore((state) => state.setSessions);
  useEffect(() => {
    if (sessions) setSessions(sessions);
  }, [sessions, setSessions]);

  const rows = (sessions || []).map((s) => [
    <span key="id" className="font-mono text-xs text-[#64748b]">
      {s.id}
    </span>,
    <span key="name" className="font-medium text-[#0f172a]">{s.name || s.id}</span>,
    <Badge key="notes" variant="secondary">{s.noteCount ?? 0}</Badge>,
    <span key="updated" className="text-xs text-[#64748b]">{s.updatedAt}</span>,
    <Button key="action" variant="outline" size="sm" asChild>
      <Link href={`/sessions/${encodeURIComponent(s.id)}`}>Mở</Link>
    </Button>,
  ]);

  const columns = ['ID', 'Tên phiên', 'Số nốt', 'Cập nhật', 'Hành động'];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-[#0f172a]">
          Phiên làm việc
        </h1>
        <Button
          disabled={createSession.isPending}
          onClick={() => {
            createSession.mutate({ name: `Phiên ${Date.now()}` });
          }}
        >
          Tạo phiên mới
        </Button>
      </div>
      {createSession.isError && <p role="alert">Không thể tạo phiên. Hãy thử lại.</p>}
      {isLoading ? (
        <p className="text-[#64748b]">Đang tải phiên...</p>
      ) : isError ? (
        <p role="alert">Không tải được danh sách phiên. Kiểm tra kết nối với ScoreLocal.</p>
      ) : sessions?.length ? (
        <Table columns={columns} rows={rows} />
      ) : (
        <p>Chưa có phiên làm việc.</p>
      )}
    </div>
  );
}
