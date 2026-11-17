'use client';

import { useSessionStore } from '@/stores/sessionStore';
import { useSessions, useCreateSession } from '@/services/sessionService';
import { Badge } from '@/components/denoise/Badge';
import { Button } from '@/components/denoise/Button';
import { Table } from '@/components/denoise/Table';

export default function SessionManagerPage() {
  const { data: sessions, isLoading } = useSessions();
  const createSession = useCreateSession();
  const setSessions = useSessionStore((state) => state.setSessions);

  const rows = (sessions || []).map((s) => [
    <td key="id" className="font-mono text-xs text-[#64748b]">
      {s.id}
    </td>,
    <td key="name" className="font-medium text-[#0f172a]">
      {s.name || s.session_id || 'Không tên'}
    </td>,
    <td key="status">
      <Badge variant="secondary">{s.status || 'inactive'}</Badge>
    </td>,
    <td key="updated" className="text-xs text-[#64748b]">
      {s.updated_at || s.updatedAt || ''}
    </td>,
    <td key="action">
      <Button variant="outline" size="sm" asChild>
        <a href={`/sessions/${s.id}`}>Mở</a>
      </Button>
    </td>,
  ]);

  const columns = ['ID', 'Tên phiên', 'Trạng thái', 'Cập nhật', 'Hành động'];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-[#0f172a]">
          Phiên làm việc
        </h1>
        <Button
          onClick={() => {
            createSession.mutate({ name: `Phiên ${Date.now()}` });
          }}
        >
          Tạo phiên mới
        </Button>
      </div>
      {isLoading ? (
        <p className="text-[#64748b]">Đang tải phiên...</p>
      ) : (
        <>
          {sessions && setSessions(sessions)}
          <Table columns={columns} rows={rows} />
        </>
      )}
    </div>
  );
}
