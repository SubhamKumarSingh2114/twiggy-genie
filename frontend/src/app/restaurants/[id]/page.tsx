"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AlertTriangle, CheckCircle2, Clock, Flame, Loader2, Plus, ShoppingCart, Star, XCircle } from "lucide-react";
import { addCartItem, ApiError, getRestaurantMenu } from "@/lib/api";
import { clearAuthToken, getAuthToken } from "@/lib/auth";
import { formatINR } from "@/lib/format";
import type { MenuResponse } from "@/types/api";

function RestaurantMenuContent() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const restaurantId = params?.id || "";

  const [menu, setMenu] = useState<MenuResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    let cancelled = false;
    async function load() {
      try {
        const res = await getRestaurantMenu(restaurantId);
        if (!cancelled) setMenu(res);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearAuthToken();
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load menu.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    if (restaurantId) load();
    return () => {
      cancelled = true;
    };
  }, [restaurantId, router]);

  async function handleAdd(dishId: string, dishName: string) {
    setError(null);
    setToast(null);
    setAddingId(dishId);
    try {
      await addCartItem(dishId, 1);
      setToast(`Added "${dishName}" to your cart.`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Could not add item to cart.");
    } finally {
      setAddingId(null);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16 text-slate-600">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-orange-600" />
        <span>Loading menu...</span>
      </div>
    );
  }

  if (!menu) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
        {error || "Restaurant not found."}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 rounded-xl border border-orange-100 bg-white p-6 shadow-xs sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link href="/restaurants" className="text-xs font-semibold text-orange-600 hover:underline">
            &larr; Back to Restaurants
          </Link>
          <div className="mt-1 flex items-center gap-3">
            <h1 className="text-2xl font-bold text-slate-900">{menu.restaurant_name}</h1>
            {menu.is_open ? (
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                Open
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-semibold text-red-800">
                <XCircle className="h-3.5 w-3.5" />
                Closed
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Showing dishes compatible with your dietary &amp; allergen profile.
          </p>
        </div>

        <Link
          href="/cart"
          className="inline-flex items-center gap-2 rounded-lg border border-orange-200 bg-orange-50 px-4 py-2 text-sm font-semibold text-orange-700 hover:bg-orange-100"
        >
          <ShoppingCart className="h-4 w-4" />
          <span>View Cart</span>
        </Link>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {toast && (
        <div role="status" className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{toast}</span>
        </div>
      )}

      {!menu.is_orderable && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>This restaurant is currently closed and cannot accept orders.</span>
        </div>
      )}

      {menu.dishes.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
          No dishes match your dietary and allergen restrictions at this restaurant.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {menu.dishes.map((d) => (
            <div key={d.id} className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-base font-bold text-slate-900">{d.name}</h2>
                  <span className="text-base font-bold text-slate-900">{formatINR(d.price)}</span>
                </div>

                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                  <span
                    className={`rounded-full px-2 py-0.5 font-semibold ${
                      d.veg_type === "veg"
                        ? "bg-emerald-100 text-emerald-800"
                        : d.veg_type === "egg"
                        ? "bg-amber-100 text-amber-800"
                        : "bg-red-100 text-red-800"
                    }`}
                  >
                    {d.veg_type.toUpperCase()}
                  </span>
                  {d.jain_friendly && (
                    <span className="rounded-full bg-purple-100 px-2 py-0.5 font-semibold text-purple-800">
                      Jain Friendly
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1 text-slate-600">
                    <Flame className="h-3.5 w-3.5 text-orange-500" />
                    Spice {d.spice_level}/5
                  </span>
                  <span className="inline-flex items-center gap-1 text-slate-600">
                    <Clock className="h-3.5 w-3.5" />
                    {d.prep_minutes}m
                  </span>
                  <span className="inline-flex items-center gap-1 text-slate-700 font-medium">
                    <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                    {d.rating.toFixed(1)}
                  </span>
                </div>

                <p className="mt-2 text-xs text-slate-500">
                  Allergens: {d.allergens.length > 0 ? d.allergens.join(", ") : "None listed"}
                </p>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  disabled={!menu.is_orderable || addingId === d.id}
                  onClick={() => handleAdd(d.id, d.name)}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700 disabled:bg-slate-200 disabled:text-slate-500"
                >
                  {addingId === d.id ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
                  <span>{menu.is_orderable ? "Add to Cart" : "Restaurant Closed"}</span>
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}


export default function RestaurantMenuPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-slate-600">Loading menu...</div>}>
      <RestaurantMenuContent />
    </Suspense>
  );
}
