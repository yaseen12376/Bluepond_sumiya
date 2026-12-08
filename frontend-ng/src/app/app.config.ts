import { ApplicationConfig, provideBrowserGlobalErrorListeners, provideZonelessChangeDetection } from "@angular/core";
import { provideRouter, withComponentInputBinding } from "@angular/router";
import { provideTanStackQuery, QueryClient } from "@tanstack/angular-query";
import { routes } from "./app.routes";
import { ApiError } from "./lib/api";

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideZonelessChangeDetection(),
    // the prototype swaps pages without a transition
    provideRouter(routes, withComponentInputBinding()),
    // the same defaults as frontend/src/main.tsx
    provideTanStackQuery(
      () =>
        new QueryClient({
          defaultOptions: {
            queries: {
              retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 2,
              refetchOnWindowFocus: false,
              staleTime: 5_000,
            },
          },
        }),
    ),
  ],
};
