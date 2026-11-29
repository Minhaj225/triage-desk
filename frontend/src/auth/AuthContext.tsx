import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { api, clearToken, getToken, setToken, UNAUTHORIZED_EVENT } from "../api/client";
import type { User } from "../api/types";
import { AuthContext } from "./context";

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setIsLoading(false);
      return;
    }
    const controller = new AbortController();
    api
      .me(controller.signal)
      .then((me) => setUser(me))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        clearToken();
        setUser(null);
      })
      .finally(() => setIsLoading(false));
    return () => controller.abort();
  }, []);

  useEffect(() => {
    function handleUnauthorized() {
      setUser(null);
      queryClient.clear();
    }
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, [queryClient]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      const response = await api.login(email, password);
      setToken(response.access_token);
      try {
        const me = await api.me();
        setUser(me);
        queryClient.clear();
        return me;
      } catch (error) {
        clearToken();
        setUser(null);
        throw error;
      }
    },
    [queryClient],
  );

  const signOut = useCallback(() => {
    clearToken();
    setUser(null);
    queryClient.clear();
  }, [queryClient]);

  const value = useMemo(
    () => ({ user, isLoading, signIn, signOut }),
    [user, isLoading, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
