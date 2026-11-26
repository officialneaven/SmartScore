'use client';

import { useEffect } from 'react';
import { isAxiosError } from 'axios';
import { useSessionStore } from '@/stores/sessionStore';
import { useSession } from '@/services/sessionService';
import { Badge } from '@/components/denoise/Badge';
import { Button } from '@/components/denoise/Button';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/denoise/Card';

export default function SessionDetailsPage({
  params,
}: Readonly<{
  params: { id: string };
}>) {
  const { data: session, isLoading, error } = useSession(params.id);
  const setCurrentSession = useSessionStore((state) => state.setCurrentSession);

  useEffect(() => {
    setCurrentSession(session ?? null);
  }, [session, setCurrentSession]);

  if (isLoading) return <p className="text-[#64748b]">Đang tải chi tiết phiên...</p>;
  if (error && !(isAxiosError(error) && error.response?.status === 404))
    return <p role="alert">Không tải được phiên. Kiểm tra kết nối với ScoreLocal.</p>;
  if (!session) return <p className="text-[#dc2626]">Không tìm thấy phiên.</p>;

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
          <Button asChild><a href={`/sessions/${encodeURIComponent(session.id)}/editor`}>Chỉnh sửa</a></Button>
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Tổng quan</CardTitle>
          </CardHeader>
          <CardContent className="pt-4">
            <p className="text-sm text-[#64748b]">ID phiên: {session.id}</p>
            <p className="text-sm text-[#64748b]">
              Cập nhật: {session.updatedAt || '—'}
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
