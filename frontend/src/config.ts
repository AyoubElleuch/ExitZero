export type AppMode = "live" | "static-replay";

export const APP_MODE: AppMode =
  import.meta.env.VITE_APP_MODE === "static-replay" ? "static-replay" : "live";

export const IS_STATIC_REPLAY = APP_MODE === "static-replay";
