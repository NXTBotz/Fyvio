import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import axios from "axios";
import { useNavigate } from "react-router-dom";
import { FiEdit2, FiLock, FiLogOut } from "react-icons/fi";
import { VscClose } from "react-icons/vsc";
import { useAuth } from "../context/AuthContext";

const BASE = import.meta.env.VITE_BASE_URL ?? "";
const FIELD =
  "w-full rounded-md bg-bgColor border border-btnColor px-4 py-3 text-sm text-white outline-0 focus:border-otherColor";
const ITEM =
  "flex w-full items-center gap-3 px-4 py-3 text-sm text-secondaryTextColor transition-all hover:bg-bgColor hover:text-otherColor";

function Dialog({ title, onClose, onSubmit, children }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await onSubmit();
      setMessage({ ok: true, text: "Saved." });
    } catch (err) {
      const detail = err.response?.data?.detail;
      setMessage({
        ok: false,
        text: typeof detail === "string" ? detail : err.message || "Could not save.",
      });
    } finally {
      setBusy(false);
    }
  };

  // Rendered on <body>: the header's blur would otherwise trap a fixed overlay.
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-bgColor/80 p-5">
      <form
        onSubmit={submit}
        role="dialog"
        aria-label={title}
        className="relative flex w-full max-w-sm flex-col gap-4 rounded-3xl bg-btnColor p-6 text-white"
      >
        <button type="button" onClick={onClose} aria-label="Close" className="absolute right-4 top-4 text-xl">
          <VscClose />
        </button>
        <h2 className="text-xl font-bold text-otherColor">{title}</h2>
        {children}
        {message && (
          <p className={`text-sm ${message.ok ? "text-otherColor" : "text-red-400"}`}>{message.text}</p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-otherColor py-3 text-sm font-bold text-bgColor disabled:opacity-50"
        >
          {busy ? "Saving..." : "Save"}
        </button>
      </form>
    </div>,
    document.body
  );
}

function NameDialog({ onClose }) {
  const { user, refresh } = useAuth();
  const [first, setFirst] = useState(user?.first_name ?? "");
  const [last, setLast] = useState(user?.last_name ?? "");

  return (
    <Dialog
      title="Edit name"
      onClose={onClose}
      onSubmit={async () => {
        await axios.patch(
          `${BASE}/api/auth/profile`,
          { first_name: first, last_name: last },
          { withCredentials: true }
        );
        await refresh();
      }}
    >
      <input className={FIELD} placeholder="First name" aria-label="First name" required maxLength={100}
        value={first} onChange={(e) => setFirst(e.target.value)} />
      <input className={FIELD} placeholder="Last name" aria-label="Last name" required maxLength={100}
        value={last} onChange={(e) => setLast(e.target.value)} />
    </Dialog>
  );
}

function PasswordDialog({ onClose }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");

  return (
    <Dialog
      title="Change password"
      onClose={onClose}
      onSubmit={async () => {
        if (next !== again) throw new Error("The new passwords do not match.");
        await axios.post(
          `${BASE}/api/auth/password`,
          { current_password: current, new_password: next },
          { withCredentials: true }
        );
        setCurrent("");
        setNext("");
        setAgain("");
      }}
    >
      <input className={FIELD} type="password" placeholder="Current password" aria-label="Current password"
        autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
      <input className={FIELD} type="password" placeholder="New password" aria-label="New password"
        autoComplete="new-password" required minLength={6} value={next} onChange={(e) => setNext(e.target.value)} />
      <input className={FIELD} type="password" placeholder="Repeat new password" aria-label="Repeat new password"
        autoComplete="new-password" required minLength={6} value={again} onChange={(e) => setAgain(e.target.value)} />
    </Dialog>
  );
}

export default function ProfileMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState(null); // "name" | "password" | null
  const box = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const close = (e) => {
      if (box.current && !box.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(" ");
  const initials = (
    fullName
      ? `${user.first_name?.[0] ?? ""}${user.last_name?.[0] ?? ""}`
      : user?.email?.[0] ?? "?"
  ).toUpperCase();

  const show = (name) => {
    setOpen(false);
    setDialog(name);
  };

  return (
    <div className="relative shrink-0" ref={box}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label="Profile menu"
        aria-expanded={open}
        className="flex h-10 w-10 items-center justify-center rounded-full bg-otherColor text-sm font-bold text-bgColor"
      >
        {initials}
      </button>

      {open && (
        <div className="absolute right-0 top-12 z-30 w-60 overflow-hidden rounded-2xl border border-bgColorSecondary bg-btnColor">
          <div className="border-b border-bgColorSecondary px-4 py-3">
            {fullName && <p className="text-sm font-bold text-white break-words">{fullName}</p>}
            <p className="text-xs text-secondaryTextColor break-all">{user?.email}</p>
          </div>
          <button type="button" className={ITEM} onClick={() => show("name")}>
            <FiEdit2 /> Edit name
          </button>
          <button type="button" className={ITEM} onClick={() => show("password")}>
            <FiLock /> Change password
          </button>
          <button
            type="button"
            className={ITEM}
            onClick={async () => {
              setOpen(false);
              await logout();
              navigate("/login", { replace: true });
            }}
          >
            <FiLogOut /> Logout
          </button>
        </div>
      )}

      {dialog === "name" && <NameDialog onClose={() => setDialog(null)} />}
      {dialog === "password" && <PasswordDialog onClose={() => setDialog(null)} />}
    </div>
  );
}
