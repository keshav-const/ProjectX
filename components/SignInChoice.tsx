"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { signIn } from "next-auth/react";
import { LogIn, Lock, Globe, X } from "lucide-react";

const PUBLIC_SCOPE = "read:user user:email public_repo";
const PRIVATE_SCOPE = "read:user user:email repo";

interface SignInChoiceProps {
  variant?: "header" | "inline";
}

export function SignInChoice({ variant = "header" }: SignInChoiceProps) {
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  // Lock body scroll while modal open.
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [open]);

  const trigger =
    variant === "header" ? (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3 py-1.5 text-xs font-semibold text-accent-fg hover:bg-accent-hover transition-colors"
      >
        <LogIn className="h-3.5 w-3.5" />
        Sign in
      </button>
    ) : (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-2 rounded-md bg-accent px-5 h-11 text-sm font-semibold text-accent-fg hover:bg-accent-hover transition-colors"
      >
        <LogIn className="h-4 w-4" />
        Sign in with GitHub
      </button>
    );

  const modal = open && (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
      onClick={() => setOpen(false)}
    >
      <div
        className="w-full max-w-md rounded-xl border border-border bg-surface shadow-2xl shadow-black/40"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between p-4 border-b border-border">
          <h2 className="text-sm font-semibold text-fg">Choose access level</h2>
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="rounded-md p-1 text-fg-subtle hover:bg-surface-2 hover:text-fg transition-colors"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-4 flex flex-col gap-2">
          <ChoiceButton
            icon={<Globe className="h-4 w-4 text-accent" />}
            title="Public repos only"
            description="Analyze any public repo. Your private code stays untouched."
            onClick={() => {
              setOpen(false);
              signIn("github", undefined, { scope: PUBLIC_SCOPE });
            }}
          />
          <ChoiceButton
            icon={<Lock className="h-4 w-4 text-accent" />}
            title="Include private repos"
            description="Adds the `repo` scope so you can analyze repos you own or have push/admin permission on. Owner-only by default."
            onClick={() => {
              setOpen(false);
              signIn("github", undefined, { scope: PRIVATE_SCOPE });
            }}
          />
        </div>

        <p className="px-4 pb-4 text-[11px] text-fg-subtle">
          You can change this anytime from the home page.
        </p>
      </div>
    </div>
  );

  return (
    <>
      {trigger}
      {mounted && modal ? createPortal(modal, document.body) : null}
    </>
  );
}

function ChoiceButton({
  icon,
  title,
  description,
  onClick,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="text-left flex items-start gap-3 rounded-lg border border-border bg-bg p-3 hover:border-accent hover:bg-surface-2/40 transition-colors"
    >
      <span className="mt-0.5">{icon}</span>
      <div className="flex flex-col gap-1">
        <span className="text-sm font-medium text-fg">{title}</span>
        <span className="text-xs text-fg-muted">{description}</span>
      </div>
    </button>
  );
}
