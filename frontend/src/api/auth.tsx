import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { apiRequest, clearSession, getToken, PERSONA_KEY, TOKEN_KEY } from './client';
import type { Me, TokenResponse } from './types';

interface AuthValue {
  token: string | null;
  me: Me | null;
  role: string | null;
  signIn: (persona: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthValue>({
  token: null,
  me: null,
  role: null,
  signIn: async () => undefined,
  signOut: () => undefined,
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getToken());
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    if (!token) {
      setMe(null);
      return;
    }
    let active = true;
    apiRequest<Me>('/v1/me')
      .then((value) => {
        if (active) setMe(value);
      })
      .catch(() => {
        if (active) setMe(null);
      });
    return () => {
      active = false;
    };
  }, [token]);

  const signIn = useCallback(async (persona: string) => {
    const res = await apiRequest<TokenResponse>('/v1/auth/dev-token', {
      method: 'POST',
      body: { persona },
      redirectOn401: false,
    });
    sessionStorage.setItem(TOKEN_KEY, res.access_token);
    sessionStorage.setItem(PERSONA_KEY, JSON.stringify(res.persona));
    setToken(res.access_token);
  }, []);

  const signOut = useCallback(() => {
    clearSession();
    setToken(null);
    setMe(null);
  }, []);

  const value = useMemo<AuthValue>(
    () => ({ token, me, role: me?.role ?? null, signIn, signOut }),
    [token, me, signIn, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  return useContext(AuthContext);
}
