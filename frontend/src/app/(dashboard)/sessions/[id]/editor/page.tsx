'use client';

import { useTimestampLinks, useCreateTimestampLink, useDeleteTimestampLink } from '@/hooks/useTimestampLinks';
import { useStartSheetSage2Job, useSheetSage2Job, useCancelSheetSage2Job } from '@/hooks/useSheetSage2Job';
import { Badge } from '@/components/denoise/Badge';
import { Button } from '@/components/denoise/Button';
import { useState } from 'react';

export default function EditorPage({
  params,
}: Readonly<{
  params: { id: string };
}>) {
  const { data: links, isLoading: linksLoading } = useTimestampLinks(params.id);
  const createLink = useCreateTimestampLink();
  const removeLink = useDeleteTimestampLink();

  const [audioId, setAudioId] = useState('');
  const startJob = useStartSheetSage2Job();
  const { data: job, isLoading: jobLoading } = useSheetSage2Job(params.id);
  const cancelJob = useCancelSheetSage2Job();
  return (
    <div className="h-full flex flex-col overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2 border-b border-[#e2e8f0] bg-[#ffffff] shrink-0">
        <div className="flex items-center gap-2">
          <span className="text-lg">🎼</span>
          <h2 className="text-base font-semibold text-[#0f172a]">Trình soạn nhạc</h2>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="success">Vocal: 12 nốt</Badge>
          <Badge variant="secondary">Hợp âm: 8</Badge>
          <Button variant="outline" size="sm">Phát lại</Button>
        </div>
      </div>
      <div className="flex-1 overflow-hidden flex">
        <div className="w-1/2 border-r border-[#e2e8f0] overflow-y-auto p-4">
          <NotationCanvas />
        </div>
        <div className="w-1/2 overflow-y-auto p-4">
          <TranscriptionView />
          <CrossModalView />
        </div>
      </div>

      {/* Khối C — Timestamp-linked */}
      <div className="p-4 space-y-4">
        <Card>
          <Card.Header>
            <Card.Title>Timestamp-Linked</Card.Title>
          </Card.Header>
          <Card.Content>
            {linksLoading ? (
              <p className="text-sm text-[#64748b]">Đang tải...</p>
            ) : (
              <>
                <form
                  onSubmit={handleCreateLink}
                  className="flex flex-col gap-2"
                >
                  <input
                    name="symbol"
                    placeholder="Hợp âm (ví dụ Am7)"
                    className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm"
                  />
                  <input
                    name="midi"
                    type="number"
                    placeholder="MIDI (ví dụ 60)"
                    className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm"
                  />
                  <Button type="submit" size="sm">
                    Thêm
                  </Button>
                </form>
                <div className="mt-2 rounded-lg border border-[#e2e8f0] bg-[#ffffff] p-4">
                  <h4 className="text-xs font-semibold text-[#64748b] mb-2">
                    Nhóm liên kết
                  </h4>
                  {links && links.length === 0 ? (
                    <p className="text-xs text-[#64748b]">
                      Chưa có nhóm liên kết.
                    </p>
                  ) : (
                    <ul className="space-y-2">
                      {links.map((g: any) => (
                        <li
                          key={g.group.id}
                          className="flex items-center justify-between gap-2 p-2 rounded bg-[#f8fafc]"
                        >
                          <span className="text-xs text-[#64748b]">
                            {g.anchor?.timestamp_seconds.toFixed(1)}s •{' '}
                            {g.chord?.symbol || '—'}
                          </span>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleDeleteLink(g.group.id)}
                          >
                            Xóa
                          </Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            )}
          </Card.Content>
        </Card>

        {/* Khối B — SheetSage2 Async */}
        <Card>
          <Card.Header>
            <Card.Title>SheetSage2 Async (Khối B)</Card.Title>
          </Card.Header>
          <Card.Content>
            <div className="flex gap-2">
              <input
                value={audioId}
                onChange={(e) => setAudioId(e.target.value)}
                placeholder="Nhập audio id"
                className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm flex-1"
              />
              <Button
                onClick={handleStartJob}
                disabled={startJob.isPending}
              >
                {startJob.isPending ? 'Đang start...' : 'Bắt đầu SheetSage2'}
              </Button>
              {job?.job_id && (
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={handleCancelJob}
                  disabled={cancelJob.isPending}
                >
                  Hủy
                </Button>
              )}
            </div>
            {jobLoading ? (
              <p className="text-sm text-[#64748b]">Đang polling status...</p>
            ) : job ? (
              <div className="mt-2 space-y-1 text-sm">
                <p className="text-[#64748b]">
                  Job ID: <span className="font-mono">{job.job_id}</span>
                </p>
                <p className="text-[#64748b]">
                  Status:{' '}
                  <Badge
                    variant={
                      job.status === 'completed'
                        ? 'success'
                        : job.status === 'failed'
                        ? 'destructive'
                        : 'secondary'
                    }
                  >
                    {job.status}
                  </Badge>
                </p>
                {job.error && (
                  <p className="text-xs text-[#dc2626] mt-1">{job.error}</p>
                )}
                {job.result && (
                  <p className="text-xs text-[#64748b] mt-1">
                    Result keys: {Object.keys(job.result).join(', ')}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-xs text-[#64748b]">
                Hàng đợi sheetsage2 của audio `{audioId}`.
              </p>
            )}
          </Card.Content>
        </Card>
      </div>
    </div>
  );
}
  return (
    <div className="h-full flex flex-col overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2 border-b border-[#e2e8f0] bg-[#ffffff] shrink-0">
        <div className="flex items-center gap-2">
          <span className="text-lg">🎼</span>
          <h2 className="text-base font-semibold text-[#0f172a]">Trình soạn nhạc</h2>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="success">Vocal: 12 nốt</Badge>
          <Badge variant="secondary">Hợp âm: 8</Badge>
          <Button variant="outline" size="sm">Phát lại</Button>
        </div>
      </div>
      <div className="flex-1 overflow-hidden flex">
        {/* Notation canvas left, transcription/cross-modal right */}
        <div className="w-1/2 border-r border-[#e2e8f0] overflow-y-auto p-4">
          <NotationCanvas />
        </div>
        <div className="w-1/2 overflow-y-auto p-4">
          <TranscriptionView />
          <CrossModalView />
        </div>
      </div>
      </div>
    </div>
  );

  {/* Khối C — Timestamp-linked */}
  <div className="p-4 space-y-4">
    <Card>
      <Card.Header>
        <Card.Title>Timestamp-Linked</Card.Title>
      </Card.Header>
      <Card.Content>
        {linksLoading ? (
          <p className="text-sm text-[#64748b]">Đang tải...</p>
        ) : (
          <>
            <form
              onSubmit={handleCreateLink}
              className="flex flex-col gap-2"
            >
              <input
                name="symbol"
                placeholder="Hợp âm (ví dụ Am7)"
                className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm"
              />
              <input
                name="midi"
                type="number"
                placeholder="MIDI (ví dụ 60)"
                className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm"
              />
              <Button type="submit" size="sm">
                Thêm
              </Button>
            </form>
            <div className="mt-2 rounded-lg border border-[#e2e8f0] bg-[#ffffff] p-4">
              <h4 className="text-xs font-semibold text-[#64748b] mb-2">
                Nhóm liên kết
              </h4>
              {links && links.length === 0 ? (
                <p className="text-xs text-[#64748b]">
                  Chưa có nhóm liên kết.
                </p>
              ) : (
                <ul className="space-y-2">
                  {links.map((g: any) => (
                    <li
                      key={g.group.id}
                      className="flex items-center justify-between gap-2 p-2 rounded bg-[#f8fafc]"
                    >
                      <span className="text-xs text-[#64748b]">
                        {g.anchor?.timestamp_seconds.toFixed(1)}s •{' '}
                        {g.chord?.symbol || '—'}
                      </span>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => handleDeleteLink(g.group.id)}
                      >
                        Xóa
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </>
        )}
      </Card.Content>
    </Card>

    {/* Khối B — SheetSage2 Async */}
    <Card>
      <Card.Header>
        <Card.Title>SheetSage2 Async (Khối B)</Card.Title>
      </Card.Header>
      <Card.Content>
        <div className="flex gap-2">
          <input
            value={audioId}
            onChange={(e) => setAudioId(e.target.value)}
            placeholder="Nhập audio id"
            className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm flex-1"
          />
          <Button
            onClick={handleStartJob}
            disabled={startJob.isPending}
          >
            {startJob.isPending ? 'Đang start...' : 'Bắt đầu SheetSage2'}
          </Button>
          {job?.job_id && (
            <Button
              variant="destructive"
              size="sm"
              onClick={handleCancelJob}
              disabled={cancelJob.isPending}
            >
              Hủy
            </Button>
          )}
        </div>
        {jobLoading ? (
          <p className="text-sm text-[#64748b]">Đang polling status...</p>
        ) : job ? (
          <div className="mt-2 space-y-1 text-sm">
            <p className="text-[#64748b]">
              Job ID: <span className="font-mono">{job.job_id}</span>
            </p>
            <p className="text-[#64748b]">
              Status:{' '}
              <Badge
                variant={
                  job.status === 'completed'
                    ? 'success'
                    : job.status === 'failed'
                    ? 'destructive'
                    : 'secondary'
                }
              >
                {job.status}
              </Badge>
            </p>
            {job.error && (
              <p className="text-xs text-[#dc2626] mt-1">{job.error}</p>
            )}
            {job.result && (
              <p className="text-xs text-[#64748b] mt-1">
                Result keys: {Object.keys(job.result).join(', ')}
              </p>
            )}
          </div>
        ) : (
          <p className="text-xs text-[#64748b]">
            Hàng đợi sheetsage2 của audio `{audioId}`.
          </p>
        )}
      </Card.Content>
    </Card>
  </div>
</div>
  );
}

function NotationCanvas() {
    </div>
  );
      {/* Khối C — Timestamp-linked */}
      <div className="p-4 space-y-4">
        <Card>
          <Card.Header>
            <Card.Title>Timestamp-Linked</Card.Title>
          </Card.Header>
          <Card.Content>
            {linksLoading ? (
              <p className="text-sm text-[#64748b]">Đang tải...</p>
            ) : (
              <>
                <form
                  onSubmit={handleCreateLink}
                  className="flex flex-col gap-2"
                >
                  <input
                    name="symbol"
                    placeholder="Hợp âm (ví dụ Am7)"
                    className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm"
                  />
                  <input
                    name="midi"
                    type="number"
                    placeholder="MIDI (ví dụ 60)"
                    className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm"
                  />
                  <Button type="submit" size="sm">
                    Thêm
                  </Button>
                </form>
                <div className="mt-2 rounded-lg border border-[#e2e8f0] bg-[#ffffff] p-4">
                  <h4 className="text-xs font-semibold text-[#64748b] mb-2">
                    Nhóm liên kết
                  </h4>
                  {links && links.length === 0 ? (
                    <p className="text-xs text-[#64748b]">
                      Chưa có nhóm liên kết.
                    </p>
                  ) : (
                    <ul className="space-y-2">
                      {links.map((g: any) => (
                        <li
                          key={g.group.id}
                          className="flex items-center justify-between gap-2 p-2 rounded bg-[#f8fafc]"
                        >
                          <span className="text-xs text-[#64748b]">
                            {g.anchor?.timestamp_seconds.toFixed(1)}s •{' '}
                            {g.chord?.symbol || '—'}
                          </span>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleDeleteLink(g.group.id)}
                          >
                            Xóa
                          </Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            )}
          </Card.Content>
        </Card>

        {/* Khối B — SheetSage2 Async */}
        <Card>
          <Card.Header>
            <Card.Title>SheetSage2 Async (Khối B)</Card.Title>
          </Card.Header>
          <Card.Content>
            <div className="flex gap-2">
              <input
                value={audioId}
                onChange={(e) => setAudioId(e.target.value)}
                placeholder="Nhập audio id"
                className="border border-[#e2e8f0] rounded-md px-3 py-2 text-sm flex-1"
              />
              <Button onClick={handleStartJob} disabled={startJob.isPending}>
                {startJob.isPending ? 'Đang start...' : 'Bắt đầu SheetSage2'}
              </Button>
              {job?.job_id && (
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={handleCancelJob}
                  disabled={cancelJob.isPending}
                >
                  Hủy
                </Button>
              )}
            </div>
            {jobLoading ? (
              <p className="text-sm text-[#64748b]">Đang polling status...</p>
            ) : job ? (
              <div className="mt-2 space-y-1 text-sm">
                <p className="text-[#64748b]">
                  Job ID: <span className="font-mono">{job.job_id}</span>
                </p>
                <p className="text-[#64748b]">
                  Status:{' '}
                  <Badge
                    variant={
                      job.status === 'completed'
                        ? 'success'
                        : job.status === 'failed'
                        ? 'destructive'
                        : 'secondary'
                    }
                  >
                    {job.status}
                  </Badge>
                </p>
                {job.error && (
                  <p className="text-xs text-[#dc2626] mt-1">{job.error}</p>
                )}
                {job.result && (
                  <p className="text-xs text-[#64748b] mt-1">
                    Result keys: {Object.keys(job.result).join(', ')}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-xs text-[#64748b]">
                Hàng đợi sheetsage2 của audio `{audioId}`.
              </p>
            )}
          </Card.Content>
        </Card>
      </div>
    </div>
  );
}
}

function NotationCanvas() {
  return (
    <div className="rounded-lg border border-[#e2e8f0] bg-[#ffffff] p-4 min-h-[600px]">
      <h3 className="text-sm font-semibold text-[#64748b] mb-3">Notation Canvas</h3>
      <div className="flex items-center justify-center h-full text-[#64748b] text-sm">
        SVG staves sẽ render ở đây (NotationCanvas)
      </div>
    </div>
  );
}

function TranscriptionView() {
  return (
    <div className="rounded-lg border border-[#e2e8f0] bg-[#ffffff] p-4 mb-4">
      <h3 className="text-sm font-semibold text-[#64748b] mb-3">Transcription View</h3>
      <div className="text-sm text-[#64748b]">Piano roll và sóng âm thanh sẽ hiển thị ở đây.</div>
    </div>
  );
}

function CrossModalView() {
  return (
    <div className="rounded-lg border border-[#e2e8f0] bg-[#ffffff] p-4">
      <h3 className="text-sm font-semibold text-[#64748b] mb-3">Cross-Modal View</h3>
      <div className="text-sm text-[#64748b]">
        Đồng bộ hóa timestamp ↔ hợp âm ↔ nốt nhạc ↔ từ bài hát.
      </div>
    </div>
  );
}
