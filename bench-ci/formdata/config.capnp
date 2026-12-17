using Workerd = import "/workerd/workerd.capnp";
const config :Workerd.Config = (
  services = [(name = "app", worker = (
    modules = [(name = "worker", esModule = embed "worker.js")],
    compatibilityDate = "2026-12-01",
  ))],
  sockets = [(name = "http", address = "127.0.0.1:18787", http = (), service = "app")],
);
