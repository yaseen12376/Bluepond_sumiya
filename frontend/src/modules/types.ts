/** modules-v1 (6 Dec 2026): Admin > Modules, backend/app/modules/registry.py. */

/** Where a switch's value comes from, first match wins. */
export type ModuleSource = "server" | "module off" | "admin" | ".env" | "default";

export interface ModulePartT {
  key: string;
  label: string;
  about: string;
  value: string;
  source: ModuleSource;
  /** The first is the off value. */
  choices: string[];
  default: string;
  env_file: string | null;
  saved: string | null;
  note: string;
  proof: "" | "passed" | "trial" | "failed";
  /** Read once at startup: a change applies at the next restart. */
  restart: boolean;
  /** Set where the server is started: not changeable here. */
  locked: boolean;
}

export interface ModuleT {
  key: string;
  /** The module's own switch, e.g. MODULE_PHOTOS. */
  switch: string;
  label: string;
  about: string;
  screens: string;
  value: "on" | "off";
  source: ModuleSource;
  saved: string | null;
  locked: boolean;
  on_parts: number;
  parts: ModulePartT[];
}

export interface ModulesViewT {
  version: string;
  modules: ModuleT[];
  change?: { key: string; before: string; after: string; source: ModuleSource };
  changed?: string[];
}

/** For any signed-in screen: which modules are on and each switch's value. */
export interface ModulesStateT {
  version: string;
  modules: Record<string, boolean>;
  parts: Record<string, string>;
}
