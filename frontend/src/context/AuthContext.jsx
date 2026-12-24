import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import axios from "axios";

// Login state lives on the server (HttpOnly session cookie set by
// POST /api/auth/login after the reCAPTCHA check). The browser asks
// GET /api/auth/me who is signed in.
const BASE = import.meta.env.VITE_BASE_URL ?? "";

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const { data } = await axios.get(`${BASE}/api/auth/me`, {
        withCredentials: true,
      });
      setIsAuthenticated(!!data.authenticated);
      setUser(data.user ?? null);
    } catch {
      setIsAuthenticated(false);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // The session can end while a page is open (it expires, or the server restarts
  // with a new SESSION_SECRET). Any data request then comes back 401: treat that
  // as "signed out" and the route guard sends the visitor to the login page.
  useEffect(() => {
    const id = axios.interceptors.response.use(
      (response) => response,
      (error) => {
        const url = String(error?.config?.url ?? "");
        if (
          error?.response?.status === 401 &&
          url.includes("/api/") &&
          !url.includes("/api/auth/")
        ) {
          setIsAuthenticated(false);
          setUser(null);
        }
        return Promise.reject(error);
      }
    );
    return () => axios.interceptors.response.eject(id);
  }, []);

  // Coming back to a tab that stayed open for a long time: check the session again.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible") refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [refresh]);

  const logout = useCallback(async () => {
    try {
      await axios.post(`${BASE}/api/auth/logout`, null, {
        withCredentials: true,
      });
    } finally {
      setIsAuthenticated(false);
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({ isAuthenticated, setIsAuthenticated, user, loading, refresh, logout }),
    [isAuthenticated, user, loading, refresh, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

// Hook to use the authentication context
export const useAuth = () => useContext(AuthContext);
