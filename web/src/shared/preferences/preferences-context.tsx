"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type UiTheme = "light" | "dark";
export type UiFontScale = "normal" | "large";

export interface UiPreferences {
  theme: UiTheme;
  fontScale: UiFontScale;
  soundEnabled: boolean;
}

interface PreferencesContextValue extends UiPreferences {
  setTheme: (theme: UiTheme) => void;
  setFontScale: (scale: UiFontScale) => void;
  setSoundEnabled: (enabled: boolean) => void;
  resetPreferences: () => void;
}

const STORAGE_KEY = "mathcdt:ui-preferences";
const DEFAULT_PREFERENCES: UiPreferences = {
  theme: "light",
  fontScale: "normal",
  soundEnabled: false,
};

const PreferencesContext = createContext<PreferencesContextValue | null>(null);

function readStoredPreferences(): UiPreferences {
  if (typeof window === "undefined") return DEFAULT_PREFERENCES;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    const parsed = JSON.parse(raw) as Partial<UiPreferences>;
    return {
      theme: parsed.theme === "dark" ? "dark" : "light",
      fontScale: parsed.fontScale === "large" ? "large" : "normal",
      soundEnabled: Boolean(parsed.soundEnabled),
    };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [prefs, setPrefs] = useState<UiPreferences>(DEFAULT_PREFERENCES);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setPrefs(readStoredPreferences());
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated || typeof document === "undefined") return;
    const root = document.documentElement;
    if (prefs.theme === "dark") root.dataset.theme = "dark";
    else delete root.dataset.theme;
    if (prefs.fontScale === "large") root.dataset.fontScale = "large";
    else delete root.dataset.fontScale;
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
    } catch {
      // Ignore storage quota/private mode errors.
    }
  }, [prefs, hydrated]);

  const setTheme = useCallback((theme: UiTheme) => setPrefs((prev) => ({ ...prev, theme })), []);
  const setFontScale = useCallback((fontScale: UiFontScale) => setPrefs((prev) => ({ ...prev, fontScale })), []);
  const setSoundEnabled = useCallback((soundEnabled: boolean) => setPrefs((prev) => ({ ...prev, soundEnabled })), []);
  const resetPreferences = useCallback(() => setPrefs(DEFAULT_PREFERENCES), []);

  const value = useMemo(
    () => ({ ...prefs, setTheme, setFontScale, setSoundEnabled, resetPreferences }),
    [prefs, setTheme, setFontScale, setSoundEnabled, resetPreferences],
  );

  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>;
}

export function usePreferences(): PreferencesContextValue {
  const ctx = useContext(PreferencesContext);
  if (!ctx) throw new Error("usePreferences must be used inside PreferencesProvider");
  return ctx;
}
