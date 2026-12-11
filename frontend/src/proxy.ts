import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

export async function proxy(request: NextRequest) {
  const response = NextResponse.next({ request });
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  const path = request.nextUrl.pathname;

  // Keep a public, read-only degraded shell available when deployment config is
  // incomplete so dependency health can be communicated instead of returning a
  // misleading authentication failure.
  if (!url || !key) return response;

  const supabase = createServerClient(url, key, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(values) {
        values.forEach(({ name, value }) => request.cookies.set(name, value));
        values.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
      },
    },
  });

  const { data: { user }, error } = await supabase.auth.getUser();
  const isPublicAuthRoute = path === "/login" || path.startsWith("/auth/");

  if ((!user || error) && !isPublicAuthRoute) {
    const destination = request.nextUrl.clone();
    destination.pathname = "/login";
    destination.searchParams.set("next", `${path}${request.nextUrl.search}`);
    const redirect = NextResponse.redirect(destination);
    response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
    return redirect;
  }

  if (user && path === "/login" && request.nextUrl.searchParams.get("mode") !== "recovery") {
    const requested = request.nextUrl.searchParams.get("next") || "/";
    const requestedUrl = new URL(requested, request.url);
    const destination = request.nextUrl.clone();
    destination.pathname = requestedUrl.origin === request.nextUrl.origin ? requestedUrl.pathname : "/";
    destination.search = requestedUrl.origin === request.nextUrl.origin ? requestedUrl.search : "";
    const redirect = NextResponse.redirect(destination);
    response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
    return redirect;
  }

  return response;
}

export const config = { matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"] };
