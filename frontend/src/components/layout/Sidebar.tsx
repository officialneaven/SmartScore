import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Badge } from '@/components/denoise/Badge';
import { Button } from '@/components/denoise/Button';

const NAV_ITEMS = [
  { href: '/', label: 'Tổng quan', icon: '📊' },
  { href: '/sessions', label: 'Phiên làm việc', icon: '📁' },
  { href: '/editor', label: 'Trình soạn nhạc', icon: '🎼' },
];

export default function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="w-64 shrink-0 border-r border-[#e2e8f0] bg-[#ffffff] flex flex-col">
      <div className="p-6 border-b border-[#e2e8f0]">
        <div className="flex items-center gap-2">
          <span className="text-lg">🎵</span>
          <span className="font-semibold text-[#0f172a]">ScoreLocal</span>
          <Badge variant="secondary">V5.4</Badge>
        </div>
      </div>
      <nav className="flex-1 px-4 py-4 space-y-1">
        {NAV_ITEMS.map((item) => {
          const isActive = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-[#2563eb]/10 text-[#2563eb]'
                  : 'text-[#64748b] hover:bg-[#f8fafc] hover:text-[#0f172a]'
              }`}
            >
              <span>{item.icon}</span>
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="p-4 border-t border-[#e2e8f0]">
        <Button variant="outline" size="sm" className="w-full">
          Tạo phiên mới
        </Button>
      </div>
    </aside>
  );
}
