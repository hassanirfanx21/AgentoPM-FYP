// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: The page frame shared by every screen: sidebar, header and global styles.
// WHY: Navigation and run status stay visible on every page.
// WORKS WITH: Sidebar.tsx, Header.tsx, globals.css.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

import './globals.css';
import { useEffect, useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import Sidebar from '@/components/Sidebar';
import Header from '@/components/Header';
import { UIProvider } from '@/components/ui';

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const isLoginPage = pathname === '/login';
  const [authed, setAuthed] = useState<boolean | null>(null);

  // Client-side guard: no token => sign-in. (The API enforces auth itself; this is only UX.)
  useEffect(() => {
    if (isLoginPage) {
      setAuthed(true);
      return;
    }
    const token = localStorage.getItem('agentopm_token');
    if (!token) {
      setAuthed(false);
      router.replace('/login');
    } else {
      setAuthed(true);
    }
  }, [isLoginPage, pathname, router]);

  return (
    <html lang="en" className="dark">
      <head>
        <title>AgentoPM — customer feedback to reviewed PRDs and tickets</title>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="description" content="Turns raw customer feedback into prioritized, evidence-backed PRDs and Jira tickets, with a mandatory human review before anything is published." />
      </head>
      <body className="bg-background text-slate-100 flex min-h-screen">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:bg-accent focus:text-white focus:px-4 focus:py-2 focus:rounded-lg"
        >
          Skip to main content
        </a>
        <UIProvider>
          {!isLoginPage && authed && <Sidebar />}
          <div className="flex-1 flex flex-col min-w-0">
            {!isLoginPage && authed && <Header />}
            <main
              id="main-content"
              tabIndex={-1}
              className={`flex-1 overflow-y-auto focus:outline-none ${isLoginPage ? '' : 'p-4 sm:p-6 pt-16 lg:pt-6 max-w-7xl w-full mx-auto'}`}
            >
              {authed === null && !isLoginPage ? null : children}
            </main>
          </div>
        </UIProvider>
      </body>
    </html>
  );
}
