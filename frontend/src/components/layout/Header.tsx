import { Button } from '@/components/denoise/Button';

export default function Header() {
  return (
    <header className="flex items-center justify-between px-6 py-4 border-b border-[#e2e8f0] bg-[#ffffff] shrink-0">
      <div className="flex items-center gap-4">
        <h1 className="text-lg font-semibold text-[#0f172a]">Trình soạn nhạc</h1>
      </div>
      <div className="flex items-center gap-3">
        <Button variant="outline" size="sm">
          Xuất bài
        </Button>
      </div>
    </header>
  );
}
