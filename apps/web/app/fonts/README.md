# Self-hosted web fonts — provenance

These are the exact two families the UI already used, moved off
`next/font/google` and onto `next/font/local` so the production build never
reaches the network. `next/font/google` intermittently failed inside
Turbopack while resolving the query it had itself generated
(`@vercel/turbopack-next/internal/font/google/font` →
`next/font/google queries have exactly one entry`), reddening CI on commits
that did not touch the web app at all.

No typography change: these are the same static instances Google Fonts
serves for the declared weights.

## Inter

- Upstream: <https://github.com/rsms/inter> release **v4.1**
- Archive: `Inter-4.1.zip`,
  `sha256 9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e`
- Files taken from `web/` in that archive
- License: SIL Open Font License 1.1 — `Inter-LICENSE.txt`

| file | weight | `usWeightClass` |
| --- | --- | --- |
| `Inter-Regular.woff2` | 400 | 400 |
| `Inter-Medium.woff2` | 500 | 500 |
| `Inter-SemiBold.woff2` | 600 | 600 |
| `Inter-Bold.woff2` | 700 | 700 |

**Why the static instances rather than `InterVariable.woff2`.** The variable
file is one smaller asset, but it carries an `opsz` axis (14-32, default 14)
alongside `wght` (100-900). Browsers default to
`font-optical-sizing: auto`, so above 14px the letterforms would drift
toward Inter Display — a real typography change against the static
per-weight instances the app renders today. The static files carry no
`fvar` table, so rendering is unchanged.

## JetBrains Mono

- Upstream: <https://github.com/JetBrains/JetBrainsMono> release **v2.304**
- Archive: `JetBrainsMono-2.304.zip`,
  `sha256 6f6376c6ed2960ea8a963cd7387ec9d76e3f629125bc33d1fdcd7eb7012f7bbf`
- Files taken from `fonts/webfonts/` in that archive
- License: SIL Open Font License 1.1 — `JetBrainsMono-LICENSE.txt`

| file | weight | `usWeightClass` |
| --- | --- | --- |
| `JetBrainsMono-Regular.woff2` | 400 | 400 |
| `JetBrainsMono-Medium.woff2` | 500 | 500 |

That release ships its variable font as `.ttf` only, so the two static
WOFF2 instances for the declared weights are used.

## Verification

Every file was checked with `fontTools` before being committed: exact
`usWeightClass`, no `fvar` table, and `fsSelection` italic bit clear.
