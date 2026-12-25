// The least width of a dropdown menu, the design's 14rem (Tailwind's min-w-56): PickerMenu
// sets it on its list and opens to the left when a button near the screen's right edge
// leaves less room than this. HeaderPopover's panel is the same menu, placed in px.
export const MENU_MIN_REM = 14

const DEFAULT_TEXT_PX = 16 // the browser's default root text size, for widths set in px
const TICK_ROOM_PX = 16 // HeaderPopover's rows carry a tick beside the current choice

export const PANEL_WIDTH_PX = MENU_MIN_REM * DEFAULT_TEXT_PX + TICK_ROOM_PX
