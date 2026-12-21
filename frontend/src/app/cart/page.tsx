"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, Minus, Plus, ShoppingBag, Trash2 } from "lucide-react";
import { ApiError, clearCart, getCart, removeCartItem, updateCartItem } from "@/lib/api";
import { clearAuthToken, getAuthToken } from "@/lib/auth";
import { formatINR } from "@/lib/format";
import type { CartResponse } from "@/types/api";

export default function CartPage() {
  const router = useRouter();
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | "clear" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    let cancelled = false;
    async function load() {
      try {
        const res = await getCart();
        if (!cancelled) setCart(res);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearAuthToken();
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load cart.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function handleQty(itemId: number, nextQty: number) {
    if (busyId !== null) return;
    setError(null);
    setBusyId(itemId);
    try {
      const updated = nextQty <= 0 ? await removeCartItem(itemId) : await updateCartItem(itemId, nextQty);
      setCart(updated);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to update cart.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleClear() {
    if (busyId !== null) return;
    setError(null);
    setBusyId("clear");
    try {
      setCart(await clearCart());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to clear cart.");
    } finally {
      setBusyId(null);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16 text-slate-600">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-orange-600" />
        <span>Loading cart...</span>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Your Cart</h1>
          {cart?.restaurant_name && (
            <p className="text-sm text-slate-600">Ordering from {cart.restaurant_name}</p>
          )}
        </div>
        {cart && cart.items.length > 0 && (
          <button
            type="button"
            disabled={busyId === "clear"}
            onClick={handleClear}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 px-3 py-1.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
          >
            <Trash2 className="h-4 w-4" />
            <span>Clear Cart</span>
          </button>
        )}
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {!cart || cart.items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-slate-600">
          <ShoppingBag className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 font-medium text-slate-900">Your cart is empty</p>
          <Link
            href="/restaurants"
            className="mt-4 inline-flex items-center rounded-lg bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700"
          >
            Browse Restaurants
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white shadow-xs">
            {cart.items.map((item) => (
              <div key={item.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="font-semibold text-slate-900">{item.dish_name}</h2>
                  <p className="text-xs text-slate-500">{formatINR(item.unit_price)} each</p>
                </div>

                <div className="flex items-center justify-between gap-4 sm:justify-end">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => handleQty(item.id, item.quantity - 1)}
                      aria-label="Decrease quantity"
                      className="rounded-md border border-slate-300 p-1.5 text-slate-700 hover:bg-slate-50"
                    >
                      <Minus className="h-3.5 w-3.5" />
                    </button>
                    <span className="w-6 text-center text-sm font-semibold">{item.quantity}</span>
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => handleQty(item.id, item.quantity + 1)}
                      aria-label="Increase quantity"
                      className="rounded-md border border-slate-300 p-1.5 text-slate-700 hover:bg-slate-50"
                    >
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <span className="w-24 text-right font-semibold text-slate-900">{formatINR(item.line_total)}</span>

                  <button
                    type="button"
                    disabled={busyId === item.id}
                    onClick={() => handleQty(item.id, 0)}
                    aria-label="Remove item"
                    className="text-slate-400 hover:text-red-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-xl border border-orange-100 bg-white p-5 shadow-xs space-y-2 text-sm">
            <div className="flex justify-between text-slate-600">
              <span>Subtotal</span>
              <span>{formatINR(cart.subtotal)}</span>
            </div>
            <div className="flex justify-between text-slate-600">
              <span>Delivery Fee</span>
              <span>{formatINR(cart.delivery_fee)}</span>
            </div>
            <div className="flex justify-between border-t border-slate-100 pt-2 text-base font-bold text-slate-900">
              <span>Total</span>
              <span>{formatINR(cart.total)}</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
