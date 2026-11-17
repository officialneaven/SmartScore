import { cva, type VariantProps } from 'class-variance-authority';
import * as React from 'react';

const badgeVariants = cva(
  'inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-colors focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2',
  {
    variants: {
      variant: {
        default:
          'border-transparent bg-[#2563eb] text-[#ffffff] shadow-sm',
        secondary:
          'border-transparent bg-[#f1f5f9] text-[#0f172a]',
        destructive:
          'border-transparent bg-[#dc2626] text-[#ffffff]',
        outline:
          'text-[#0f172a] border-[#e2e8f0] bg-[#ffffff]',
        success:
          'border-transparent bg-[#16a34a] text-[#ffffff]',
        warning:
          'border-transparent bg-[#d97706] text-[#ffffff]',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

const Badge = React.forwardRef<HTMLSpanElement, BadgeProps>(
  ({ className, variant, ...props }, ref) => {
    return (
      <span
        ref={ref}
        className={badgeVariants({ variant, className })}
        {...props}
      />
    );
  }
);
Badge.displayName = 'Badge';

export { Badge, badgeVariants };
