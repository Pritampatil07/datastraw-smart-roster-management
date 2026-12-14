import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

type MonthValue = { year: number; month: number };

const MonthContext = createContext<{
  year: number;
  month: number;
  label: string;
  shift: (delta: number) => void;
} | null>(null);

export function MonthProvider({ children }: { children: ReactNode }) {
  const [value, setValue] = useState<MonthValue>(() => {
    const stored = localStorage.getItem("sr-month");
    if (stored) {
      try {
        return JSON.parse(stored) as MonthValue;
      } catch {
        /* use the current month */
      }
    }
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth() + 1 };
  });

  const api = useMemo(() => {
    const label = new Date(value.year, value.month - 1, 1).toLocaleString("en-GB", { month: "long", year: "numeric" });
    return {
      ...value,
      label,
      shift: (delta: number) => {
        const next = new Date(value.year, value.month - 1 + delta, 1);
        const updated = { year: next.getFullYear(), month: next.getMonth() + 1 };
        localStorage.setItem("sr-month", JSON.stringify(updated));
        setValue(updated);
      },
    };
  }, [value]);

  return <MonthContext.Provider value={api}>{children}</MonthContext.Provider>;
}

export function useMonth() {
  const value = useContext(MonthContext);
  if (!value) throw new Error("MonthProvider is missing");
  return value;
}
