/* ── SVG icon helpers ── */
const S = 'data:image/svg+xml,'

function svg(inner: string, size = 24): string {
  return S + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" fill="none" stroke="#64748b" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${inner}</svg>`)
}

function svgFill(inner: string, size = 24): string {
  return S + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" fill="currentColor">${inner}</svg>`)
}

function svgColored(inner: string, size = 24): string {
  return S + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">${inner}</svg>`)
}

/* ── Existing PNG assets (files on disk) ── */
const brandLogoXjtu = new URL('../../assets/brand/logo-xjtu.png', import.meta.url).href
const brandLogoIsm = new URL('../../assets/brand/logo-ism.png', import.meta.url).href

const toolDefault = new URL('../../assets/tools/tool-default.png', import.meta.url).href
const toolEdit = new URL('../../assets/tools/tool-edit.png', import.meta.url).href
const toolGlob = new URL('../../assets/tools/tool-glob.png', import.meta.url).href
const toolGrep = new URL('../../assets/tools/tool-grep.png', import.meta.url).href
const toolRead = new URL('../../assets/tools/tool-read.png', import.meta.url).href
const toolShell = new URL('../../assets/tools/tool-shell.png', import.meta.url).href
const toolSkill = new URL('../../assets/tools/tool-skill.png', import.meta.url).href
const toolSubagent = new URL('../../assets/tools/tool-subagent.png', import.meta.url).href
const toolTodo = new URL('../../assets/tools/tool-todo.png', import.meta.url).href
const toolWeb = new URL('../../assets/tools/tool-web.png', import.meta.url).href
const toolWrite = new URL('../../assets/tools/tool-write.png', import.meta.url).href

const avatarAgent = new URL('../../assets/avatars/avatar-agent.png', import.meta.url).href

/* ── Brand SVG icons ── */
const brandFavicon = svgFill(`<circle cx="12" cy="12" r="10" fill="#0369a1"/><text x="12" y="17" text-anchor="middle" font-size="14" font-weight="700" fill="white" font-family="system-ui">M</text>`, 32)

const brandLogoMark = svgColored(
  `<rect width="36" height="36" rx="8" fill="#0369a1"/><text x="18" y="26" text-anchor="middle" font-size="22" font-weight="700" fill="white" font-family="Poppins,system-ui">M</text>`,
  36
)

const brandLogoSeal = svgColored(
  `<circle cx="32" cy="32" r="28" fill="#0369a1" opacity="0.12"/><circle cx="32" cy="32" r="22" fill="#0369a1"/><text x="32" y="40" text-anchor="middle" font-size="24" font-weight="700" fill="white" font-family="Poppins,system-ui">MD</text>`,
  64
)

const brandOgCover = svgColored(
  `<rect width="1200" height="630" fill="#f8fafc"/><rect x="50" y="265" width="500" height="100" rx="12" fill="#0369a1"/><text x="300" y="330" text-anchor="middle" font-size="36" font-weight="700" fill="white" font-family="Poppins,system-ui">MechDiag-Agent</text>`,
  1200
)

/* ── Action SVG icons ── */
const actionClear = svg(`<path d="M3 6h18"/><path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6"/><path d="M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/>`)
const actionCopy = svg(`<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/>`)
const actionNew = svg(`<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>`)
const actionRefresh = svg(`<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 11-2.12-9.36L23 10"/>`)
const actionSave = svg(`<path d="M19 21H5a2 2 0 01-2-2V5a2 2 0 012-2h11l5 5v11a2 2 0 01-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/>`)
const actionAttach = svg(`<path d="M21.44 11.05l-9.19 9.19a6 6 0 01-8.49-8.49l9.19-9.19a4 4 0 015.66 5.66l-9.2 9.19a2 2 0 01-2.83-2.83l8.49-8.48"/>`)
const actionSend = svg(`<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>`)
const caretDown = svg(`<polyline points="6 9 12 15 18 9"/>`)
const modeAskBeforeEdit = svg(`<circle cx="12" cy="12" r="10"/><path d="M9 9a3 3 0 015.12 2.13c0 2-3 2.5-3 4.37"/><line x1="12" y1="17" x2="12.01" y2="17"/>`)
const modeAuto = svg(`<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>`)
const modePlan = svg(`<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>`)

