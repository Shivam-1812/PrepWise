"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  CalendarClock,
  FileUser,
  Info,
  LogIn,
  LogOut,
  Mic,
  Sparkles,
} from "lucide-react";
import { demoLogin, DemoUser } from "@/lib/api";

interface AuthContextValue {
  user: DemoUser | null;
  token: string | null;
  loading: boolean;
  signInDemo: (email?: string, name?: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AppShell");
  }
  return ctx;
}

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: Activity },
  { href: "/profile", label: "1. Profile & Resume", icon: FileUser },
  { href: "/planner", label: "2. Prep Planner", icon: CalendarClock },
  { href: "/interview", label: "3. Live Interview", icon: Mic },
  { href: "/report", label: "4. IRS Report", icon: BarChart3 },
  { href: "/about", label: "About", icon: Info },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [user, setUser] = useState<DemoUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const rawUser = window.localStorage.getItem("prepwise_user");
    const rawToken = window.localStorage.getItem("prepwise_token");
    if (rawUser && rawToken) {
      try {
        setUser(JSON.parse(rawUser) as DemoUser);
        setToken(rawToken);
      } catch {
        window.localStorage.removeItem("prepwise_user");
        window.localStorage.removeItem("prepwise_token");
      }
    }
  }, []);

  async function signInDemo(email?: string, name?: string) {
    setLoading(true);
    try {
      const res = await demoLogin(email, name);
      setUser(res.user);
      setToken(res.token);
      window.localStorage.setItem("prepwise_user", JSON.stringify(res.user));
      window.localStorage.setItem("prepwise_token", res.token);
    } finally {
      setLoading(false);
    }
  }

  function signOut() {
    setUser(null);
    setToken(null);
    window.localStorage.removeItem("prepwise_user");
    window.localStorage.removeItem("prepwise_token");
  }

  return (
    <AuthContext.Provider value={{ user, token, loading, signInDemo, signOut }}>
      <div className="min-h-screen flex flex-col bg-[#090d16] text-slate-100">
        <header className="border-b border-slate-800 bg-[#0d1322]/90 backdrop-blur sticky top-0 z-20">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
            <div className="flex items-center gap-6">
              <Link href="/" className="flex items-center gap-2 font-semibold text-lg">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/20 text-indigo-400 border border-indigo-500/30">
                  <Sparkles className="h-4 w-4" />
                </span>
                <span>PrepWise</span>
                <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-slate-800 text-slate-400">
                  Prototype
                </span>
              </Link>

              <nav className="hidden md:flex items-center gap-1">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm transition-colors ${
                        active
                          ? "bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                          : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="flex items-center gap-3">
              {user ? (
                <div className="flex items-center gap-3">
                  <div className="text-right hidden sm:block">
                    <div className="text-sm font-medium text-slate-100">{user.name}</div>
                    <div className="text-xs text-slate-400">{user.email}</div>
                  </div>
                  <button
                    onClick={signOut}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign out
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => signInDemo()}
                  disabled={loading}
                  className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white"
                >
                  <LogIn className="h-4 w-4" />
                  {loading ? "Signing in..." : "Demo Sign In"}
                </button>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-8">
          {children}
        </main>
      </div>
    </AuthContext.Provider>
  );
}
