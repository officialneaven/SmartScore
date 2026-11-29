import { ReactNode } from 'react';
import clsx from 'clsx';

interface PageTitleProps {
  title: string;
  subtitle?: ReactNode;
  icon?: ReactNode;
  actions?: ReactNode;
  className?: string;
}

export default function PageTitle({
  title,
  subtitle,
  icon,
  actions,
  className,
}: PageTitleProps) {
  return (
    <div className={clsx('flex items-center justify-between', className)}>
      <div className="flex items-center gap-3">
        {icon && (
          <div className="flex items-center justify-center w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-500/20 to-primary-500/20 text-cyan-400">
            {icon}
          </div>
        )}
        <div>
          <h1 className="text-xl font-bold text-white tracking-tight">{title}</h1>
          {subtitle && (
            <div className="text-sm text-slate-400 mt-0.5">{subtitle}</div>
          )}
        </div>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
