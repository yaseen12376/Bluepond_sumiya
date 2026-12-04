/* The ui.tsx primitives, one import away: `imports: [UI]` in a page brings every one of them (Angular flattens nested
 * arrays in `imports`). The Slot directive is in it on purpose: a caller's `slot="…"` elements need it to be seen. */
import { Autofocus } from "./autofocus";
import { Button, IconButton } from "./button";
import { Avatar, Confidence, Progress } from "./confidence";
import { Disclosure, Lazy } from "./disclosure";
import { Field } from "./field";
import { Amount, Figure, Figures, Kpi, Ripples, Stat } from "./figures";
import { Menu } from "./menu";
import { BarList, CountUp, Donut, Ring, Skeleton } from "./motion";
import { Drawer, Modal, ReasonModal } from "./overlays";
import { Pill, Verdict } from "./pill";
import { Slot } from "./slot";
import { Empty, ErrorBox, Loading, Notice } from "./states";
import { ActionBar, Card, KV, PageHeader, SectionHeader } from "./surfaces";
import { Tabs } from "./tabs";
import { Toaster } from "./toaster";
import { Tooltip } from "./tooltip";

export * from "./autofocus";
export * from "./button";
export * from "./confidence";
export * from "./cx";
export * from "./disclosure";
export * from "./field";
export * from "./figures";
export * from "./menu";
export * from "./motion";
export * from "./overlays";
export * from "./pill";
export * from "./slot";
export * from "./states";
export * from "./surfaces";
export * from "./tabs";
export * from "./toaster";
export * from "./tooltip";

export const UI = [
  ActionBar,
  Amount,
  Autofocus,
  Avatar,
  BarList,
  Button,
  Card,
  Confidence,
  CountUp,
  Disclosure,
  Donut,
  Drawer,
  Empty,
  ErrorBox,
  Field,
  Figure,
  Figures,
  IconButton,
  Kpi,
  KV,
  Lazy,
  Loading,
  Menu,
  Modal,
  Notice,
  PageHeader,
  Pill,
  Progress,
  ReasonModal,
  Ring,
  Ripples,
  SectionHeader,
  Skeleton,
  Slot,
  Stat,
  Tabs,
  Toaster,
  Tooltip,
  Verdict,
] as const;
