import * as React from 'react';

interface TableProps extends React.HTMLAttributes<HTMLTableElement> {
  columns: string[];
  rows: React.ReactNode[][];
}

const Table = React.forwardRef<HTMLTableElement, TableProps>(
  ({ className, columns, rows, ...props }, ref) => (
    <div className="rounded-md border border-[#e2e8f0] bg-[#ffffff] shadow-sm">
      <table ref={ref} className="w-full text-sm text-left" {...props}>
        <thead>
          <tr>
            {columns.map((col, i) => (
              <th
                key={i}
                className="px-4 py-3 font-medium text-[#64748b] border-b border-[#e2e8f0] bg-[#f8fafc]"
              >
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r} className="border-b border-[#e2e8f0] last:border-0">
              {row.map((cell, c) => (
                <td key={c} className="px-4 py-3">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
);
Table.displayName = 'Table';

export { Table };
