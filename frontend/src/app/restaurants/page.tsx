"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Clock, Loader2, MapPin, Search, Star, Store, XCircle } from "lucide-react";
import { ApiError, searchRestaurants } from "@/lib/api";
import { clearAuthToken, getAuthToken } from "@/lib/auth";
import { formatPriceBand } from "@/lib/format";
import type { RestaurantOut } from "@/types/api";

const CITIES = ["", "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const PAGE_SIZE = 12;

export default function RestaurantsPage() {
  const router = useRouter();
  const [city, setCity] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [minRating, setMinRating] = useState("");
  const [priceBand, setPriceBand] = useState("");
  const [maxEta, setMaxEta] = useState("");
  const [offset, setOffset] = useState(0);

  const [items, setItems] = useState<RestaurantOut[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchList = useCallback(
    async (targetOffset: number) => {
      const token = getAuthToken();
      if (!token) {
        router.replace("/login");
        return;
      }
      if (maxEta) {
        setError("Delivery coordinates are required to filter by Max ETA. Please clear Max ETA or allow location access.");
        setLoading(false);
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const res = await searchRestaurants({
          city: city || undefined,
          cuisine: cuisine.trim() || undefined,
          min_rating: minRating ? Number(minRating) : undefined,
          price_band: priceBand ? Number(priceBand) : undefined,
          limit: PAGE_SIZE,
          offset: targetOffset,
        });
        setItems(res.items);
        setTotal(res.total);
        setOffset(res.offset);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          clearAuthToken();
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load restaurants.");
      } finally {
        setLoading(false);
      }
    },
    [city, cuisine, minRating, priceBand, maxEta, router]
  );

  useEffect(() => {
    let cancelled = false;
    async function initLoad() {
      const token = getAuthToken();
      if (!token) {
        router.replace("/login");
        return;
      }
      try {
        const res = await searchRestaurants({ limit: PAGE_SIZE, offset: 0 });
        if (cancelled) return;
        setItems(res.items);
        setTotal(res.total);
        setOffset(res.offset);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearAuthToken();
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load restaurants.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    initLoad();
    return () => {
      cancelled = true;
    };
  }, [router]);

  function handleSearch(e: FormEvent) {
    e.preventDefault();
    fetchList(0);
  }

  function handleClear() {
    setCity("");
    setCuisine("");
    setMinRating("");
    setPriceBand("");
    setMaxEta("");
    setOffset(0);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Discover Restaurants</h1>
          <p className="text-sm text-slate-600">
            Browse verified restaurants from the competition dataset.
          </p>
        </div>
        <span className="text-sm font-medium text-slate-600">{total} restaurants found</span>
      </div>

      <form
        onSubmit={handleSearch}
        className="grid gap-3 rounded-xl border border-orange-100 bg-white p-4 shadow-xs sm:grid-cols-6"
      >
        <select
          aria-label="Filter by city"
          value={city}
          onChange={(e) => setCity(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none"
        >
          <option value="">All cities</option>
          {CITIES.filter(Boolean).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>

        <input
          type="text"
          aria-label="Filter by cuisine"
          value={cuisine}
          onChange={(e) => setCuisine(e.target.value)}
          placeholder="Cuisine (e.g. South Indian)"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none"
        />

        <select
          aria-label="Minimum rating"
          value={minRating}
          onChange={(e) => setMinRating(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none"
        >
          <option value="">Any rating</option>
          <option value="4.5">4.5+ stars</option>
          <option value="4.0">4.0+ stars</option>
          <option value="3.5">3.5+ stars</option>
        </select>

        <select
          aria-label="Price band"
          value={priceBand}
          onChange={(e) => setPriceBand(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none"
        >
          <option value="">Any price</option>
          <option value="1">₹ (Budget)</option>
          <option value="2">₹₹ (Moderate)</option>
          <option value="3">₹₹₹ (Premium)</option>
          <option value="4">₹₹₹₹ (Fine)</option>
        </select>

        <input
          type="number"
          min="1"
          aria-label="Maximum ETA minutes"
          value={maxEta}
          onChange={(e) => setMaxEta(e.target.value)}
          placeholder="Max ETA (mins)"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none"
        />

        <div className="flex gap-2">
          <button
            type="submit"
            className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-orange-600 px-3 py-2 text-sm font-semibold text-white hover:bg-orange-700"
          >
            <Search className="h-4 w-4" />
            <span>Search</span>
          </button>
          <button
            type="button"
            onClick={handleClear}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Clear
          </button>
        </div>
      </form>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-16 text-slate-600">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-orange-600" />
          <span>Loading restaurants...</span>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-slate-600">
          <Store className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 font-medium text-slate-900">No restaurants match your filters</p>
          <p className="mt-1 text-sm">Try clearing or widening your search criteria.</p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((r) => (
            <div
              key={r.id}
              className={`flex flex-col justify-between rounded-xl border bg-white p-5 shadow-xs ${
                r.is_open ? "border-slate-200" : "border-slate-200 bg-slate-50 opacity-80"
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-base font-bold text-slate-900">{r.name}</h2>
                  {r.is_open ? (
                    <span className="shrink-0 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                      Open
                    </span>
                  ) : (
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-semibold text-red-800">
                      <XCircle className="h-3 w-3" />
                      Closed
                    </span>
                  )}
                </div>

                <p className="mt-1 text-sm font-medium text-orange-700">{r.cuisine}</p>

                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-600">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="h-3.5 w-3.5" />
                    {r.city}
                  </span>
                  <span className="inline-flex items-center gap-1 font-semibold text-slate-800">
                    <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                    {r.rating.toFixed(1)}
                  </span>
                  <span>{formatPriceBand(r.price_band)}</span>
                  {r.eta && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" />
                      {r.eta.total_eta_minutes} mins
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100">
                {r.is_open && r.is_orderable ? (
                  <Link
                    href={`/restaurants/${r.id}`}
                    className="inline-flex w-full items-center justify-center rounded-lg bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700"
                  >
                    View Menu
                  </Link>
                ) : (
                  <span className="inline-flex w-full items-center justify-center rounded-lg bg-slate-200 px-4 py-2 text-sm font-medium text-slate-500 cursor-not-allowed">
                    Currently Closed
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between pt-2">
          <button
            type="button"
            disabled={offset === 0 || loading}
            onClick={() => fetchList(Math.max(0, offset - PAGE_SIZE))}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Previous
          </button>
          <span className="text-sm text-slate-600">
            Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
          </span>
          <button
            type="button"
            disabled={offset + PAGE_SIZE >= total || loading}
            onClick={() => fetchList(offset + PAGE_SIZE)}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
