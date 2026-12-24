import { useEffect, useState } from "react";
import axios from "axios";

// Site-wide settings, written directly into the code on purpose: nothing has to
// be set in Render. To change one, edit it here and redeploy.
export const SITENAME = "Fyvio";
export const TG_URL = "https://t.me/NXTBots";

// Canonical links point at the address the site is actually served from.
export const SITE_URL = typeof window !== "undefined" ? window.location.origin : "";

// The Telegram bot's username is not configured anywhere: the backend reads it
// from the running bot (the BOT_TOKEN) and serves it at /api/config.
const BASE = import.meta.env.VITE_BASE_URL ?? "";
let botUsername = "";
let pending = null;

function loadBotUsername() {
  if (botUsername) return Promise.resolve(botUsername);
  if (!pending) {
    pending = axios
      .get(`${BASE}/api/config`)
      .then((res) => {
        botUsername = res.data?.bot_username || "";
        return botUsername;
      })
      .catch(() => "")
      .finally(() => {
        pending = null;
      });
  }
  return pending;
}

// "" until the backend has answered (or if the bot is not running).
export function useBotUsername() {
  const [name, setName] = useState(botUsername);
  useEffect(() => {
    let alive = true;
    if (!name) {
      loadBotUsername().then((n) => {
        if (alive && n) setName(n);
      });
    }
    return () => {
      alive = false;
    };
  }, [name]);
  return name;
}
