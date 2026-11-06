import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "./api";
import type { User } from "./types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  can: (perm: string) => boolean;
}

const Ctx = createContext<AuthState | null>(null);

async function fetchMe(): Promise<User | null> {
  try {
    return await api.get<User>("/api/auth/me");
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: fetchMe, staleTime: Infinity, retry: false });

  useEffect(() => {
    const onExpired = () => qc.setQueryData(["me"], null);
    window.addEventListener("auth:expired", onExpired);
    return () => window.removeEventListener("auth:expired", onExpired);
  }, [qc]);

  const dropOthers = useCallback(() => qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" }), [qc]);

  const login = useCallback(
    async (username: string, password: string) => {
      const u = await api.post<User>("/api/auth/login", { username, password });
      dropOthers();
      qc.setQueryData(["me"], u);
      return u;
    },
    [qc, dropOthers],
  );

  const logout = useCallback(async () => {
    try {
      await api.post("/api/auth/logout");
    } finally {
      dropOthers();
      qc.setQueryData(["me"], null);
    }
  }, [qc, dropOthers]);

  const user = me.data ?? null;
  const value = useMemo<AuthState>(
    () => ({ user, loading: me.isPending, login, logout, can: (p: string) => !!user?.perms.includes(p) }),
    [user, me.isPending, login, logout],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("AuthProvider missing");
  return v;
}

/** The signed-in user; only call inside protected routes. */
export function useUser(): User {
  const { user } = useAuth();
  if (!user) throw new Error("Not signed in");
  return user;
}
