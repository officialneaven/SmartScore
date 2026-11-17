import Header from '@/components/layout/Header';

export default function EditorLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <div className="flex h-full flex-col overflow-hidden">
      <Header />
      <div className="flex-1 overflow-hidden">{children}</div>
    </div>
  );
}
