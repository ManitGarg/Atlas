import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import {
  apiFetch,
  clearTokens,
  getAccessToken,
  getRefreshToken,
  registerAuthFailureHandler,
  setTokens,
} from "../lib/api";
import type { TokenResponse, UserResponse } from "../types/api";

interface AuthContextValue {
  user: UserResponse | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  clearAuth: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const clearAuth = useCallback(() => {
    clearTokens();
    setUser(null);
  }, []);

  const refreshProfile = useCallback(async () => {
    const me = await apiFetch<UserResponse>("/api/v1/users/me");
    setUser(me);
  }, []);

  useEffect(() => {
    registerAuthFailureHandler(() => {
      setUser(null);
    });

    (async () => {
      if (!getAccessToken() && !getRefreshToken()) {
        setIsLoading(false);
        return;
      }
      try {
        await refreshProfile();
      } catch {
        clearAuth();
      } finally {
        setIsLoading(false);
      }
    })();
  }, [clearAuth, refreshProfile]);

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await apiFetch<TokenResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
        skipAuth: true,
      });
      setTokens(tokens);
      await refreshProfile();
    },
    [refreshProfile]
  );

  const register = useCallback(
    async (fullName: string, email: string, password: string) => {
      await apiFetch<UserResponse>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName, email, password }),
        skipAuth: true,
      });
      await login(email, password);
    },
    [login]
  );

  const logout = useCallback(async () => {
    const rt = getRefreshToken();
    try {
      if (rt) {
        await apiFetch<void>("/api/v1/auth/logout", {
          method: "POST",
          body: JSON.stringify({ refresh_token: rt }),
          skipAuth: true,
        });
      }
    } catch {
      // Clear local session regardless of network errors during logout.
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: user !== null,
        login,
        register,
        logout,
        refreshProfile,
        clearAuth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