const statusOnline = svgColored(
  `<circle cx="12" cy="12" r="7" fill="#22c55e" opacity="0.18"/><circle cx="12" cy="12" r="5" fill="#22c55e"/><polyline points="9 12 11 14 15 10" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`
)
const statusBusy = svgColored(
  `<circle cx="12" cy="12" r="7" fill="#f59e0b" opacity="0.18"/><circle cx="12" cy="12" r="5" fill="#f59e0b"/><line x1="12" y1="8" x2="12" y2="12" stroke="white" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="15" r="0.5" fill="white" stroke="white" stroke-width="1.5"/>`
)
const statusError = svgColored(
  `<circle cx="12" cy="12" r="7" fill="#ef4444" opacity="0.18"/><circle cx="12" cy="12" r="5" fill="#ef4444"/><line x1="9" y1="9" x2="15" y2="15" stroke="white" stroke-width="2" stroke-linecap="round"/><line x1="15" y1="9" x2="9" y2="15" stroke="white" stroke-width="2" stroke-linecap="round"/>`
)

/* ── Avatar SVG icons ── */
const avatarUser = svgFill(
  `<circle cx="12" cy="8" r="4" fill="#64748b"/><path d="M20 21a8 8 0 10-16 0" fill="#94a3b8"/>`
)
const avatarSubagent = svgFill(
  `<rect x="4" y="6" width="16" height="12" rx="3" fill="#6366f1"/><circle cx="9" cy="12" r="1.5" fill="white"/><circle cx="15" cy="12" r="1.5" fill="white"/><line x1="12" y1="3" x2="12" y2="6" stroke="#6366f1" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="2" r="1" fill="#6366f1"/><line x1="7" y1="18" x2="7" y2="21" stroke="#6366f1" stroke-width="2" stroke-linecap="round"/><line x1="17" y1="18" x2="17" y2="21" stroke="#6366f1" stroke-width="2" stroke-linecap="round"/>`
)

/* ── Attachment SVG icons ── */
const attachmentFile = svg(`<path d="M13 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V9z"/><polyline points="13 2 13 9 20 9"/>`)
const attachmentImage = svg(`<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>`)
const attachmentMarkdown = svgColored(
  `<rect x="2" y="4" width="20" height="16" rx="2" fill="#0369a1" opacity="0.12"/><text x="12" y="16" text-anchor="middle" font-size="10" font-weight="700" fill="#0369a1" font-family="system-ui">MD</text>`
)
const attachmentPdf = svgColored(
  `<rect x="2" y="4" width="20" height="16" rx="2" fill="#ef4444" opacity="0.12"/><text x="12" y="16" text-anchor="middle" font-size="9" font-weight="700" fill="#ef4444" font-family="system-ui">PDF</text>`
)
const attachmentText = svg(`<path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/>`)

/* ── Empty state SVG icons ── */
const emptyMemory = svgColored(
  `<circle cx="60" cy="50" r="40" fill="#0369a1" opacity="0.08"/><rect x="35" y="30" width="50" height="40" rx="6" fill="none" stroke="#0369a1" stroke-width="2" opacity="0.3"/><line x1="42" y1="40" x2="78" y2="40" stroke="#0369a1" stroke-width="1.5" opacity="0.2"/><line x1="42" y1="48" x2="70" y2="48" stroke="#0369a1" stroke-width="1.5" opacity="0.2"/><line x1="42" y1="56" x2="65" y2="56" stroke="#0369a1" stroke-width="1.5" opacity="0.2"/>`,
  120
)
const emptySkills = svgColored(
  `<circle cx="60" cy="50" r="40" fill="#22c55e" opacity="0.08"/><polygon points="60,20 72,44 96,48 78,66 82,90 60,78 38,90 42,66 24,48 48,44" fill="none" stroke="#22c55e" stroke-width="2" opacity="0.3"/>`,
  120
)
const emptyTools = svgColored(
  `<circle cx="60" cy="50" r="40" fill="#f59e0b" opacity="0.08"/><path d="M45 55l-10 20h50l-10-20z" fill="none" stroke="#f59e0b" stroke-width="2" opacity="0.3"/><line x1="60" y1="30" x2="60" y2="55" stroke="#f59e0b" stroke-width="2.5" opacity="0.3" stroke-linecap="round"/><circle cx="60" cy="28" r="4" fill="none" stroke="#f59e0b" stroke-width="2" opacity="0.3"/>`,
  120
)
const emptyWelcome = svgColored(
  `<circle cx="60" cy="50" r="40" fill="#0369a1" opacity="0.06"/><rect x="30" y="25" width="60" height="50" rx="8" fill="none" stroke="#0369a1" stroke-width="2" opacity="0.2"/><circle cx="60" cy="42" r="8" fill="none" stroke="#0369a1" stroke-width="2" opacity="0.25"/><line x1="42" y1="58" x2="78" y2="58" stroke="#0369a1" stroke-width="2" opacity="0.15"/><line x1="46" y1="65" x2="74" y2="65" stroke="#0369a1" stroke-width="1.5" opacity="0.1"/>`,
  120
)

