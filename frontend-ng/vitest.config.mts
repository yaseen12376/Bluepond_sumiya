import { defineConfig } from "vitest/config";

// Unit tests for the framework-free modules and the signal-based services (no DOM: jsdom is not installed).
// Angular's JIT compiler is loaded in the setup file, so @Injectable services can be created through an Injector.
export default defineConfig({
  test: {
    environment: "node",
    globals: true,
    include: ["src/**/*.spec.ts"],
    setupFiles: ["src/test-setup.ts"],
  },
});
