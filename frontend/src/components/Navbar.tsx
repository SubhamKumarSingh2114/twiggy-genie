"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Sparkles, LogOut, MessageSquare, Compass, Package, ShoppingCart, User as UserIcon } from "lucide-react";
import { AUTH_CHANGE_EVENT, clearAuthToken, getAuthToken } from "@/lib/auth";
import { useSyncExternalStore } from "react";

function subscribe(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener(AUTH_CHANGE_EVENT, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(AUTH_CHANGE_EVENT, callback);
  };
}

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const hasToken = useSyncExternalStore(
    subscribe,
    () => Boolean(getAuthToken()),
    () => false
  );

  function handleLogout() {
    clearAuthToken();
    router.push("/login");
  }

  return (
    <header className="sticky top-0 z-40 border-b border-orange-100 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link
          href="/"
          className="flex items-center gap-2 text-lg font-bold tracking-tight text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 rounded-md"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-600 text-white">
            <Sparkles className="h-4 w-4" />
          </span>
          <span>Twiggy Genie</span>
        </Link>

        <nav className="flex items-center gap-2 sm:gap-4 text-sm font-medium">
          <Link
            href="/restaurants"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 ${
              pathname.startsWith("/restaurants")
                ? "bg-orange-50 text-orange-700"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <Compass className="h-4 w-4" />
            <span>Restaurants</span>
          </Link>

          <Link
            href="/cart"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 ${
              pathname === "/cart"
                ? "bg-orange-50 text-orange-700"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <ShoppingCart className="h-4 w-4" />
            <span>Cart</span>
          </Link>

          <Link
            href="/orders"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 ${
              pathname === "/orders"
                ? "bg-orange-50 text-orange-700"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <Package className="h-4 w-4" />
            <span>Orders</span>
          </Link>

          <Link
            href="/chat"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 ${
              pathname === "/chat"
                ? "bg-orange-50 text-orange-700"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <MessageSquare className="h-4 w-4" />
            <span>Genie Chat</span>
          </Link>

          <Link
            href="/"
            className={`hidden sm:inline-flex items-center gap-1.5 rounded-lg px-3 py-2 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 ${
              pathname === "/"
                ? "bg-orange-50 text-orange-700"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <Compass className="h-4 w-4" />
            <span>Home</span>
          </Link>

          {hasToken ? (
            <div className="flex items-center gap-2">
              <Link
                href="/profile"
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 ${
                  pathname === "/profile"
                    ? "bg-orange-50 text-orange-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <UserIcon className="h-4 w-4" />
                <span>Profile</span>
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-slate-700 hover:bg-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
              >
                <LogOut className="h-4 w-4" />
                <span>Sign out</span>
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <Link
                href="/login"
                className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-slate-700 hover:bg-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
              >
                <UserIcon className="h-4 w-4" />
                <span>Log in</span>
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-orange-600 px-3.5 py-2 text-white shadow-sm hover:bg-orange-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
              >
                Sign up
              </Link>
            </div>
          )}
        </nav>
      </div>
    </header>
  );
}
