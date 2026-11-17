'use client';

import { useSessionStore } from '@/stores/sessionStore';
import { useSession } from '@/services/sessionService';
import { Badge } from '@/components/denoise/Badge';
import { Button } from '@/components/denoise/Button';
import { Card } from '@/components/denoise/Card';

export default function SessionDetailsPage({
  params,
}: Readonly<{
  params: { id: string };
}>) {
  const { data: session, isLoading } = useSession(params.id);
  const setCurrentSession = useSessionStore((state) => state.setCurrentSession);

  if (isLoading) return <p className="text-[#64748b]">Đang tải chi tiết phiên...</p>;
  if (!session) return <p className="text-[#dc2626]">Không tìm thấy phiên.</p>;

  // Đồng bộ vào zustand store để các component con dùng chung
  setCurrentSession({
    id: session.id,
    name: session.name || session.projectTitle || 'Không tên',
    projectTitle: session.projectTitle,
    updatedAt: session.updated_at || session.updatedAt,
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-[#0f172a]">
            Chi tiết phiên
          </h1>
          <p className="text-[#64748b]">
            {session.projectTitle || session.name || 'Không tên'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="secondary">{session.id}</Badge>
          <Button>Chỉnh sửa</Button>
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card>
          <Card.Header>
            <Card.Title>Tổng quan</Card.Title>
          </Card.Header>
          <Card.Content className="pt-4">
            <p className="text-sm text-[#64748b]">ID phiên: {session.id}</p>
            <p className="text-sm text-[#64748b]">
              Cập nhật: {session.updated_at || session.updatedAt || '—'}
            </p>
          </Card.Content>
        </Card>
        <Card>
          <Card.Header>
            <Card.Title>Biểu tượng</Card.Title>
          </Card.Header>
          <Card.Content className="pt-4">
            <p className="text-sm text-[#64748b]">
              Trình trạng mở rộng qua Denoise Design System.
            </p>
          </Card.Content>
        </Card>
      </div>
    </div>
  );
}
