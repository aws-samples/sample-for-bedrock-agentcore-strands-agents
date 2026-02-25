# Zmead AI Design System

## Product Type
AI Agent Platform / SaaS Dashboard / Conversational Interface

## Style
**Primary Style:** Modern Minimalism with Glassmorphism accents
- Clean, spacious layouts with generous whitespace
- Subtle glass effects for elevated elements (modals, cards, headers)
- Smooth micro-interactions and transitions

## Color Palette
**Primary:** Indigo (#6366f1) → Purple (#8b5cf6) gradient
**Accent:** Cyan (#06b6d4)
**Neutrals:**
- Background: #f8fafc (slate-50), #ffffff
- Text Primary: #0f172a (slate-900)
- Text Secondary: #475569 (slate-600)
- Text Muted: #64748b (slate-500) - improved contrast
- Border: #e2e8f0 (slate-200)

## Typography
**Font Family:** Inter (system fallback)
**Headings:** 600-700 weight, slate-900
**Body:** 400 weight, slate-700
**Muted:** 400 weight, slate-500

## Key UX Guidelines Applied
1. ✅ All clickable elements have `cursor-pointer`
2. ✅ Hover states use color/opacity transitions (no scale that shifts layout)
3. ✅ SVG icons (Heroicons style), no emojis as UI icons
4. ✅ Transitions: 150-300ms duration
5. ✅ Focus states visible for keyboard navigation
6. ✅ Reduced motion preference respected
7. ✅ Text contrast meets WCAG 4.5:1 minimum

## CSS Variables Added
- Semantic colors (success, warning, error, info)
- Spacing scale (xs, sm, md, lg, xl)
- Border radius tokens
- Shadow tokens
- Transition timing tokens

## UI Optimizations Completed

### Layout & Navigation
- **Sidebar:** Added recent conversations quick list with running status indicators
- **History page:** Streamlined header with "New Chat" button, improved search with clear button

### Filter Components
- **Library:** Replaced dropdown with Tab-style filter buttons (All, Images, Videos, Docs, Web)
- **Templates:** Replaced dropdown with Tab-style category filters

### Preview Modal (Library)
- Added file info header with icon, name, size, and date
- Improved document preview with dark theme code viewer
- Better contrast for text content (slate-900 bg, slate-100 text)
- Added footer with Close and Download/Open actions
- Proper empty states with descriptive messages

### Search Components
- Consistent max-width (max-w-md) for search inputs
- Added clear button (X) when search has content
- Smaller, more compact input styling

### Cards & Lists
- Consistent hover states with cursor-pointer
- Improved spacing and visual hierarchy
- Status badges with proper contrast

## Anti-Patterns Avoided
- ❌ No emoji icons in UI
- ❌ No scale transforms on hover that shift layout
- ❌ No low-contrast text (slate-400 for body text)
- ❌ No dropdown selects for small filter sets (use tabs instead)
