"use strict";

// Exists only so the browser treats the site as an installable PWA (needed for the share target).
// No fetch handler and no caching: every request goes to the network as usual.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
