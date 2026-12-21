"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Clock, Loader2, Package, RefreshCw, XCircle } from "lucide-react";
import { ApiError, cancelOrder, listOrders, trackOrder } from "@/lib/api";
import { clearAuthToken, getAuthToken } from "@/lib/auth";
import { formatINR } from "@/lib/format";
import type { OrderSummary, OrderTrackResponse } from "@/types/api";

const CANCELLABLE = new Set(["PLACED", "ACCEPTED", "PREPARING"]);

export default function OrdersPage() {
  const router = useRouter();
  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedTrack, setSelectedTrack] = useState<OrderTrackResponse | null>(null);
  const [busyOrderId, setBusyOrderId] = useState<number | null>(null);

  async function loadOrders() {
    setError(null);
    try {
      const res = await listOrders();
      setOrders(res.items);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load orders.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!getAuthToken()) {
      router.replace("/login");
      return;
    }
    let cancelled = false;
    async function init() {
      try {
        const res = await listOrders();
        if (!cancelled) setOrders(res.items);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearAuthToken();
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load orders.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    init();
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function handleTrack(orderId: number) {
    setError(null);
    setBusyOrderId(orderId);
    try {
      const tr = await trackOrder(orderId);
      setSelectedTrack(tr);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to track order.");
    } finally {
      setBusyOrderId(null);
    }
  }

  async function handleCancel(orderId: number) {
    if (busyOrderId !== null) return;
    if (!window.confirm(`Are you sure you want to cancel Order #${orderId}?`)) return;
    setError(null);
    setBusyOrderId(orderId);
    try {
      await cancelOrder(orderId, "Cancelled by user");
      await loadOrders();
      if (selectedTrack?.order_id === orderId) {
        setSelectedTrack(await trackOrder(orderId));
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to cancel order.");
    } finally {
      setBusyOrderId(null);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16 text-slate-600">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-orange-600" />
        <span>Loading orders...</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-slate-900">Your Orders</h1>
        <button
          type="button"
          onClick={loadOrders}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-4 w-4" />
          <span>Refresh</span>
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {orders.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-slate-600">
          <Package className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 font-medium text-slate-900">No orders yet</p>
          <Link
            href="/chat"
            className="mt-4 inline-flex items-center rounded-lg bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700"
          >
            Order with Genie
          </Link>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {orders.map((o) => (
              <div key={o.order_id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-sm font-bold text-slate-900">Order #{o.order_id}</span>
                    <span className="ml-2 text-xs text-slate-500">Restaurant {o.restaurant_id}</span>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      o.status === "DELIVERED"
                        ? "bg-emerald-100 text-emerald-800"
                        : o.status === "CANCELLED"
                        ? "bg-red-100 text-red-800"
                        : "bg-orange-100 text-orange-800"
                    }`}
                  >
                    {o.status}
                  </span>
                </div>

                <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-600">
                  <span>{o.item_count} item(s)</span>
                  <span className="font-semibold text-slate-900">{formatINR(o.total_amount)}</span>
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    ETA {o.eta_minutes} mins
                  </span>
                </div>

                <div className="mt-4 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busyOrderId === o.order_id}
                    onClick={() => handleTrack(o.order_id)}
                    className="rounded-lg border border-orange-200 bg-orange-50 px-3 py-1.5 text-xs font-semibold text-orange-700 hover:bg-orange-100"
                  >
                    Track Order
                  </button>
                  {CANCELLABLE.has(o.status) && (
                    <button
                      type="button"
                      disabled={busyOrderId === o.order_id}
                      onClick={() => handleCancel(o.order_id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      <span>Cancel</span>
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-xl border border-orange-100 bg-white p-5 shadow-xs h-fit">
            <h2 className="text-base font-bold text-slate-900">Live Tracking</h2>
            {!selectedTrack ? (
              <p className="mt-2 text-sm text-slate-500">Select &ldquo;Track Order&rdquo; to view status history.</p>
            ) : (
              <div className="mt-3 space-y-3">
                <div className="flex items-center justify-between text-sm">
                  <span className="font-semibold">Order #{selectedTrack.order_id}</span>
                  <button
                    type="button"
                    onClick={() => handleTrack(selectedTrack.order_id)}
                    className="text-xs font-semibold text-orange-600 hover:underline"
                  >
                    Refresh
                  </button>
                </div>
                <ol className="space-y-2 border-l-2 border-orange-200 pl-3 text-xs">
                  {selectedTrack.history.map((h, i) => (
                    <li key={i}>
                      <p className="font-semibold text-slate-900">{h.status}</p>
                      {h.note && <p className="text-slate-600">{h.note}</p>}
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
