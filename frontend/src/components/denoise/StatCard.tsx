import * as React from 'react';

interface StatCardProps {
  title: string;
  value: string | number;
  delta?: string;
  icon?: React.ReactNode;
}

const StatCard = ({
  title,
  value,
  delta,
  icon,
}: StatCardProps) => (
  <div className="rounded-lg border border-[#e2e8f0] bg-[#ffffff] p-6 shadow-sm">
    <div className="flex flex-col gap-2">
      {icon && <div className="flex items-center gap-2">{icon}</div>}
      <p className="text-sm font-medium text-[#64748b]">{title}</p>
      <div className="flex items-baseline gap-1">
        <span className="text-2xl font-bold text-[#0f172a]">{value}</span>
        {delta && <span className="text-xs text-[#16a34a]">{delta}</span>}
      </div>
    </div>
  </div>
);

export { StatCard };
