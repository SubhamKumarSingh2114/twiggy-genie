"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Loader2, Save, User as UserIcon } from "lucide-react";
import { ApiError, getProfile, updateProfile } from "@/lib/api";
import { clearAuthToken, getAuthToken } from "@/lib/auth";
import type { DietType } from "@/types/api";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: { value: DietType; label: string }[] = [
  { value: "veg", label: "Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-Vegetarian" },
];

export default function ProfilePage() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergensInput, setAllergensInput] = useState("");
  const [budget, setBudget] = useState("500");

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    async function load() {
      try {
        const p = await getProfile();
        if (cancelled) return;
        setEmail(p.email);
        setFullName(p.full_name);
        setCity(p.city || "Bengaluru");
        setDeliveryAddress(p.delivery_address || "");
        setDiet(p.diet);
        setAllergensInput((p.allergens || []).join(", "));
        setBudget(String(p.budget));
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearAuthToken();
          router.replace("/login");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load profile.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (saving) return;
    setError(null);
    setSuccess(null);

    const parsedBudget = Number(budget);
    if (!Number.isFinite(parsedBudget) || parsedBudget <= 0) {
      setError("Budget must be a positive number.");
      return;
    }

    const allergens = allergensInput
      .split(",")
      .map((a) => a.trim())
      .filter(Boolean);

    setSaving(true);
    try {
      const updated = await updateProfile({
        full_name: fullName.trim(),
        city,
        delivery_address: deliveryAddress.trim(),
        diet,
        allergens,
        budget: parsedBudget,
      });
      setAllergensInput((updated.allergens || []).join(", "));
      setBudget(String(updated.budget));
      setSuccess("Profile updated successfully.");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthToken();
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to update profile.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16 text-slate-600">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-orange-600" />
        <span>Loading profile...</span>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl py-4">
      <div className="rounded-2xl border border-orange-100 bg-white p-6 sm:p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-orange-100 text-orange-700">
            <UserIcon className="h-5 w-5" />
          </span>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Your Profile &amp; Guardrails</h1>
            <p className="text-sm text-slate-600">
              These dietary and allergen settings are enforced on the server.
            </p>
          </div>
        </div>

        {error && (
          <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}
        {success && (
          <div role="status" className="mb-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-700">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="prof-email" className="block text-sm font-medium text-slate-700">
                Email (read-only)
              </label>
              <input
                id="prof-email"
                type="email"
                value={email}
                readOnly
                disabled
                className="mt-1 block w-full rounded-lg border border-slate-200 bg-slate-100 px-3.5 py-2 text-sm text-slate-600"
              />
            </div>

            <div>
              <label htmlFor="prof-name" className="block text-sm font-medium text-slate-700">
                Full name
              </label>
              <input
                id="prof-name"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none focus:ring-2 focus:ring-orange-500/20"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="prof-city" className="block text-sm font-medium text-slate-700">
                City
              </label>
              <select
                id="prof-city"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none focus:ring-2 focus:ring-orange-500/20"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="prof-diet" className="block text-sm font-medium text-slate-700">
                Dietary preference
              </label>
              <select
                id="prof-diet"
                value={diet}
                onChange={(e) => setDiet(e.target.value as DietType)}
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none focus:ring-2 focus:ring-orange-500/20"
              >
                {DIETS.map((d) => (
                  <option key={d.value} value={d.value}>
                    {d.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="prof-budget" className="block text-sm font-medium text-slate-700">
                Default budget (₹)
              </label>
              <input
                id="prof-budget"
                type="number"
                min="1"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none focus:ring-2 focus:ring-orange-500/20"
              />
            </div>
          </div>

          <div>
            <label htmlFor="prof-allergens" className="block text-sm font-medium text-slate-700">
              Allergens (comma-separated)
            </label>
            <input
              id="prof-allergens"
              type="text"
              value={allergensInput}
              onChange={(e) => setAllergensInput(e.target.value)}
              placeholder="e.g. peanut, dairy"
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none focus:ring-2 focus:ring-orange-500/20"
            />
          </div>

          <div>
            <label htmlFor="prof-address" className="block text-sm font-medium text-slate-700">
              Delivery address
            </label>
            <input
              id="prof-address"
              type="text"
              value={deliveryAddress}
              onChange={(e) => setDeliveryAddress(e.target.value)}
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-orange-500 focus:outline-none focus:ring-2 focus:ring-orange-500/20"
            />
          </div>

          <button
            type="submit"
            disabled={saving}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-orange-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-orange-700 disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
          >
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
            <span>{saving ? "Saving..." : "Save profile"}</span>
          </button>
        </form>
      </div>
    </div>
  );
}