/* ── Model SVG icons ── */
const modelText = svg(`<path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>`)
const modelTestOk = svgColored(
  `<circle cx="12" cy="12" r="9" fill="#22c55e" opacity="0.15"/><circle cx="12" cy="12" r="9" fill="none" stroke="#22c55e" stroke-width="1.5"/><polyline points="8 12 11 15 16 9" fill="none" stroke="#22c55e" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`
)
const modelTestFail = svgColored(
  `<circle cx="12" cy="12" r="9" fill="#ef4444" opacity="0.15"/><circle cx="12" cy="12" r="9" fill="none" stroke="#ef4444" stroke-width="1.5"/><line x1="9" y1="9" x2="15" y2="15" stroke="#ef4444" stroke-width="2" stroke-linecap="round"/><line x1="15" y1="9" x2="9" y2="15" stroke="#ef4444" stroke-width="2" stroke-linecap="round"/>`
)
const modelVision = svg(`<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>`)

/* ── Nav SVG icons ── */
const _nav = (icon: string) => svg(`<g transform="translate(2,2) scale(0.833)">${icon}</g>`)

const navChat = _nav(`<path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>`)
const navChatActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z" fill="#0369a1" opacity="0.15"/><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z" fill="none" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></g>`)

const navModel = _nav(`<circle cx="12" cy="12" r="3"/><path d="M12 1v2m0 18v2m-9-11h2m18 0h2m-3.64-6.36l-1.42 1.42M6.34 17.66l-1.42 1.42m0-13.84l1.42 1.42m11.32 11.32l1.42 1.42"/>`)
const navModelActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><circle cx="12" cy="12" r="10" fill="#0369a1" opacity="0.12"/><circle cx="12" cy="12" r="3" fill="#0369a1" stroke="#0369a1" stroke-width="1.8"/><path d="M12 1v2m0 18v2m-9-11h2m18 0h2m-3.64-6.36l-1.42 1.42M6.34 17.66l-1.42 1.42m0-13.84l1.42 1.42m11.32 11.32l1.42 1.42" fill="none" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round"/></g>`)

const navTokens = _nav(`<line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 000 7h5a3.5 3.5 0 010 7H6"/>`)
const navTokensActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><circle cx="12" cy="12" r="10" fill="#0369a1" opacity="0.12"/><line x1="12" y1="1" x2="12" y2="23" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round"/><path d="M17 5H9.5a3.5 3.5 0 000 7h5a3.5 3.5 0 010 7H6" fill="none" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round"/></g>`)

const navSkills = _nav(`<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>`)
const navSkillsActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" fill="#0369a1" opacity="0.15"/><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" fill="none" stroke="#0369a1" stroke-width="1.8" stroke-linejoin="round"/></g>`)

const navTools = _nav(`<path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z"/>`)
const navToolsActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><circle cx="12" cy="12" r="10" fill="#0369a1" opacity="0.12"/><path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z" fill="none" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></g>`)

const navScheduler = _nav(`<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>`)
const navSchedulerActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><circle cx="12" cy="12" r="10" fill="#0369a1" opacity="0.15"/><circle cx="12" cy="12" r="10" fill="none" stroke="#0369a1" stroke-width="1.8"/><polyline points="12 6 12 12 16 14" fill="none" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></g>`)

const navConfigs = _nav(`<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 01-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z"/>`)
const navConfigsActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><circle cx="12" cy="12" r="10" fill="#0369a1" opacity="0.12"/><circle cx="12" cy="12" r="3" fill="#0369a1" stroke="#0369a1" stroke-width="1.5"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 01-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z" fill="none" stroke="#0369a1" stroke-width="1.5"/></g>`)

const navMcp = _nav(`<rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>`)
const navMcpActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><rect x="2" y="3" width="20" height="14" rx="2" fill="#0369a1" opacity="0.12"/><rect x="2" y="3" width="20" height="14" rx="2" fill="none" stroke="#0369a1" stroke-width="1.8"/><line x1="8" y1="21" x2="16" y2="21" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round"/><line x1="12" y1="17" x2="12" y2="21" stroke="#0369a1" stroke-width="1.8" stroke-linecap="round"/></g>`)

const navMemory = _nav(`<path d="M12 2a7 7 0 017 7c0 5.25-7 13-7 13S5 14.25 5 9a7 7 0 017-7z"/><circle cx="12" cy="9" r="2.5"/>`)
const navMemoryActive = svgColored(`<g transform="translate(2,2) scale(0.833)"><circle cx="12" cy="9" r="10" fill="#0369a1" opacity="0.12"/><path d="M12 2a7 7 0 017 7c0 5.25-7 13-7 13S5 14.25 5 9a7 7 0 017-7z" fill="#0369a1" opacity="0.15" stroke="#0369a1" stroke-width="1.8"/><circle cx="12" cy="9" r="2.5" fill="#0369a1"/></g>`)

