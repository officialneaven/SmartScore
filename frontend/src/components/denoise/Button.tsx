import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import * as React from 'react';

const buttonVariants = cva(
  'inline-flex items-center justify-center rounded-medium text-sm font-medium ring-offset-white transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        default:
          'bg-[#2563eb] text-[#ffffff] shadow hover:bg-[#1d4ed8]',
        destructive:
          'bg-[#dc2626] text-[#ffffff] shadow-sm hover:bg-[#b91c1c]',
        outline:
          'border border-[#e2e8f0] bg-[#ffffff] shadow-sm hover:bg-[#f8fafc] hover:border-[#94a3b8]',
        secondary:
          'bg-[#f1f5f9] text-[#0f172a] shadow-sm hover:bg-[#e2e8f0]',
        ghost:
          'hover:bg-[#f8fafc] hover:text-[#0f172a]',
      },
      size: {
        default: 'h-10 px-4 py-2',
        sm: 'h-9 px-3',
        lg: 'h-11 px-8',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : 'button';
    return (
      <Comp
        className={buttonVariants({ variant, size, className })}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = 'Button';

export { Button, buttonVariants };
