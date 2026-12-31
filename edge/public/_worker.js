/* Public address of EPIConnect: terminates HTTPS and forwards every request to
 * the load balancer. EDGE_SECRET proves to the application that the client
 * address in X-Edge-Client-IP was set here (core.middleware.TrustedProxyMiddleware). */
export default {
    async fetch(request, env) {
        const url = new URL(request.url);
        // One canonical address: no plain HTTP, no per-deployment preview hosts
        if (url.protocol !== 'https:' || url.hostname !== env.PUBLIC_HOST) {
            url.protocol = 'https:';
            url.hostname = env.PUBLIC_HOST;
            return Response.redirect(url.toString(), 301);
        }

        const headers = new Headers(request.headers);
        headers.set('X-Edge-Secret', env.EDGE_SECRET);
        headers.set('X-Edge-Client-IP', request.headers.get('CF-Connecting-IP') || '');
        try {
            return await fetch(env.ORIGIN + url.pathname + url.search, {
                method: request.method,
                headers,
                body: request.body,
                redirect: 'manual',
            });
        } catch {
            return new Response('EPIConnect is offline at the moment. Please try again later.', {
                status: 502,
                headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' },
            });
        }
    },
};
