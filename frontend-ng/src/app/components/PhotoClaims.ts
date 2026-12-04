import { booleanAttribute, Component, computed, input, output, signal } from "@angular/core";
import { RouterLink } from "@angular/router";
import { injectMutation } from "@tanstack/angular-query";
import {
  LucideBan,
  LucideCheck,
  LucideChevronDown,
  LucideCopy,
  LucideFocus,
  LucideLayers,
  LucideLoaderCircle,
  LucideQuote,
  LucideRefreshCw,
  LucideRotateCcw,
} from "@lucide/angular";
import { errText, toast } from "../core/toast";
import { injectPhotoEvidence, injectRefreshClaim, injectReview } from "../hooks";
import { api } from "../lib/api";
import type { PhotoClaimT, PhotoEvidenceT, PhotoSetT, PhotoVerdict, Ref } from "../lib/types";
import { btnClass, cx, type Tone } from "../ui/cx";
import { UI } from "../ui/index";
import { SourceButton } from "./Evidence";
import { ReviewPill } from "./review";

/* frontend/src/components/PhotoClaims.tsx */

/** Verdict words: what the photo shows against what a text says. Prompts for review, never findings. A fit is a
 *  model's reading, never a confirmation (1 Dec 2026): on the held-out photos, 21 of the 109 statements the live check
 *  read as fitting were wrong. Both fits ("Seems to match", "Nothing seen") are blue, the colour of information, not
 *  the green of a person's decision ("teal" is drawn green, ui.tsx TONES). */
const FIT_HINT =
  "The model read the photo as showing what the text says. Not a confirmation: in testing, about 1 in 5 statements it read as fitting were wrong. Look at the photo before relying on it.";
export const VERDICT: Record<PhotoVerdict, { tone: Tone; label: string; hint: string }> = {
  supported: { tone: "blue", label: "Seems to match", hint: FIT_HINT },
  partly_supported: { tone: "amber", label: "Partly", hint: "The photo shows part of what the text says, or less of it." },
  not_supported: {
    tone: "orange",
    label: "Photo differs",
    hint: "The photo differs from what the text says. A prompt for a person to look, not a finding.",
  },
  cannot_tell: { tone: "slate", label: "Can't tell", hint: "The photo cannot settle it: too small, too far, too dark or the answers are not clear." },
  consistent: {
    tone: "blue",
    label: "Nothing seen",
    hint: "The text says something is not there, and the part is in view with none of it seen. Not a confirmation.",
  },
  not_in_photo: { tone: "slate", label: "Not in this photo", hint: "The part the text names is not in view in this photo." },
  not_checked: {
    tone: "slate",
    label: "Not checkable",
    hint: "Not a thing a photo can show (a cause, a date, a measurement, who did what), or the text could not be read with certainty.",
  },
};
const ORDER: PhotoVerdict[] = ["not_supported", "partly_supported", "cannot_tell", "not_in_photo", "supported", "consistent", "not_checked"];

/** The refs of a claim, or its text's own place when the claim carries none. */
const refsOf = (c: PhotoClaimT): Ref[] =>
  c.refs?.length
    ? c.refs
    : c.source.document_id && c.source.page
      ? [{ document_id: c.source.document_id, page: c.source.page, lines: c.source.lines, bbox: c.source.bbox }]
      : [];

/** The region of a claim is lit when the lit box is its own. */
const isLit = (lit: number[] | null, c: PhotoClaimT) => !!lit && !!c.box && lit.join() === c.box.join();

/** The photo's verdict chip (React VerdictPill): <ui-verdict-pill [v]="c.verdict" boxClass="shrink-0" />. React's
 * `className` is `boxClass`, on the span that carries the hint. Host: display: contents. */
