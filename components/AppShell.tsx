"use client";

import Link from "next/link";
import { signOut, useSession } from "next-auth/react";
import { Code2, History, LogOut, DollarSign, FlaskConical } from "lucide-react";
import { SignInChoice } from "./SignInChoice";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { data: session, status } = useSession();
  const authed = status === "authenticated";

  return (
    <>
      <header className="sticky top-0 z-20 border-b border-border bg-bg/80 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4">
          <Link
            href="/"
            className="flex items-center gap-2 text-sm font-semibold text-fg hover:text-accent transition-colors"
          >
            <Code2 className="h-4 w-4 text-accent" strokeWidth={2.25} />
            <span>ProjectX</span>
          </Link>

          <nav className="flex items-center gap-1">
            <Link href="/investigations" className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-fg-muted hover:bg-surface hover:text-fg transition-colors">
              <FlaskConical className="h-3.5 w-3.5" />
              Investigations
            </Link>
            {authed && (
              <>
                <Link
                  href="/repos"
                  className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-fg-muted hover:bg-surface hover:text-fg transition-colors"
                >
                  <History className="h-3.5 w-3.5" />
                  Analyses
                </Link>
                <Link
                  href="/costs"
                  className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-fg-muted hover:bg-surface hover:text-fg transition-colors"
                >
                  <DollarSign className="h-3.5 w-3.5" />
                  Costs
                </Link>
              </>
            )}

            {authed ? (
              <div className="flex items-center gap-2 pl-2 ml-1 border-l border-border">
                {session?.user?.image && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={session.user.image}
                    alt=""
                    className="h-6 w-6 rounded-full ring-1 ring-border"
                  />
                )}
                <span className="text-xs text-fg-muted hidden sm:inline">
                  {session?.user?.name ?? "user"}
                </span>
                <button
                  type="button"
                  onClick={() => signOut()}
                  title="Sign out"
                  className="inline-flex items-center justify-center rounded-md p-1.5 text-fg-subtle hover:bg-surface hover:text-fg transition-colors"
                >
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : (
              <SignInChoice variant="header" />
            )}
          </nav>
        </div>
      </header>

      <div className="flex-1">{children}</div>
    </>
  );
}
