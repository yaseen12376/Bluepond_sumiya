import { Component, computed, inject } from "@angular/core";
import { LucideMonitor, LucideMoon, LucideSun } from "@lucide/angular";
import { Theme, type ThemePref } from "../core/theme";
import { cx } from "../ui/cx";

/* The theme controls of frontend/src/theme.tsx (the state is core/theme.ts). */

/** Header button: the current theme's icon; a click switches between light and Midnight (React <ThemeToggle>). */
@Component({
  selector: "button[uiThemeToggle]",
  imports: [LucideSun, LucideMoon],
  host: {
    type: "button",
    "(click)": "theme.toggle()",
    "[attr.aria-label]": "label()",
    "[attr.title]": "label()",
    class:
      "press relative inline-flex size-8 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent",
  },
  template: `
    <svg lucideSun [class]="dark() ? 'theme-ico size-[17px] is-off' : 'theme-ico size-[17px]'" aria-hidden="true"></svg>
    <svg lucideMoon [class]="dark() ? 'theme-ico absolute size-[17px]' : 'theme-ico absolute size-[17px] is-off'" aria-hidden="true"></svg>
  `,
})
export class ThemeToggle {
  protected readonly theme = inject(Theme);
  protected readonly dark = computed(() => this.theme.mode() === "dark");
  protected readonly label = computed(() => (this.dark() ? "Switch to the light theme" : "Switch to Midnight, the dark theme"));
}

/** Light · Midnight · System, for the account menu (React <ThemeChoice>). */
@Component({
  selector: "ui-theme-choice",
  imports: [LucideSun, LucideMoon, LucideMonitor],
  host: { role: "radiogroup", "aria-label": "Theme", class: "grid grid-cols-3 gap-0.5 rounded-lg bg-surface-3 p-[3px] ring-1 ring-line ring-inset" },
  template: `
    @for (c of choices; track c.v) {
      <button type="button" role="radio" [attr.aria-checked]="theme.pref() === c.v" (click)="theme.setPref(c.v)" [class]="cls(theme.pref() === c.v)">
        @switch (c.v) {
          @case ("light") {<svg lucideSun class="size-3.5" aria-hidden="true"></svg>}
          @case ("dark") {<svg lucideMoon class="size-3.5" aria-hidden="true"></svg>}
          @default {<svg lucideMonitor class="size-3.5" aria-hidden="true"></svg>}
        }
        {{ c.label }}
      </button>
    }
  `,
})
export class ThemeChoice {
  protected readonly theme = inject(Theme);
  protected readonly choices: { v: ThemePref; label: string }[] = [
    { v: "light", label: "Light" },
    { v: "dark", label: "Midnight" },
    { v: "system", label: "System" },
  ];
  protected cls(on: boolean) {
    return cx(
      "flex items-center justify-center gap-1 rounded-md py-1 text-[12px] font-medium transition-[color,background-color,box-shadow] duration-150",
      "focus-visible:outline-2 focus-visible:outline-accent",
      on ? "bg-surface text-fg shadow-[0_0_0_1px_var(--bd),0_1px_2px_rgb(14_20_32/0.08)]" : "text-fg-3 hover:text-fg",
    );
  }
}
