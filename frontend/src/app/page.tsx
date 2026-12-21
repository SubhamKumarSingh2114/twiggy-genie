import Link from "next/link";
import { ArrowRight, ShieldCheck, Sparkles, Utensils } from "lucide-react";

export default function HomePage() {
  return (
    <div className="space-y-12 py-6">
      <section className="rounded-2xl border border-orange-100 bg-gradient-to-br from-orange-50 via-white to-amber-50 p-8 sm:p-12 shadow-sm">
        <div className="max-w-2xl space-y-5">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-orange-100 px-3 py-1 text-xs font-semibold text-orange-800">
            <Sparkles className="h-3.5 w-3.5" />
            Powered by Gemini &amp; MCP
          </span>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-5xl">
            Order food naturally, with server-enforced safety.
          </h1>
          <p className="text-base text-slate-600 sm:text-lg">
            Ask Twiggy Genie for spicy vegetarian meals under ₹300, peanut-free options, or Jain-friendly dishes.
            Every cart update and order confirmation is verified by the backend.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/chat"
              className="inline-flex items-center gap-2 rounded-lg bg-orange-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-orange-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
            >
              Open Genie Chat
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/register"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
            >
              Create Account
            </Link>
          </div>
        </div>
      </section>

      <section className="grid gap-6 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
          <Utensils className="h-6 w-6 text-orange-600" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">120 Restaurants, 3,000 Dishes</h2>
          <p className="mt-1.5 text-sm text-slate-600">
            Real-time search across cities, cuisines, spice levels, and distance-based delivery ETAs.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
          <ShieldCheck className="h-6 w-6 text-orange-600" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">Strict Diet &amp; Allergen Guardrails</h2>
          <p className="mt-1.5 text-sm text-slate-600">
            Backend-enforced veg, Jain, eggetarian, and allergen checks on every menu and cart action.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
          <Sparkles className="h-6 w-6 text-orange-600" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">Two-Phase Order Confirmation</h2>
          <p className="mt-1.5 text-sm text-slate-600">
            Single-use confirmation IDs and explicit high-value checks above ₹2,000 before placement.
          </p>
        </div>
      </section>
    </div>
  );
}
