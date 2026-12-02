// Tek merkezden backend adresleri. Frontend hangi host'tan açılırsa
// (localhost / 127.0.0.1) API ve WebSocket aynı host'u kullanır.
const browserHost =
  typeof window !== "undefined" && window.location.hostname
    ? window.location.hostname
    : "localhost";
const browserProtocol =
  typeof window !== "undefined" ? window.location.protocol : "http:";

const env = (import.meta as any).env ?? {};

export const API_BASE: string =
  env.VITE_API_BASE || `${browserProtocol}//${browserHost}:8000`;

export const WS_URL: string =
  env.VITE_WS_URL ||
  `${browserProtocol === "https:" ? "wss" : "ws"}://${browserHost}:8000/ws/debate`;
