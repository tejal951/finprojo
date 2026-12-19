export default {
  async fetch(request, env) {
    const backendOrigin = env.DJANGO_ORIGIN;
    if (!backendOrigin) {
      return Response.json(
        { success: false, message: "Django backend origin is not configured." },
        { status: 503 }
      );
    }

    const incomingUrl = new URL(request.url);
    const backendUrl = new URL(backendOrigin);
    if (backendUrl.protocol !== "https:") {
      return Response.json(
        { success: false, message: "Django backend must use HTTPS." },
        { status: 500 }
      );
    }
    backendUrl.pathname = incomingUrl.pathname;
    backendUrl.search = incomingUrl.search;

    const headers = new Headers(request.headers);
    headers.delete("host");
    headers.set("x-forwarded-host", incomingUrl.host);
    headers.set("x-forwarded-proto", "https");

    const init = {
      method: request.method,
      headers,
      redirect: "manual",
    };
    if (request.method !== "GET" && request.method !== "HEAD") {
      init.body = request.body;
    }
    return fetch(new Request(backendUrl, init));
  },
};
