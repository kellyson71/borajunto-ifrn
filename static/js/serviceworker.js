var CACHE = "borajunto-v5";
var OFFLINE_URL = "/offline/";
var PRECACHE = [
    OFFLINE_URL,
    "/static/images/icons/icon-192.png",
    "/static/images/logo/borajunto-symbol.svg",
];

self.addEventListener("install", function (event) {
    event.waitUntil(
        caches
            .open(CACHE)
            .then(function (cache) {
                return cache.addAll(PRECACHE);
            })
            .then(function () {
                return self.skipWaiting();
            }),
    );
});

self.addEventListener("activate", function (event) {
    event.waitUntil(
        caches
            .keys()
            .then(function (nomes) {
                return Promise.all(
                    nomes
                        .filter(function (nome) {
                            return nome !== CACHE;
                        })
                        .map(function (nome) {
                            return caches.delete(nome);
                        }),
                );
            })
            .then(function () {
                return self.clients.claim();
            }),
    );
});

self.addEventListener("fetch", function (event) {
    var request = event.request;
    var url = new URL(request.url);
    if (request.method !== "GET" || url.origin !== location.origin) {
        return;
    }

    if (request.mode === "navigate") {
        event.respondWith(
            fetch(request).catch(function () {
                return caches.match(OFFLINE_URL);
            }),
        );
        return;
    }

    if (url.pathname.startsWith("/static/")) {
        event.respondWith(
            caches.open(CACHE).then(function (cache) {
                return cache.match(request).then(function (guardada) {
                    var daRede = fetch(request, { cache: "no-cache" }).then(function (resposta) {
                        if (resposta.ok && !resposta.redirected) {
                            cache.put(request, resposta.clone());
                        }
                        return resposta;
                    });
                    // Rede primeiro (confirmando com o servidor, sem confiar no cache do navegador), para nunca
                    // servir CSS/JS velho; a cópia guardada é só para offline.
                    return daRede.catch(function () {
                        return guardada || new Response("", { status: 503, statusText: "Offline" });
                    });
                });
            }),
        );
    }
});

self.addEventListener("push", function (event) {
    var aviso = event.data.json();
    event.waitUntil(
        self.registration.showNotification(aviso.head, {
            body: aviso.body,
            icon: "/static/images/icons/icon-192.png",
            data: aviso.url,
        }),
    );
});

self.addEventListener("notificationclick", function (event) {
    event.notification.close();
    event.waitUntil(self.clients.openWindow(event.notification.data));
});
