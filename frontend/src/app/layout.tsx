export const metadata = {
  title: 'ScoreLocal V5.4',
  description: 'Local-first vocal transcription & sheet music workstation',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body>{children}</body>
    </html>
  );
}
