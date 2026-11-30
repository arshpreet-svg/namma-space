import type { Metadata } from 'next';
import { Chakra_Petch, Rajdhani } from 'next/font/google';
import './globals.css';

const display = Chakra_Petch({ subsets: ['latin'], weight: ['400', '500', '600', '700'], variable: '--f-display' });
const ui = Rajdhani({ subsets: ['latin'], weight: ['500', '600', '700'], variable: '--f-ui' });

export const metadata: Metadata = {
  title: 'Namma Space',
  description: 'Walk, search and navigate the venue in 3D.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={`${display.variable} ${ui.variable}`}>{children}</body>
    </html>
  );
}
