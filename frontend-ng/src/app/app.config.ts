import { ApplicationConfig, provideBrowserGlobalErrorListeners, provideZonelessChangeDetection } from "@angular/core";
import { provideRouter, withComponentInputBinding, withViewTransitions } from "@angular/router";
import { provideTanStackQuery, QueryClient } from "@tanstack/angular-query";
import { routes } from "./app.routes";
import { pageTransition } from "./core/transitions";
import { ApiError } from "./lib/api";

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideZonelessChangeDetection(),
    // React Router + <ViewTransition key={section}>: a cross-fade between sections, none between a claim's own tabs
    provideRouter(routes, withComponentInputBinding(), withViewTransitions({ skipInitialTransition: true, onViewTransitionCreated: pageTransition })),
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
