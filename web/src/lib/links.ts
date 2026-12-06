/** The Styx web reader. Its links are hash routes (#/concept/4) appended to this address. Set VITE_STYX_WEB_URL to
 *  override; empty means Styx items show without a link (open them in the Styx app instead). */
export const STYX_WEB_URL: string = (import.meta.env.VITE_STYX_WEB_URL as string | undefined) ?? "";

export function styxHref(route: string | undefined): string | null {
  if (!route || !STYX_WEB_URL) return null;
  return STYX_WEB_URL.replace(/\/+$/, "/") + route;
}
