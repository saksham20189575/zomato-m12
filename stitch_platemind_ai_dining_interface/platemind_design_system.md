---
name: "PlateMind"
description: "Atmospheric dark-theme culinary editorial design system for AI-powered restaurant discovery."
---

## Overview

PlateMind is a focused, evening-dining editorial recommendation tool. The interface evokes the quiet warmth of a candlelit dining room: deep charcoal surfaces, soft warm-amber focal lighting, and generous breathing room that keeps the user's attention on a short, curated list of restaurant recommendations and their AI-written rationale.

The design style blends **Minimalism** with **Tonal Editorial Craft**: crisp typographic hierarchy, understated surface elevation, and zero marketplace clutter.

## Colors

The palette is strictly dark-mode. Deep charcoal neutrals (`#0B0C0F` canvas, `#14161A` primary surface, `#1C1F26` elevated surface) prevent pure-black halation while letting near-white typography (`#F2F0F4`) read comfortably. Warm amber (`#E8A54B`) serves as the single intentional accent for the primary CTA, active focus rings, and rating highlights—avoiding purple, indigo, or neon gradients.

- **Background & Surfaces:** Three tonal steps (`background` `#0B0C0F` → `surface` `#14161A` → `surface-elevated` `#1C1F26`) separate the atmospheric canvas, the preference panel, and the ranked recommendation cards.
- **Amber Accent:** `#E8A54B` paired with `#2A1700` (`on-accent`) for high-contrast primary actions.
- **Text Hierarchy:** `on-surface` (`#F2F0F4`) for restaurant names and primary copy; `on-surface-muted` (`#9E9EA4`) for metadata, placeholders, and secondary explanations.
- **Status & Feedback:** Muted, non-alarming amber-tinted surface (`fallback-container`) for fallback mode and restrained crimson (`error-container` / `on-error-container`) for inline service errors.

```yaml
colors:
  background: "#0B0C0F"
  on-background: "#F2F0F4"
  surface: "#14161A"
  on-surface: "#F2F0F4"
  surface-elevated: "#1C1F26"
  on-surface-elevated: "#F2F0F4"
  on-surface-muted: "#9E9EA4"
  accent: "#E8A54B"
  on-accent: "#2A1700"
  accent-hover: "#F0B462"
  accent-subtle: "#261E14"
  on-accent-subtle: "#FFDDB7"
  outline: "#2A2D35"
  outline-strong: "#3D414D"
  fallback-container: "#1E1A14"
  on-fallback-container: "#E6C094"
  error-container: "#281517"
  on-error-container: "#FFB4AB"
  error-outline: "#5E2A2E"
```

## Typography

PlateMind pairs **Cormorant Garamond** for expressive editorial brand presence with **Lato** for crisp, highly legible UI controls and recommendation rationales, and **Spline Sans Mono** for tabular ratings, costs, and rank indices.

```yaml
typography:
  display-lg:
    fontFamily: "Cormorant Garamond"
    fontSize: 56px
    fontWeight: 700
    lineHeight: 60px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Cormorant Garamond"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 36px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Cormorant Garamond"
    fontSize: 36px
    fontWeight: 600
    lineHeight: 42px
    letterSpacing: -0.25px
  headline-lg-mobile:
    fontFamily: "Cormorant Garamond"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: 0px
  headline-md:
    fontFamily: "Cormorant Garamond"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: 0px
  title-lg:
    fontFamily: "Lato"
    fontSize: 20px
    fontWeight: 700
    lineHeight: 26px
    letterSpacing: -0.1px
  title-md:
    fontFamily: "Lato"
    fontSize: 16px
    fontWeight: 700
    lineHeight: 22px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Lato"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Lato"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Lato"
    fontSize: 14px
    fontWeight: 700
    lineHeight: 18px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Lato"
    fontSize: 12px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 0.3px
  label-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.4px
```

## Layout & Spacing

Desktop composition targets a **1440px** viewport with a centered, calm editorial container (`max-width: 1200px`) and generous outer breathing room. A two-column asymmetric grid separates the left preference form (`380px–420px`) from the right ranked results column, preserving a single clear reading flow: Brand → Preferences → Results.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 48px
```

## Elevation & Depth

Hierarchy relies on **Tonal Layers** and **Low-Contrast Outlines** (`1px solid #2A2D35`). Cards and panels step subtly from `#0B0C0F` to `#14161A` and `#1C1F26` without heavy multi-layer drop shadows or glassmorphism blur. A single soft warm-amber radial atmosphere sits behind the brand header.

## Shapes

Restrained architectural corners replace pill clusters. Inputs, segmented controls, buttons, and cards use crisp `4px` to `12px` radii; `rounded-full` pill clusters are intentionally avoided for tags and badges.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
```

## Motion & Micro-interaction

Motion is calm and purposeful: results fade in smoothly on arrival, the primary CTA gives a subtle `scale(0.99)` press response, and loading skeletons use a slow, low-contrast shimmer. Nothing pulses or bounces decoratively.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 280ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  skeleton-shimmer:
    duration: 1600ms
    delay: 0ms
    timingFunction: ease-in-out
```

## Voice & Content Strategy

- **Tone of voice:** Knowledgeable, calm, and concise—like a trusted local dining editor.
- **Capitalisation:** Sentence case for all labels, buttons, banners, and empty/error copy.
- **Button labels:** Verb-led and direct (`Find restaurants`, `Clear`, `Try again`).
- **State copy:** Calm and actionable. Never expose technical stack traces or robotic error codes.
- **Numbers:** Tabular numerals for ratings (`★ 4.5`), currency (`₹1,800 for two`), and candidate counts (`18 candidates considered`).

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Banner** → `@components/banner.html` — `banner-info`, `banner-with-action`, `banner-dismissible`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Slider** → `@components/slider.html` — `slider-continuous`, `slider-discrete`, `slider-range`
