import { create } from "zustand";
import type { PortfolioItem } from "../types";

import { API_BASE as API } from "../config";

interface PortfolioStore {
  items: PortfolioItem[];
  loading: boolean;
  fetch: () => Promise<void>;
  add: (ticker: string, quantity?: number, avg_price?: number, currency?: string) => Promise<void>;
  remove: (ticker: string) => Promise<void>;
}

export const usePortfolioStore = create<PortfolioStore>((set, get) => ({
  items: [],
  loading: false,

  fetch: async () => {
    set({ loading: true });
    try {
      const r = await globalThis.fetch(`${API}/api/portfolio`, { credentials: "include" });
      set({ items: await r.json() });
    } finally {
      set({ loading: false });
    }
  },

  add: async (ticker, quantity = 0, avg_price = 0, currency = "USD") => {
    await globalThis.fetch(`${API}/api/portfolio`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticker: ticker.toUpperCase(), quantity, avg_price, currency }),
    });
    get().fetch();
  },

  remove: async (ticker) => {
    await globalThis.fetch(`${API}/api/portfolio/${ticker}`, { method: "DELETE", credentials: "include" });
    set(s => ({ items: s.items.filter(i => i.ticker !== ticker) }));
  },
}));