/* ── Knowledge nav icon (not in navAssets but may be used) ── */

/* ═══════════════════════════════════════════════════════════════
   Exports — same API as before, drop-in replacement
   ═══════════════════════════════════════════════════════════════ */

export const brandAssets = {
  favicon: brandFavicon,
  logoMark: brandLogoMark,
  logoSeal: brandLogoSeal,
  ogCover: brandOgCover,
  logoXjtu: brandLogoXjtu,
  logoIsm: brandLogoIsm,
}

export const actionAssets = {
  attach: actionAttach,
  clear: actionClear,
  copy: actionCopy,
  new: actionNew,
  refresh: actionRefresh,
  save: actionSave,
  send: actionSend,
  caretDown,
  modeAskBeforeEdit,
  modeAuto,
  modePlan,
  statusBusy,
  statusError,
  statusOnline,
}

export const avatarAssets = {
  user: avatarUser,
  agent: avatarAgent,
  subagent: avatarSubagent,
}

export const attachmentAssets = {
  file: attachmentFile,
  image: attachmentImage,
  markdown: attachmentMarkdown,
  pdf: attachmentPdf,
  text: attachmentText,
}

export const emptyAssets = {
  memory: emptyMemory,
  skills: emptySkills,
  tools: emptyTools,
  welcome: emptyWelcome,
}

export const modelAssets = {
  text: modelText,
  testFail: modelTestFail,
  testOk: modelTestOk,
  vision: modelVision,
}

export const navAssets = {
  chat: navChat,
  chatActive: navChatActive,
  model: navModel,
  modelActive: navModelActive,
  tokens: navTokens,
  tokensActive: navTokensActive,
  skills: navSkills,
  skillsActive: navSkillsActive,
  tools: navTools,
  toolsActive: navToolsActive,
  scheduler: navScheduler,
  schedulerActive: navSchedulerActive,
  configs: navConfigs,
  configsActive: navConfigsActive,
  mcp: navMcp,
  mcpActive: navMcpActive,
  memory: navMemory,
  memoryActive: navMemoryActive,
}

export const toolAssets = {
  default: toolDefault,
  edit: toolEdit,
  glob: toolGlob,
  grep: toolGrep,
  read: toolRead,
  shell: toolShell,
  skill: toolSkill,
  subagent: toolSubagent,
  todo: toolTodo,
  web: toolWeb,
  write: toolWrite,
}

export function navIcon(name: string, active: boolean) {
  const key = `${name}${active ? 'Active' : ''}` as keyof typeof navAssets
  return navAssets[key] || navAssets.chat
}

export function toolIcon(name: string) {
  const lower = name.toLowerCase()
  if (lower.includes('dispatch') || lower.includes('subagent')) return toolAssets.subagent
  if (lower.includes('todo')) return toolAssets.todo
  if (lower.includes('grep')) return toolAssets.grep
  if (lower.includes('glob')) return toolAssets.glob
  if (lower.includes('read')) return toolAssets.read
  if (lower.includes('write')) return toolAssets.write
  if (lower.includes('edit')) return toolAssets.edit
  if (lower.includes('skill')) return toolAssets.skill
  if (lower.includes('web') || lower.includes('fetch')) return toolAssets.web
  if (lower.includes('run') || lower.includes('command') || lower.includes('shell')) return toolAssets.shell
  return toolAssets.default
}

export function attachmentIcon(kind: string, mime?: string, name?: string) {
  const lowerMime = (mime || '').toLowerCase()
  const lowerName = (name || '').toLowerCase()
  if (kind === 'image' || lowerMime.startsWith('image/')) return attachmentAssets.image
  if (lowerMime === 'application/pdf' || lowerName.endsWith('.pdf')) return attachmentAssets.pdf
  if (
    lowerMime.includes('markdown') ||
    lowerName.endsWith('.md') ||
    lowerName.endsWith('.markdown') ||
    lowerName.endsWith('.mdx')
  ) return attachmentAssets.markdown
  if (
    kind === 'text' ||
    lowerMime.startsWith('text/') ||
    lowerMime.includes('json') ||
    lowerName.endsWith('.json') ||
    lowerName.endsWith('.csv') ||
    lowerName.endsWith('.txt')
  ) return attachmentAssets.text
  return attachmentAssets.file
}