@Component({
  selector: "ui-verdict-pill",
  imports: [UI],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!v()) {
      <span uiPill tone="slate">Not checked</span>
    } @else {
      <span [attr.title]="m().hint" [class]="boxClass()"><span uiPill [tone]="m().tone" dot>{{ m().label }}</span></span>
    }
  `,
})
export class VerdictPill {
  readonly v = input.required<PhotoVerdict | null>();
  readonly boxClass = input<string>();
  protected readonly m = computed(() => VERDICT[this.v() ?? "not_checked"]);
}

/** How many statements got each verdict. <ui-photo-counts [p]="p" /> (only when `shown` is not empty: see PhotoClaims). */
@Component({
  selector: "ui-photo-counts",
  imports: [UI],
  host: { class: "flex flex-wrap gap-1" },
  template: `
    @for (v of shown(); track v) {
      <span [attr.title]="VERDICT[v].hint">
        <span uiPill [tone]="VERDICT[v].tone"><span class="tabular">{{ p().counts[v] }}</span> {{ VERDICT[v].label.toLowerCase() }}</span>
      </span>
    }
  `,
})
export class PhotoCounts {
  readonly p = input.required<PhotoEvidenceT>();
  protected readonly VERDICT = VERDICT;
  protected readonly shown = computed(() => ORDER.filter((v) => (this.p().counts[v] ?? 0) > 0));
}

/** One claim of a photo's texts, text against photo (photo-v4). <li uiClaimRow [c]="c" [i]="i" [lit]="lit" (light)="…"> */
@Component({
  selector: "li[uiClaimRow]",
  imports: [UI, VerdictPill, SourceButton, ReviewPill, LucideFocus, LucideQuote],
  host: {
    "[attr.tabindex]": "c().box ? 0 : -1",
    "(mouseenter)": "on()",
    "(mouseleave)": "off()",
    "(focusin)": "on()",
    "(focusout)": "off()",
    "[style.--i]": "ix()",
    "[class]": "cls()",
  },
  template: `
    <div class="flex items-start justify-between gap-2">
      <div class="min-w-0 text-[12px] font-medium text-fg-2">
        {{ c().component_label ?? "Damage" }}@if (c().box) {
          <span class="ml-1.5 inline-flex items-center gap-0.5 font-normal text-fg-3" title="Hover to see the region on the photo">
            <svg lucideFocus class="size-3" aria-hidden="true"></svg> on the photo
          </span>
        }
      </div>
      <ui-verdict-pill [v]="c().verdict" boxClass="shrink-0" />
    </div>
    <dl class="mt-1.5 space-y-1.5 text-sm">
      <div>
        <dt class="text-[11.5px] text-fg-3">Text says</dt>
        <dd class="font-medium text-fg">{{ c().asserted_text }}</dd>
        @if (c().quote) {
          <dd class="mt-0.5 flex items-start gap-1 text-xs text-fg-3 italic">
            <svg lucideQuote class="mt-0.5 size-3 shrink-0 opacity-60" aria-hidden="true"></svg>
            <span class="line-clamp-2">{{ c().quote }}</span>
          </dd>
        }
      </div>
      <div>
        <dt class="text-[11.5px] text-fg-3">Photo shows</dt>
        <dd class="text-fg">{{ c().observed || "—" }}</dd>
        @if (c().why) {<dd class="mt-0.5 text-xs text-fg-2">{{ c().why }}</dd>}
      </div>
    </dl>
    <div class="mt-2 flex flex-wrap items-center gap-2">
      <ui-source-button
        [refs]="refs()"
        [title]="c().source.document_name ?? 'Text'"
        [value]="c().quote ?? c().asserted_text"
        [label]="c().source.document_name ?? undefined"
      />
      @if (c().needs_review) {<ui-review-pill [status]="c().review_status" needs />}
    </div>
  `,
})
export class ClaimRow {
  readonly c = input.required<PhotoClaimT>();
  readonly i = input.required<number>();
  readonly lit = input.required<boolean>();
  readonly light = output<number[] | null>();
  protected readonly ix = computed(() => Math.min(this.i(), 8));
  protected readonly refs = computed(() => refsOf(this.c()));
  protected readonly cls = computed(() =>
    cx(
      "reveal rounded-lg px-3 py-2.5 transition-[box-shadow,background-color] duration-200 outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]",
      this.lit()
        ? "bg-accent-soft shadow-[0_0_0_1px_color-mix(in_oklab,var(--ac)_30%,transparent)]"
        : "bg-surface shadow-[0_0_0_1px_var(--bd)] hover:shadow-[0_0_0_1px_var(--bd2)]",
    ),
  );
  protected on() {
    this.light.emit(this.c().box ?? null);
  }
  protected off() {
    this.light.emit(null);
  }
}

/* ---------- claims-v2 (mode "v5", 28 Nov 2026): the answer first, flagged statements open with their proof ---------- */

const MAX_OPEN = 3;
const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);
/** "P21" -> "21" for a sentence; other prefixes keep theirs. */
const keyText = (k: string) => (/^P\d+$/.test(k) ? k.slice(1) : k);
const listText = (ks: string[]) => (ks.length > 1 ? `${ks.slice(0, -1).join(", ")} and ${ks[ks.length - 1]}` : ks.join(""));
const whereText = (c: PhotoClaimT) => [c.source.document_name, c.source.page ? `p. ${c.source.page}` : null].filter(Boolean).join(" · ");
const SET_TONE: Record<string, Tone> = { set_supported: "blue", set_not_supported: "orange", set_cannot_tell: "slate", set_pending: "slate" };
/** The server's set label for a fit says "The photos show it" (vision/claim_check.py, kept as tested): softened here. */
const SET_LABEL: Record<string, string> = { set_supported: "The photos seem to match" };

/** The answers a verdict rests on: questions built by code, never carrying the file's words. Renders nothing for a
 * claim without proof. <ui-photo-proof [c]="c" /> (host: display: contents). */
@Component({
  selector: "ui-photo-proof",
  host: { class: "contents" },
  template: `
    @if (c().proof?.length) {
      <div class="mt-2 rounded-md bg-surface-2 px-2.5 py-2 text-xs shadow-[0_0_0_1px_var(--bd)]">
        <div class="mb-1 font-medium text-fg-2">Asked without the file's words</div>
        <ul class="space-y-0.5">
          @for (x of c().proof!; track $index) {
            <li class="flex items-baseline justify-between gap-3">
              <span class="min-w-0 text-fg-2">{{ x.q }}</span>
              <span class="shrink-0 font-medium text-fg tabular">
                {{ x.a }}@if (x.p != null) {<span class="ml-1 font-normal text-fg-3">{{ x.p.toFixed(2) }}</span>}
              </span>
            </li>
          }
        </ul>
      </div>
    }
  `,
})
export class Proof {
  readonly c = input.required<PhotoClaimT>();
}

/** A statement the photo differs from: the quote and its source, what was seen, the proof, and the review buttons. */
@Component({
  selector: "li[uiFlagRow]",
  imports: [UI, VerdictPill, SourceButton, ReviewPill, Proof, LucideFocus, LucideQuote, LucideCheck, LucideBan, LucideRotateCcw],
  host: {
    tabindex: "0",
    "(mouseenter)": "on()",
    "(mouseleave)": "off()",
    "(focusin)": "on()",
    "(focusout)": "off()",
    "[style.--i]": "ix()",
    "[class]": "cls()",
  },
  template: `
    <div class="flex items-start justify-between gap-2">
      <div class="min-w-0 text-[11.5px] text-fg-3">
        {{ where() || "Text" }}@if (c().box) {
          <span class="ml-1.5 inline-flex items-center gap-0.5" title="Hover to see the region on the photo">
            <svg lucideFocus class="size-3" aria-hidden="true"></svg> on the photo
          </span>
        }
      </div>
      <ui-verdict-pill [v]="c().verdict" boxClass="shrink-0" />
    </div>
    <p class="mt-1 flex items-start gap-1 text-sm font-medium text-fg">
      <svg lucideQuote class="mt-1 size-3 shrink-0 opacity-50" aria-hidden="true"></svg>
      <span>{{ c().quote ?? c().asserted_text }}</span>
    </p>
    @if (c().observed) {<p class="mt-1 text-sm text-fg-2">{{ c().observed }}</p>}
    <ui-photo-proof [c]="c()" />
    <div class="mt-2 flex flex-wrap items-center gap-2">
      <ui-source-button
        [refs]="refs()"
        [title]="c().source.document_name ?? 'Text'"
        [value]="c().quote ?? c().asserted_text"
        [label]="c().source.document_name ?? undefined"
      />
      @if (c().review_status === "unreviewed") {
        <button uiButton size="sm" variant="secondary" [loading]="doing('accept')" [disabled]="review.isPending()" (click)="accept()">
          <svg lucideCheck class="size-3.5" aria-hidden="true"></svg> Looks right
        </button>
        <button uiButton size="sm" variant="ghost" [disabled]="review.isPending()" (click)="notIssue.set(true)">
          <svg lucideBan class="size-3.5" aria-hidden="true"></svg> Not an issue
        </button>
      } @else {
        <ui-review-pill [status]="c().review_status" />
        <button uiButton size="sm" variant="ghost" [loading]="doing('reset')" (click)="undo()">
          <svg lucideRotateCcw class="size-3.5" aria-hidden="true"></svg> Undo
        </button>
      }
    </div>
    <ui-reason-modal
      [open]="notIssue()"
      title="Not an issue"
      description="Say why this needs no closer look, for example: the text was read wrongly, or the photo does show it. The check stays in the history and leaves the review queue."
      confirmLabel="Mark not an issue"
      [busy]="review.isPending()"
      [error]="notIssue() ? review.error() : null"
      (close)="notIssue.set(false)"
      (confirm)="reject($event.reason)"
    />
  `,
})
export class FlagRow {
  readonly c = input.required<PhotoClaimT>();
  readonly i = input.required<number>();
  readonly claimId = input.required<string>();
  readonly lit = input.required<boolean>();
  readonly light = output<number[] | null>();

  protected readonly review = injectReview(() => this.claimId());
  protected readonly notIssue = signal(false);
  protected readonly ix = computed(() => Math.min(this.i(), 8));
  protected readonly refs = computed(() => refsOf(this.c()));
  protected readonly where = computed(() => whereText(this.c()));
  protected readonly cls = computed(() =>
    cx(
      "reveal rounded-lg px-3 py-2.5 transition-[box-shadow,background-color] duration-200 outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]",
      this.lit()
        ? "bg-accent-soft shadow-[0_0_0_1px_color-mix(in_oklab,var(--ac)_30%,transparent)]"
        : "bg-surface shadow-[0_0_0_1px_var(--bd)] hover:shadow-[0_0_0_1px_var(--bd2)]",
    ),
  );
  protected doing(a: string) {
    return this.review.isPending() && this.review.variables()?.action === a;
  }
  protected on() {
    this.light.emit(this.c().box ?? null);
  }
  protected off() {
    this.light.emit(null);
  }
  protected accept() {
    this.review.mutate({ id: this.c().output_id, action: "accept" });
  }
  protected undo() {
    this.review.mutate({ id: this.c().output_id, action: "reset" });
  }
  protected reject(reason: string) {
    this.review.mutate({ id: this.c().output_id, action: "reject", reason }, { onSuccess: () => this.notIssue.set(false) });
  }
}

/** A folded statement: what the text says, its chip, and why. */
@Component({
  selector: "li[uiQuietRow]",
  imports: [SourceButton],
  host: {
    "[attr.tabindex]": "c().box ? 0 : -1",
    "(mouseenter)": "on()",
    "(mouseleave)": "off()",
    "(focusin)": "on()",
    "(focusout)": "off()",
    "[class]": "cls()",
  },
  template: `
    <div class="flex items-start justify-between gap-2">
      <span class="min-w-0 text-[12.5px] text-fg">{{ c().quote ?? c().asserted_text }}</span>
      <ui-source-button [refs]="refs()" [title]="c().source.document_name ?? 'Text'" [value]="c().quote ?? c().asserted_text" />
    </div>
    @if (why()) {<div class="mt-0.5 text-fg-3">{{ why() }}</div>}
  `,
})
export class QuietRow {
  readonly c = input.required<PhotoClaimT>();
  readonly lit = input.required<boolean>();
  readonly light = output<number[] | null>();
  protected readonly refs = computed(() => refsOf(this.c()));
  protected readonly why = computed(() => {
    const c = this.c();
    return c.verdict === "not_checked" ? c.why_not || c.why : c.observed || c.why;
  });
  protected readonly cls = computed(() =>
    cx("rounded-md px-2.5 py-2 text-xs outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]", this.lit() ? "bg-accent-soft" : "bg-surface-2"),
  );
  protected on() {
    this.light.emit(this.c().box ?? null);
  }
  protected off() {
    this.light.emit(null);
  }
}

/** One statement about several photos read together. <li uiSetLine [s]="s" [here]="documentId"> */
@Component({
  selector: "li[uiSetLine]",
  imports: [UI, LucideLayers],
  host: { class: "block rounded-md bg-surface-2 px-2.5 py-2 text-xs shadow-[0_0_0_1px_var(--bd)]" },
  template: `
    <div class="flex items-start justify-between gap-2">
      <span class="inline-flex min-w-0 items-center gap-1 font-medium text-fg-2 [overflow-wrap:anywhere]">
        <svg lucideLayers class="size-3.5 shrink-0" aria-hidden="true"></svg> Photos {{ photos() }}
      </span>
      <span class="shrink-0" [attr.title]="s().verdict === 'set_supported' ? FIT_HINT : null">
        <span uiPill [tone]="tone()" dot>{{ label() }}</span>
      </span>
    </div>
    <p class="mt-1 text-[12.5px] text-fg">{{ s().quote ?? s().says }}</p>
    <div class="mt-0.5 text-fg-3">{{ note() }}</div>
  `,
})
export class SetLine {
  readonly s = input.required<PhotoSetT>();
  readonly here = input.required<string>();
  protected readonly FIT_HINT = FIT_HINT;
  protected readonly photos = computed(() => listText(this.s().photos.map(keyText)));
  protected readonly tone = computed(() => SET_TONE[this.s().verdict] ?? "slate");
  protected readonly label = computed(() => SET_LABEL[this.s().verdict] ?? this.s().label);
  protected readonly note = computed(() => {
    const s = this.s();
    const mine = s.per_photo[this.here()] as PhotoVerdict | undefined;
    const together = s.scope !== "each";
    const absent = s.assertion === "absent";
    const how = !together
      ? absent
        ? "Each photo is checked on its own."
        : "Each photo must show it."
      : absent
        ? "Read as a set: one photo that plainly shows what the text says is not there differs from it."
        : "Read as a set: one photo that shows it is enough.";
    // A photo of a set read together is not a flag on its own: its "not_supported" says only what this photo shows.
    const mineText = !mine
      ? ""
      : together && mine === "not_supported"
        ? absent
          ? "it is seen here"
          : "not seen here"
        : (VERDICT[mine]?.label.toLowerCase() ?? mine);
    return `${how}${mineText ? ` This photo: ${mineText}.` : ""}${s.pending.length ? ` Waiting for ${s.pending.length} more ${plural(s.pending.length, "photo", "photos")}.` : ""}`;
  });
}

/** claims-v2: the answer first, then what differs. <section uiPhotoClaimsV5 [claimId] [documentId] [p] [sets] [lit]
 * [checking] (light)="…" (check)="…"> */
@Component({
  selector: "section[uiPhotoClaimsV5]",
  imports: [UI, FlagRow, QuietRow, SetLine, LucideLoaderCircle, LucideRefreshCw, LucideChevronDown],
  host: { class: "block space-y-2.5", "aria-label": "What the texts say against this photo" },
  template: `
    @if (p().job) {
      <div class="flex items-center gap-2 rounded-lg bg-surface-2 px-3 py-2 text-xs text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
        <svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg> {{ p().job === "running" ? "Checking this photo's texts against it" : "Waiting for the local model to check its texts" }}
      </div>
    } @else if (!p().texts.length) {
      <p class="text-[12.5px] text-fg-3">No text on this claim describes this photo yet, so there is nothing to check it against.</p>
    } @else if (p().stale) {
      <p class="text-[12.5px] text-warn">The texts or the photo reading changed since this check.</p>
    } @else if (p().check !== "full") {
      <p class="text-[12.5px] text-fg-3">
        {{ p().texts.length === 1 ? "One text describes" : p().texts.length + " texts describe" }} this photo. Each statement is checked on its own after
        the photo is read.
      </p>
    }

    @if (answer(); as an) {
      <div>
        <p [class]="cx('text-sm font-semibold', an.tone)">{{ an.text }}</p>
        @if (an.sub) {<p class="text-xs text-fg-3">{{ an.sub }}</p>}
      </div>
    }

    @if (canCheck()) {
      <button type="button" [disabled]="checking()" (click)="check.emit()" [class]="checkCls">
        @if (checking()) {<svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg>} @else {<svg lucideRefreshCw class="size-3.5" aria-hidden="true"></svg>}{{ p().stale ? "Check again" : "Check its texts now" }}
      </button>
    }

    @if (flagged().length > 0) {
      <ul class="space-y-2">
        @for (c of more() ? flagged() : flagged().slice(0, MAX_OPEN); track c.output_id; let i = $index) {
          <li uiFlagRow [c]="c" [i]="i" [claimId]="claimId()" [lit]="litOf(c)" (light)="light.emit($event)"></li>
        }
      </ul>
    }
    @if (flagged().length > MAX_OPEN) {
      <button type="button" (click)="more.set(!more())" class="link text-xs">
        {{ more() ? "Show fewer" : "Show " + (flagged().length - MAX_OPEN) + " more that differ" }}
      </button>
    }

    @if (setFlags().length > 0) {
      <ul class="space-y-1.5">
        @for (s of setFlags(); track s.set_key) {
          <li uiSetLine [s]="s" [here]="p().document_id"></li>
        }
      </ul>
    }

    @if (nQuiet() > 0) {
      <button type="button" [attr.aria-expanded]="quiet()" (click)="quiet.set(!quiet())" class="link text-xs">
        {{ quiet() ? "Hide the ones that do not differ" : nQuiet() === 1 ? "Show the one that does not differ" : "Show the ones that do not differ" }}
      </button>
    }

    @if (quiet() && otherSets().length > 0) {
      <ul class="space-y-1.5">
        @for (s of otherSets(); track s.set_key) {
          <li uiSetLine [s]="s" [here]="p().document_id"></li>
        }
      </ul>
    }

    @if (quiet() && chips().length > 0) {
      <div>
        <div class="flex flex-wrap gap-1">
          @for (v of chips(); track v) {
            @let open = chip() === v;
            <button
              type="button"
              [attr.aria-expanded]="open"
              [attr.title]="VERDICT[v].hint"
              (click)="chip.set(open ? null : v)"
              class="rounded-full outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]"
            >
              <span uiPill [tone]="open ? VERDICT[v].tone : 'slate'">
                <span class="tabular">{{ countOf(v) }}</span> {{ VERDICT[v].label.toLowerCase() }}
                <svg lucideChevronDown [class]="cx('ml-0.5 size-3 transition-transform', open && 'rotate-180')" aria-hidden="true"></svg>
              </span>
            </button>
          }
        </div>
        @if (chip(); as cv) {
          <ul class="mt-1.5 space-y-1">
            @for (c of inChip(cv); track c.output_id) {
              <li uiQuietRow [c]="c" [lit]="litOf(c)" (light)="light.emit($event)"></li>
            }
          </ul>
        }
      </div>
    }
  `,
})
export class PhotoClaimsV5 {
  readonly claimId = input.required<string>();
  readonly documentId = input.required<string>();
  readonly p = input.required<PhotoEvidenceT>();
  readonly sets = input.required<PhotoSetT[]>();
  readonly lit = input.required<number[] | null>();
  readonly checking = input(false, { transform: booleanAttribute });
  readonly light = output<number[] | null>();
  readonly check = output<void>();

  protected readonly MAX_OPEN = MAX_OPEN;
  protected readonly VERDICT = VERDICT;
  protected readonly cx = cx;
  protected readonly checkCls = btnClass("secondary", "sm", "w-full justify-center");
  protected readonly chip = signal<PhotoVerdict | null>(null);
  protected readonly more = signal(false);
  // calm review (2 Dec 2026): only what differs shows; the statements that do not (the fits, what the photo cannot
  // settle, the set lines that are not flags) stay one click away, so every reading can still be checked
  protected readonly quiet = signal(false);

  protected litOf(c: PhotoClaimT) {
    return isLit(this.lit(), c);
  }
  private readonly inSet = (c: PhotoClaimT) => !!c.set_key && c.scope !== "each"; // read with the other photos, shown as a set line
  protected readonly flagged = computed(() => this.p().claims.filter((c) => c.flag));
  private readonly rest = computed(() => this.p().claims.filter((c) => !c.flag && !this.inSet(c)));
  private readonly mySets = computed(() => this.sets().filter((s) => s.members.includes(this.p().document_id) || s.members.includes(this.documentId())));
  protected readonly setFlags = computed(() => this.mySets().filter((s) => s.verdict === "set_not_supported" && s.scope !== "each"));
  protected readonly otherSets = computed(() => this.mySets().filter((s) => !this.setFlags().includes(s)));
  // no number on the toggle: it opens set lines and unchecked statements too, which the panel's "n statements checked"
  // does not count, so a number there would read as a contradiction
  protected readonly nQuiet = computed(() => this.rest().length + this.otherSets().length);
  private readonly checkable = computed(() => this.rest().filter((c) => c.verdict !== "not_checked"));
  private readonly fits = computed(() => this.checkable().filter((c) => c.verdict === "supported" || c.verdict === "consistent"));
  protected readonly chips = computed(() => ORDER.filter((v) => this.rest().some((c) => c.verdict === v)));
  protected readonly canCheck = computed(() => {
    const p = this.p();
    return p.texts.length > 0 && !p.job && (p.check !== "full" || p.stale);
  });
  protected countOf(v: PhotoVerdict) {
    return this.rest().filter((c) => c.verdict === v).length;
  }
  protected inChip(v: PhotoVerdict) {
    return this.rest().filter((c) => c.verdict === v);
  }

  protected readonly answer = computed<{ text: string; tone: string; sub?: string } | null>(() => {
    const p = this.p();
    const flagged = this.flagged();
    const checkable = this.checkable();
    const fits = this.fits();
    const nDiff = flagged.length + this.setFlags().length;
    // Statements read with other photos ("Photos 3-5 show ..."): this photo alone neither shows nor contradicts them, so
    // each counts once, as its set's answer (on the set line below). A set none of whose photos could show it is "not
    // checked", like a single statement. Until 1 Dec 2026 a photo with only set statements was headed "no statement".
    const mySets = this.mySets();
    const setsHere = mySets.filter((s) => s.scope !== "each" && s.verdict !== "not_checked");
    const setFits = setsHere.filter((s) => s.verdict === "set_supported").length;
    const setWaits = setsHere.filter((s) => s.verdict === "set_pending").length;
    const setUnsettled = setsHere.length - setFits - setWaits; // set flags are counted in nDiff and answered first
    // (2 Dec 2026: no longer "…, below": the set lines that do not differ are folded with the other quiet statements)
    const setNote = setsHere.length ? `${setsHere.length} more ${plural(setsHere.length, "is", "are")} read with other photos` : "";
    const fitSub = "A model's reading, not a confirmation";

    if (!(p.check === "full" && !p.job)) return null;
    if (nDiff) return { text: `${nDiff} ${plural(nDiff, "statement differs", "statements differ")} from this photo`, tone: "text-warn" };
    if (checkable.length && fits.length === checkable.length)
      return {
        text: checkable.length === 1 ? "The statement seems to match this photo" : `All ${checkable.length} statements seem to match this photo`,
        tone: "text-fg",
        sub: [fitSub, setNote].filter(Boolean).join(" · "),
      };
    if (checkable.length)
      return {
        text: "No statement differs from this photo",
        tone: "text-fg",
        sub: [`${fits.length} ${plural(fits.length, "seems to match", "seem to match")}, ${checkable.length - fits.length} the photo cannot settle`, setNote]
          .filter(Boolean)
          .join(" · "),
      };
    if (setsHere.length && setWaits === setsHere.length)
      return {
        text: setsHere.length === 1 ? "Its statement waits for the other photos in its set" : `Its ${setsHere.length} statements wait for the other photos in their sets`,
        tone: "text-fg-2",
      };
    if (setsHere.length && setFits === setsHere.length)
      return {
        text: setsHere.length === 1 ? "The statement seems to match, read as a set" : `All ${setsHere.length} statements seem to match, read as sets`,
        tone: "text-fg",
        sub: fitSub,
      };
    if (setsHere.length)
      return {
        text: setWaits ? "No statement differs so far" : "No statement differs from this photo",
        tone: "text-fg",
        sub:
          setsHere.length === 1
            ? "Read as a set with other photos: they cannot settle it"
            : `Read as sets with other photos: ${[
                setFits && `${setFits} ${plural(setFits, "seems", "seem")} to match`,
                setUnsettled && `${setUnsettled} the photos cannot settle`,
                setWaits && `${setWaits} ${plural(setWaits, "waits", "wait")} for more photos`,
              ]
                .filter(Boolean)
                .join(", ")}`,
      };
    if (p.claims.length || mySets.length) return { text: "Its texts make no statement a photo could show", tone: "text-fg-2" };
    return null;
  });
}

/** "Same photo as" / "Also printed in": the other places the same picture sits. <ui-photo-copies [p]="p" [claimId]
 * [documentId] /> (call it only when `hasCopies`). */
@Component({
  selector: "ui-photo-copies",
  imports: [RouterLink, LucideCopy],
  host: { class: "block rounded-lg bg-surface-2 px-3 py-2 text-xs text-fg-2 shadow-[0_0_0_1px_var(--bd)]" },
  template: `
    <div class="mb-1 flex items-center gap-1 font-medium text-fg">
      <svg lucideCopy class="size-3.5" aria-hidden="true"></svg> {{ thisIsCopy() ? "Same photo as" : "Also printed in" }}
    </div>
    <ul class="space-y-0.5">
      @if (thisIsCopy()) {
        <li class="truncate">{{ p().filename }}{{ p().where?.filename ? " · " + p().where?.filename + ", p. " + p().where?.page : "" }}</li>
      }
      @for (c of copies(); track c.document_id) {
        <li class="flex min-w-0 items-center gap-1.5">
          <span class="truncate">{{ c.where?.filename ?? c.filename }}</span>
          @if (c.where?.page) {<span class="shrink-0 tabular">p. {{ c.where?.page }}</span>}
          <span class="shrink-0 text-fg-3">· {{ c.how === "same" ? "same picture" : "tighter crop" }}</span>
          @if (c.where?.document_id) {
            <a [routerLink]="['/claims', claimId(), 'documents', c.where?.document_id]" [queryParams]="{ page: c.where?.page ?? 1 }" class="link ml-auto shrink-0">Open</a>
          }
        </li>
      }
    </ul>
  `,
})
export class PhotoCopies {
  readonly p = input.required<PhotoEvidenceT>();
  readonly claimId = input.required<string>();
  readonly documentId = input.required<string>();
  protected readonly copies = computed(() => this.p().copies.filter((c) => c.document_id !== this.documentId()));
  protected readonly thisIsCopy = computed(() => this.p().document_id !== this.documentId());
}

/**
 * "Text says · Photo shows" for one photo: each claim the claim's texts make about it, checked against the photo
 * (described blind first, then asked neutral questions; the code decides the verdict). Hovering a claim lights its
 * region on the photo through `light`.
 * <ui-photo-claims [claimId]="id" [documentId]="photo.document_id" [lit]="lit()" (light)="lit.set($event)" />
 * Host: display: contents (the root is the loading box, a note, or a section, or nothing).
 */
@Component({
  selector: "ui-photo-claims",
  imports: [UI, PhotoCounts, ClaimRow, PhotoClaimsV5, PhotoCopies, LucideLoaderCircle, LucideRefreshCw],
  host: { class: "contents" },
  template: `
    @if (ev.isPending()) {
      <div uiSkeleton class="h-24"></div>
    } @else if (unread(); as u) {
      <p class="text-[12.5px] text-warn">{{ u.reason }}</p>
    } @else if (shown(); as p) {
      @if (v5()) {
        <div class="space-y-2.5">
          <section
            uiPhotoClaimsV5
            [claimId]="claimId()"
            [documentId]="documentId()"
            [p]="p"
            [sets]="ev.data()?.sets ?? []"
            [lit]="lit()"
            (light)="light.emit($event)"
            (check)="check.mutate()"
            [checking]="check.isPending()"
          ></section>
          @if (hasCopies()) {<ui-photo-copies [p]="p" [claimId]="claimId()" [documentId]="documentId()" />}
        </div>
      } @else {
        <section aria-label="What the texts say against this photo" class="space-y-2.5">
          @if (hasCounts()) {<ui-photo-counts [p]="p" />}

          @if (p.job) {
            <div class="flex items-center gap-2 rounded-lg bg-surface-2 px-3 py-2 text-xs text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
              <svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg> {{ p.job === "running" ? "Checking this photo against its texts" : "Waiting in the job lane for a check" }}
            </div>
          } @else if (!p.texts.length) {
            <p class="text-[12.5px] text-fg-3">No text on this claim describes this photo yet, so there is nothing to check it against.</p>
          } @else if (p.stale) {
            <p class="text-[12.5px] text-warn">The texts that describe this photo changed since its check.</p>
          } @else if (p.check !== "full" && !v4()) {
            <p class="text-[12.5px] text-fg-3">
              {{ p.texts.length === 1 ? "One text describes" : p.texts.length + " texts describe" }} this photo. Checking each of their claims
              against the photo is not switched on yet.
            </p>
          } @else if (p.check !== "full") {
            <p class="text-[12.5px] text-fg-3">
              {{ p.check === "tag" ? "A quick tag so far." : "Checked against its caption only (an older check)." }} A full check reads each claim of
              its {{ p.texts.length === 1 ? "text" : p.texts.length + " texts" }} against the photo.
            </p>
          } @else if (!p.claims.length) {
            <p class="text-[12.5px] text-fg-3">Its texts make no claim the photo could show (no part, damage, extent or count named).</p>
          }

          @if (canCheck()) {
            <button type="button" [disabled]="check.isPending()" (click)="check.mutate()" [class]="checkCls">
              @if (check.isPending()) {<svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg>} @else {<svg lucideRefreshCw class="size-3.5" aria-hidden="true"></svg>}{{ p.stale ? "Check again" : "Check against its texts" }}
            </button>
          }

          @if (p.claims.length > 0) {
            <ul class="space-y-2">
              @for (c of p.claims; track c.output_id; let i = $index) {
                <li uiClaimRow [c]="c" [i]="i" [lit]="litOf(c)" (light)="light.emit($event)"></li>
              }
            </ul>
          }

          @if (hasCopies()) {<ui-photo-copies [p]="p" [claimId]="claimId()" [documentId]="documentId()" />}
        </section>
      }
    }
  `,
})
export class PhotoClaims {
  readonly claimId = input.required<string>();
  readonly documentId = input.required<string>();
  readonly lit = input.required<number[] | null>();
  readonly light = output<number[] | null>();

  protected readonly ev = injectPhotoEvidence(() => this.claimId());
  private readonly refresh = injectRefreshClaim(() => this.claimId());
  protected readonly checkCls = btnClass("secondary", "sm", "w-full justify-center");
  private readonly p = computed(() => {
    const id = this.documentId();
    return this.ev.data()?.photos.find((x) => x.document_id === id || x.copies.some((c) => c.document_id === id));
  });
  protected readonly check = injectMutation(() => ({
    mutationFn: () => api.post<{ queued: boolean }>(`/api/documents/${this.documentId()}/photo-check`),
    onSuccess: () => {
      toast("Photo check queued. It runs on the local model in the job lane.", "info");
      this.refresh();
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));

  protected readonly unread = computed(() => {
    if (this.p()) return undefined;
    const id = this.documentId();
    return this.ev.data()?.failed?.find((x) => x.document_id === id);
  });
  /** The photo's evidence, when there is one to show (React returned null on an error or no photo). */
  protected readonly shown = computed(() => (this.ev.error() ? undefined : this.p()));
  protected readonly v5 = computed(() => this.ev.data()?.mode === "v5");
  protected readonly v4 = computed(() => this.ev.data()?.mode === "v4");
  protected readonly canCheck = computed(() => {
    const p = this.shown();
    return !!p && this.v4() && p.texts.length > 0 && !p.job && (p.check !== "full" || p.stale);
  });
  protected readonly hasCounts = computed(() => {
    const p = this.shown();
    return !!p && ORDER.some((v) => (p.counts[v] ?? 0) > 0);
  });
  protected readonly hasCopies = computed(() => {
    const p = this.shown();
    if (!p) return false;
    const id = this.documentId();
    return p.copies.some((c) => c.document_id !== id) || p.document_id !== id;
  });
  protected litOf(c: PhotoClaimT) {
    return isLit(this.lit(), c);
  }
}
