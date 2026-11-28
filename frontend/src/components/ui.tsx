import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { apiUrl } from "../api";
import { categoryLabel, kcal } from "../format";
import type { Meal } from "../types";
import {
  AlertIcon,
  BookIcon,
  CameraIcon,
  CheckIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  HomeIcon,
  ImageIcon,
  InfoIcon,
  UserIcon,
} from "./icons";

// ---------------------------------------------------------------- notices

export function Notice({ kind = "info", children }: { kind?: "info" | "warning" | "error"; children: ReactNode }) {
  const Icon = kind === "info" ? InfoIcon : AlertIcon;
  return (
    <div className={`notice notice-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon size={18} />
      <div>{children}</div>
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="spinner-wrap" role="status" aria-live="polite">
      <span className="spinner" />
      {label && <span>{label}</span>}
    </div>
  );
}

// ---------------------------------------------------------------- toasts

interface ToastState {
  id: number;
  message: string;
}

const ToastContext = createContext<(message: string) => void>(() => undefined);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<ToastState | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((message: string) => {
    window.clearTimeout(timer.current);
    setToast({ id: Date.now(), message });
    timer.current = window.setTimeout(() => setToast(null), 3000);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      {toast && (
        <div className="toast" key={toast.id} role="status">
          <CheckIcon size={18} />
          {toast.message}
        </div>
      )}
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

// ---------------------------------------------------------------- navigation

const TABS = [
  { route: "/", label: "Accueil", Icon: HomeIcon },
  { route: "/scan", label: "Scanner", Icon: CameraIcon },
  { route: "/journal", label: "Journal", Icon: BookIcon },
  { route: "/profile", label: "Profil", Icon: UserIcon },
];

export function BottomNav({ route }: { route: string }) {
  const active = (tab: string) =>
    tab === "/" ? route === "/" : route.startsWith(tab) || (tab === "/journal" && route.startsWith("/meal"));
  return (
    <nav className="bottom-nav" aria-label="Navigation principale">
      {TABS.map(({ route: tab, label, Icon }) => (
        <a key={tab} href={`#${tab}`} className={active(tab) ? "active" : ""} aria-current={active(tab) ? "page" : undefined}>
          <span className={tab === "/scan" ? "nav-icon scan" : "nav-icon"}>
            <Icon size={tab === "/scan" ? 24 : 22} />
          </span>
          <span>{label}</span>
        </a>
      ))}
    </nav>
  );
}

export function PageHeader({ title, subtitle, back }: { title: string; subtitle?: string; back?: () => void }) {
  return (
    <header className="page-header">
      {back && (
        <button className="icon-button" onClick={back} aria-label="Retour">
          <ChevronLeftIcon />
        </button>
      )}
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </div>
    </header>
  );
}

export function DateNav({ day, label, onChange }: { day: string; label: string; onChange: (delta: number | string) => void }) {
  return (
    <div className="date-nav">
      <button className="icon-button" onClick={() => onChange(-1)} aria-label="Jour précédent">
        <ChevronLeftIcon />
      </button>
      <label className="date-label">
        <span>{label}</span>
        <input
          type="date"
          value={day}
          onChange={(e) => e.target.value && onChange(e.target.value)}
          aria-label="Choisir une date"
        />
      </label>
      <button className="icon-button" onClick={() => onChange(1)} aria-label="Jour suivant">
        <ChevronRightIcon />
      </button>
    </div>
  );
}

// ---------------------------------------------------------------- meals

export function MealCard({ meal }: { meal: Meal }) {
  return (
    <a className="meal-card" href={`#/meal/${meal.id}`}>
      {meal.image_url ? (
        <img src={apiUrl(meal.image_url)} alt="" loading="lazy" />
      ) : (
        <span className="meal-placeholder">
          <ImageIcon />
        </span>
      )}
      <span className="meal-info">
        <strong>{meal.name}</strong>
        <span className="muted">
          {categoryLabel(meal.category)} · {meal.time.replace(":", " h ")}
        </span>
      </span>
      <span className="meal-kcal">
        {kcal(meal.totals.kcal)}
        <small>kcal</small>
      </span>
    </a>
  );
}
